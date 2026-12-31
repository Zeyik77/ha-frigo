"""Suivi d'un appareil : limites, porte, incidents et 30 derniers jours."""

from __future__ import annotations

from collections.abc import Callable, Iterable
from datetime import datetime, timedelta
import math
from typing import Any

from homeassistant.core import HomeAssistant, State
from homeassistant.util import dt as dt_util

from .const import (
    ACTION_SEEN, BACK_AFTER, CONF_DELAY, CONF_DOOR, CONF_DOOR_DELAY, CONF_HIGH, CONF_LOW, CONF_POWER, CONF_REPEAT,
    CONF_BACK, CONF_SILENT, CONF_TEMPERATURE, DAYS, DOMAIN, DOOR_MAX, DOOR_REPEAT, FROZEN_AFTER, LOST_AFTER, NAMES, OF,
)

type Notify = Callable[..., None]


def number(state: State | None) -> float | None:
    try:
        value = float(state.state) if state else math.nan
    except ValueError:
        return None
    return value if math.isfinite(value) else None


def degrees(value: float) -> str:
    return f"{value:.1f}".replace("-0.0", "0.0").removesuffix(".0").replace(".", ",").replace("-", "−") + " °C"


def lasting(delta: timedelta) -> str:
    """Durée : « 24 min », « 3:16 », « 2 jours »."""
    minutes = max(1, int(delta.total_seconds() // 60))
    if minutes < 60:
        return f"{minutes} min"
    return f"{minutes // 60}:{minutes % 60:02d}" if minutes < 2880 else f"{minutes // 1440} jours"


def since(start: datetime, now: datetime) -> str:
    """Après une heure, l'heure de début : « depuis 3:16 » se lirait comme une heure."""
    if now - start < timedelta(hours=1):
        return lasting(now - start)
    begin = dt_util.as_local(start)
    days = (dt_util.as_local(now).date() - begin.date()).days
    return ("" if not days else "hier " if days == 1 else f"le {begin:%d/%m} à ") + f"{begin:%H:%M}"


def _date(iso: str) -> datetime:
    return dt_util.parse_datetime(iso, raise_on_error=True)


class Unit:
    """Un frigo ou un congélateur. Les dates enregistrées sont en UTC, au format ISO."""

    def __init__(self, hass: HomeAssistant, key: str, option: Callable[[str], Any], shared: Callable[[str], Any],
                 notify: Notify, clear: Callable[[str], None]) -> None:
        self.hass, self.key = hass, key
        self.option, self.shared = option, shared
        self._notify, self._clear = notify, clear
        self.source = ""  # capteurs dont viennent les données ci-dessous
        self.door_source = ""
        self.days: dict[str, dict[str, Any]] = {}
        self.incidents: list[dict[str, Any]] = []
        self.pending: dict[str, Any] | None = None  # hors limites, mais pas depuis assez longtemps
        self.alert: dict[str, Any] | None = None
        self.door: dict[str, Any] | None = None  # porte ouverte
        self.silent = False
        self.started = dt_util.utcnow()

    _SAVED = ("source", "door_source", "days", "incidents", "pending", "alert", "door", "silent")

    def data(self) -> dict[str, Any]:
        return {k: getattr(self, k) for k in self._SAVED}

    def restore(self, data: dict[str, Any]) -> None:
        for key in self._SAVED:
            if key in data:
                setattr(self, key, data[key])

    # --- lecture ------------------------------------------------------------------------------------------------

    @property
    def entities(self) -> list[str]:
        return [e for k in (CONF_TEMPERATURE, CONF_DOOR, CONF_POWER) if (e := self.option(k))]

    def _state(self, key: str) -> State | None:
        return self.hass.states.get(self.option(key)) if self.option(key) else None

    @property
    def value(self) -> float | None:
        return number(self._state(CONF_TEMPERATURE))

    def side(self, value: float) -> str:
        """Hors limites en « haut », en « bas », ou rien."""
        low = self.option(CONF_LOW)
        return "haut" if value > self.option(CONF_HIGH) else "bas" if low is not None and value < low else ""

    @property
    def stage(self) -> str:
        if self.alert:
            return "alerte"
        if self.silent or self.value is None:
            return "muet"
        if self.pending:
            return "surveillance"
        return "porte" if self.door else "normal"

    def attributes(self) -> dict[str, Any]:
        power = self._state(CONF_POWER)
        today = dt_util.now().date()
        dates = [(today - timedelta(days=n)).isoformat() for n in range(DAYS - 1, -1, -1)]
        return {
            "key": self.key, "stage": self.stage, "value": self.value, "power": number(power),
            "alert": self.alert, "pending": self.pending, "door": self.door, "silent": self.silent,
            "days": [{"date": d, **self.days.get(d, {})} for d in dates],
            "incidents": [i for i in reversed(self.incidents) if i["at"] >= self._oldest()],
            "settings": {k: self.option(k) for k in (
                CONF_TEMPERATURE, CONF_DOOR, CONF_POWER, CONF_HIGH, CONF_LOW, CONF_DELAY, CONF_DOOR_DELAY)},
        }

    @staticmethod
    def _oldest() -> str:
        return (dt_util.utcnow() - timedelta(days=DAYS)).isoformat()

    # --- suivi --------------------------------------------------------------------------------------------------

    def check(self) -> None:
        """Appelé à chaque mesure et toutes les 30 secondes : le résultat ne dépend que de l'heure et des capteurs."""
        if not self.option(CONF_TEMPERATURE):
            return
        now = dt_util.utcnow()
        self._check_silent(now)
        if (value := self.value) is not None and not self.silent:
            self._note(now, value)
            self._check_temperature(now, value)
        self._check_door(now)
        self._prune()

    def _note(self, when: datetime, value: float) -> None:
        day = self.days.setdefault(dt_util.as_local(when).date().isoformat(), {})
        day["min"] = min(value, day.get("min", value))
        day["max"] = max(value, day.get("max", value))

    def _prune(self) -> None:
        first = (dt_util.now().date() - timedelta(days=DAYS)).isoformat()
        for day in [d for d in self.days if d < first]:
            del self.days[day]
        self.incidents = [i for i in self.incidents if i["at"] >= self._oldest()]

    def _worst(self, item: dict[str, Any], value: float) -> None:
        item["peak"] = max(item["peak"], value) if item["side"] == "haut" else min(item["peak"], value)

    def _check_temperature(self, now: datetime, value: float) -> None:
        side = self.side(value)
        if self.alert and side == self.alert["side"]:
            self.alert["back"] = None
            self._worst(self.alert, value)
            self._remind(now, value)
            return
        if self.alert:
            self.alert["back"] = self.alert["back"] or now.isoformat()
            if not side and now - _date(self.alert["back"]) < BACK_AFTER:
                return
            self._close(value, back=not side)
        if not side:
            self.pending = None
            return
        if not self.pending or self.pending["side"] != side:
            self.pending = {"side": side, "at": now.isoformat(), "peak": value}
        self._worst(self.pending, value)
        if now - _date(self.pending["at"]) >= timedelta(minutes=self.option(CONF_DELAY)):
            self.alert = {**self.pending, "back": None, "sent": None, "seen": False}
            self.pending = None
            self._remind(now, value)

    def _remind(self, now: datetime, value: float) -> None:
        alert, repeat = self.alert, self.shared(CONF_REPEAT)
        if alert["sent"] and (alert["seen"] or not repeat or now - _date(alert["sent"]) < timedelta(minutes=repeat)):
            return
        alert["sent"] = now.isoformat()
        limit = self.option(CONF_HIGH if alert["side"] == "haut" else CONF_LOW)
        self._notify(self.title(alert["side"]), f"{degrees(value)} depuis {since(_date(alert['at']), now)}. Limite : {degrees(limit)}.",
                     self.tag, action=ACTION_SEEN + self.key, alarm=True)

    def title(self, side: str) -> str:
        if side == "bas":
            return f"⚠️ {NAMES[self.key]} trop froid"
        return "⚠️ Congélateur remonte en température" if self.key == "congelateur" else "⚠️ Frigo trop chaud"

    @property
    def tag(self) -> str:
        return f"{DOMAIN}_{self.key}"

    def _close(self, value: float, back: bool) -> None:
        alert, self.alert = self.alert, None
        length = _date(alert["back"]) - _date(alert["at"])
        self.incidents.append({"side": alert["side"], "at": alert["at"], "end": alert["back"], "peak": alert["peak"]})
        if not back:
            return
        if self.shared(CONF_BACK):
            verb = "Monté" if alert["side"] == "haut" else "Descendu"
            self._notify(f"✅ {NAMES[self.key]} revenu à la normale",
                         f"{degrees(value)}. {verb} à {degrees(alert['peak'])}, hors limites pendant {lasting(length)}.", self.tag)
        else:
            self._clear(self.tag)

    def _check_silent(self, now: datetime) -> None:
        state = self._state(CONF_TEMPERATURE)
        if number(state) is not None:
            last, limit = state.last_reported, FROZEN_AFTER
        else:
            last, limit = max(self.started, state.last_changed) if state else self.started, LOST_AFTER
        silent = now - last >= limit
        if silent == self.silent:
            return
        self.silent = silent
        if silent and self.shared(CONF_SILENT):
            self._notify(f"🔋 Capteur {OF[self.key]} muet",
                         f"Aucune nouvelle mesure depuis {since(last, now)}. Vérifie sa pile.", f"{self.tag}_capteur")
        elif not silent:
            self._clear(f"{self.tag}_capteur")

    def _check_door(self, now: datetime) -> None:
        state = self._state(CONF_DOOR)
        if state is None or state.state not in ("on", "off"):
            if not self.option(CONF_DOOR):
                self.door = None
            return
        if state.state == "off":
            if self.door and self.door["count"]:
                self._clear(f"{self.tag}_porte")
            self.door = None
            return
        if not self.door:
            self.door = {"at": state.last_changed.isoformat(), "sent": None, "count": 0, "seen": False}
            day = self.days.setdefault(dt_util.as_local(now).date().isoformat(), {})
            day["opens"] = day.get("opens", 0) + 1
        door, delay = self.door, self.option(CONF_DOOR_DELAY)
        opened = _date(door["at"])
        if not delay or door["seen"] or door["count"] >= DOOR_MAX or now - opened < timedelta(minutes=delay):
            return
        if door["sent"] and now - _date(door["sent"]) < DOOR_REPEAT:
            return
        door["sent"], door["count"] = now.isoformat(), door["count"] + 1
        self._notify(f"🚪 Porte {OF[self.key]} ouverte", f"Depuis {since(opened, now)}.", f"{self.tag}_porte",
                     action=ACTION_SEEN + self.key)

    def acknowledge(self) -> None:
        for item in (self.alert, self.door):
            if item:
                item["seen"] = True

    # --- reprise de l'historique de Home Assistant --------------------------------------------------------------

    def reset(self) -> None:
        """Nouveau capteur de température : les anciennes mesures ne le concernent pas."""
        if self.alert:
            self._clear(self.tag)
        self.days = {d: {"opens": v["opens"]} for d, v in self.days.items() if "opens" in v}
        self.incidents, self.pending, self.alert, self.silent = [], None, None, False
        self.started = dt_util.utcnow()

    def replay(self, points: Iterable[tuple[datetime, float]]) -> None:
        """Retrouve jours et incidents dans les mesures passées, avec les limites d'aujourd'hui."""
        delay = timedelta(minutes=self.option(CONF_DELAY))
        found: list[dict[str, Any]] = []
        current: dict[str, Any] | None = None
        for when, value in points:
            self._note(when, value)
            side = self.side(value)
            if current and side != current["side"]:
                if when - _date(current["at"]) >= delay:
                    found.append({**current, "end": when.isoformat()})
                current = None
            if side:
                current = current or {"side": side, "at": when.isoformat(), "peak": value}
                self._worst(current, value)
        if current and not self.alert and not self.pending:
            self.pending = current  # toujours en cours : la suite est suivie en direct
        elif current and self.pending and self.pending["side"] == current["side"]:
            self.pending["at"] = min(self.pending["at"], current["at"])
            self._worst(self.pending, current["peak"])
        self.incidents = sorted([*found, *self.incidents], key=lambda i: i["at"])
