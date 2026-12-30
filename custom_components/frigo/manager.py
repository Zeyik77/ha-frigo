"""Frigo et congélateur : réglages, notifications et enregistrement."""

from __future__ import annotations

from collections.abc import Callable
from datetime import timedelta
import logging
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import CALLBACK_TYPE, Event, HomeAssistant, callback
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers.event import async_track_state_change_event, async_track_time_interval
from homeassistant.helpers.start import async_at_started
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

from .const import (
    ACTION_SEEN, APPLIANCE_DEFAULTS, CONF_CRITICAL, CONF_DOOR, CONF_HIGH, CONF_LOW, CONF_NOTIFY, CONF_TEMPERATURE, DAYS,
    DEFAULTS, DOMAIN, FRIDGE, NAMES, STAGES, TICK,
)
from .unit import Unit, degrees, number

_LOGGER = logging.getLogger(__name__)


class FridgeManager:
    """Source unique de vérité, partagée par les entités, les actions et la carte."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        self.hass = hass
        self.entry = entry
        self.store: Store[dict[str, Any]] = Store(hass, 1, f"{DOMAIN}.{entry.entry_id}")
        self.units = {
            key: Unit(hass, key, lambda k, a=key: self.appliance(a)[k], self.option, self._notify, self._clear)
            for key in APPLIANCE_DEFAULTS
        }
        self._listeners: list[Callable[[], None]] = []
        self._unsubs: list[CALLBACK_TYPE] = []
        self._saved: Any = None

    # --- cycle de vie -------------------------------------------------------------------------------------------

    async def async_load(self) -> None:
        for key, data in (await self.store.async_load() or {}).items():
            if key in self.units:
                self.units[key].restore(data)

    @callback
    def async_start(self) -> None:
        self._unsubs.append(async_at_started(self.hass, self._on_started))

    async def _on_started(self, _: HomeAssistant) -> None:
        # Pas avant : au démarrage, les capteurs n'ont pas encore de valeur.
        for unit in self.units.values():
            unit.started = dt_util.utcnow()
        self._unsubs += [
            async_track_time_interval(self.hass, self._on_change, TICK),
            self.hass.bus.async_listen("mobile_app_notification_action", self._on_action),
        ]
        self._watch()
        await self._async_import()

    @callback
    def _watch(self) -> None:
        self._unwatch()
        if ids := [e for u in self.units.values() for e in u.entities]:
            self._states = async_track_state_change_event(self.hass, ids, self._on_change)
        self._on_change()

    _states: CALLBACK_TYPE | None = None

    @callback
    def _unwatch(self) -> None:
        if self._states:
            self._states()
            self._states = None

    @callback
    def async_stop(self) -> None:
        self._unwatch()
        for unsub in self._unsubs:
            unsub()
        self._unsubs.clear()

    @callback
    def async_listen(self, listener: Callable[[], None]) -> CALLBACK_TYPE:
        self._listeners.append(listener)
        return lambda: self._listeners.remove(listener)

    @callback
    def _on_change(self, _: Any = None) -> None:
        for unit in self.units.values():
            unit.check()
        if (data := repr(self.data())) != self._saved:
            self._saved = data
            self.store.async_delay_save(self.data, 5)
        for listener in list(self._listeners):
            listener()

    def data(self) -> dict[str, Any]:
        return {key: unit.data() for key, unit in self.units.items()}

    # --- réglages -----------------------------------------------------------------------------------------------

    def option(self, key: str) -> Any:
        return self.entry.options.get(key, DEFAULTS[key])

    def appliance(self, key: str) -> dict[str, Any]:
        return {**APPLIANCE_DEFAULTS[key], **self.entry.options.get(key, {})}

    @property
    def active(self) -> list[Unit]:
        return [u for u in self.units.values() if u.option(CONF_TEMPERATURE)]

    @property
    def stage(self) -> str | None:
        return max((u.stage for u in self.active), key=STAGES.index, default=None)

    async def async_configure(self, appliance: str | None, changes: dict[str, Any]) -> None:
        """Réglages faits sur la carte, appliqués sans recharger l'intégration."""
        options = dict(self.entry.options)
        if appliance:
            merged = {**self.appliance(appliance), **changes}
            if merged[CONF_LOW] is not None and merged[CONF_LOW] >= merged[CONF_HIGH]:
                raise ServiceValidationError("Le minimum doit rester sous le maximum")
            options[appliance] = {k: v for k, v in merged.items() if k in APPLIANCE_DEFAULTS[appliance]}
        else:
            options.update({k: v for k, v in changes.items() if k in DEFAULTS})
        self.hass.config_entries.async_update_entry(self.entry, options=options)
        for unit in self.units.values():
            if unit.source and unit.source != unit.option(CONF_TEMPERATURE):
                unit.reset()
                unit.source = ""
        self._watch()
        await self._async_import()

    async def _async_import(self) -> None:
        """Première utilisation d'un capteur : reprend ce que Home Assistant a déjà enregistré."""
        for unit in self.units.values():
            source, door = unit.option(CONF_TEMPERATURE), unit.option(CONF_DOOR)
            if source and unit.source != source:
                unit.source = source
                await self._try(self._async_import_temperature(unit, source))
            if unit.door_source != door:
                unit.door_source = door
                for day in unit.days.values():
                    day.pop("opens", None)
                if door:
                    await self._try(self._async_import_door(unit, door))
        self._on_change()

    async def _try(self, job: Any) -> None:
        try:
            await job
        except Exception:  # noqa: BLE001 - sans historique, le suivi commence simplement aujourd'hui
            _LOGGER.warning("Historique de Home Assistant illisible, le suivi commence aujourd'hui", exc_info=True)

    async def _async_history(self, entity_id: str) -> list[Any]:
        from homeassistant.components.recorder import get_instance, history  # noqa: PLC0415

        now = dt_util.utcnow()
        found = await get_instance(self.hass).async_add_executor_job(lambda: history.state_changes_during_period(
            self.hass, now - timedelta(days=DAYS), now, entity_id, no_attributes=True, include_start_time_state=False
        ))
        return found.get(entity_id, [])

    async def _async_import_temperature(self, unit: Unit, source: str) -> None:
        if "recorder" not in self.hass.config.components:
            return
        from homeassistant.components.recorder import get_instance  # noqa: PLC0415
        from homeassistant.components.recorder.statistics import statistics_during_period  # noqa: PLC0415

        states = await self._async_history(source)
        # L'historique détaillé s'arrête souvent à 10 jours ; les statistiques remontent plus loin.
        start = dt_util.start_of_local_day() - timedelta(days=DAYS)
        rows = await get_instance(self.hass).async_add_executor_job(lambda: statistics_during_period(
            self.hass, start, None, {source}, "day", None, {"min", "max"}
        ))
        if unit.source != source:
            return  # capteur changé entre-temps
        unit.replay((s.last_updated, v) for s in states if (v := number(s)) is not None)
        for row in rows.get(source, []):
            for value in (row.get("min"), row.get("max")):
                if value is not None:
                    unit._note(dt_util.utc_from_timestamp(row["start"]), value)

    async def _async_import_door(self, unit: Unit, door: str) -> None:
        if "recorder" not in self.hass.config.components:
            return
        opened = None
        for state in await self._async_history(door):
            if state.state not in ("on", "off"):
                continue
            if state.state == "on" and opened is not True:
                day = unit.days.setdefault(dt_util.as_local(state.last_updated).date().isoformat(), {})
                day["opens"] = day.get("opens", 0) + 1
            opened = state.state == "on"

    # --- notifications ------------------------------------------------------------------------------------------

    @callback
    def acknowledge(self, appliance: str | None = None) -> None:
        for key, unit in self.units.items():
            if appliance in (None, key):
                unit.acknowledge()
        self._on_change()

    @callback
    def _on_action(self, event: Event) -> None:
        action = str(event.data.get("action", ""))
        if action.startswith(ACTION_SEEN) and (key := action.removeprefix(ACTION_SEEN)) in self.units:
            self.acknowledge(key)

    def _payload(self, title: str, message: str, tag: str, action: str | None = None, alarm: bool = False) -> dict[str, Any]:
        push: dict[str, Any] = {"interruption-level": "time-sensitive" if action else "active"}
        extra: dict[str, Any] = {}
        if alarm and self.option(CONF_CRITICAL):  # sonne même en silencieux ou en mode Concentration
            push = {"interruption-level": "critical", "sound": {"name": "default", "critical": 1, "volume": 1.0}}
            extra = {"channel": "alarm_stream"}  # Android
        return {"title": title, "message": message, "data": {
            "tag": tag, "ttl": 0, "priority": "high", "notification_icon": "mdi:fridge", "push": push, **extra,
            "actions": [{"action": action, "title": "J'ai vu, arrêter les rappels"}] if action else [],
        }}

    @callback
    def _notify(self, title: str, message: str, tag: str, action: str | None = None, alarm: bool = False) -> None:
        self._send(self._payload(title, message, tag, action, alarm))

    @callback
    def _clear(self, tag: str) -> None:
        self._send({"message": "clear_notification", "data": {"tag": tag}}, phones_only=True)

    def _send(self, payload: dict[str, Any], phones_only: bool = False) -> None:
        for target in self.option(CONF_NOTIFY):
            service = target.removeprefix("notify.")
            if phones_only and not service.startswith("mobile_app_"):
                continue
            if self.hass.services.has_service("notify", service):
                self.hass.async_create_task(self._async_send(service, payload))
            else:
                _LOGGER.warning("Service notify.%s introuvable, notification non envoyée", service)

    async def _async_send(self, service: str, payload: dict[str, Any]) -> None:
        try:
            await self.hass.services.async_call("notify", service, payload, blocking=True)
        except Exception:  # noqa: BLE001 - un téléphone injoignable ne doit pas bloquer les autres
            _LOGGER.exception("Échec de la notification via notify.%s", service)

    async def async_test(self) -> None:
        targets = [t.removeprefix("notify.") for t in self.option(CONF_NOTIFY)]
        if not targets:
            raise ServiceValidationError("Aucun téléphone choisi dans les réglages")
        if missing := [t for t in targets if not self.hass.services.has_service("notify", t)]:
            raise ServiceValidationError(f"Téléphone introuvable : {', '.join(missing)}")
        unit = next(iter(self.active), self.units[FRIDGE])
        value = "" if unit.value is None else f"{NAMES[unit.key]} à {degrees(unit.value)}. "
        payload = self._payload(unit.title("haut"), f"{value}Ceci est un test.", f"{DOMAIN}_test", "FRIGO_TEST", True)
        for target in targets:
            await self.hass.services.async_call("notify", target, payload, blocking=True)
