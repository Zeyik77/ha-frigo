"""Tests dans un vrai cœur Home Assistant."""
from datetime import datetime, timedelta
import json
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest
import voluptuous as vol
import yaml
from homeassistant.exceptions import ServiceValidationError
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import MockConfigEntry, async_fire_time_changed

from custom_components.frigo.const import CARD_FILE, DEFAULTS, VERSION
from custom_components.frigo.unit import degrees, lasting, since

D = "frigo"
S = "sensor.frigo_congelateur_etat"
F, C = "sensor.capteur_t_h_frigo_temperature", "sensor.capteur_t_h_congelateur_temperature"
DOOR = "binary_sensor.porte_frigo"
PHONE = "notify.mobile_app_iphone_thomas"
TZ = ZoneInfo("Europe/Paris")
T0 = datetime(2026, 12, 30, 12, 0, tzinfo=TZ)


@pytest.fixture(autouse=True)
def _custom(enable_custom_integrations):
    yield


def temp(hass, entity, value):
    hass.states.async_set(entity, str(value), {"device_class": "temperature", "unit_of_measurement": "°C"})


@pytest.fixture
async def ha(hass, freezer):
    await hass.config.async_set_time_zone("Europe/Paris")
    freezer.move_to(T0)
    temp(hass, F, 4)
    temp(hass, C, -18)
    hass.states.async_set(DOOR, "off")
    hass.sent = []

    async def notify(call):
        hass.sent.append(dict(call.data))

    hass.services.async_register("notify", "mobile_app_iphone_thomas", notify)
    return hass


async def setup(hass, frigo=None, **options):
    e = MockConfigEntry(domain=D, title="Frigo", options={
        "frigo": {"temperature": F, **(frigo or {})}, "congelateur": {"temperature": C}, "notify": [PHONE], **options})
    e.add_to_hass(hass)
    assert await hass.config_entries.async_setup(e.entry_id)
    await hass.async_block_till_done()
    return e


async def wait(hass, freezer, minutes):
    """Avance par pas de 30 secondes, comme en vrai."""
    for _ in range(int(minutes * 2)):
        freezer.tick(30)
        async_fire_time_changed(hass)
        await hass.async_block_till_done()


async def put(hass, entity, value):
    temp(hass, entity, value)
    await hass.async_block_till_done()


def titles(hass):
    return [n["title"] for n in hass.sent if "title" in n]


def unit(hass, i=0):
    return hass.states.get(S).attributes["appliances"][i]


async def test_same_as_automation(ha, freezer):
    """Mêmes seuils, délai de 10 min, rappel toutes les 30 min, puis retour à la normale."""
    await setup(ha)
    await put(ha, F, 9.2)
    await wait(ha, freezer, 9.5)
    assert ha.sent == [] and unit(ha)["stage"] == "surveillance"
    await wait(ha, freezer, 1)
    assert titles(ha) == ["⚠️ Frigo trop chaud"]
    assert ha.sent[0]["message"] == "9,2 °C depuis 10 min. Limite : 8 °C."
    assert ha.states.get(S).state == "alerte" and ha.states.get("binary_sensor.frigo_alerte").state == "on"
    await put(ha, F, 11.4)
    await wait(ha, freezer, 61)
    assert titles(ha) == ["⚠️ Frigo trop chaud"] * 3
    await put(ha, F, 7.5)
    await wait(ha, freezer, 6)
    assert titles(ha)[3:] == ["✅ Frigo revenu à la normale"]
    assert ha.sent[-1]["message"] == "7,5 °C. Monté à 11,4 °C, hors limites pendant 1:11."
    assert ha.sent[-1]["data"]["tag"] == ha.sent[0]["data"]["tag"]
    assert unit(ha)["incidents"][0]["peak"] == 11.4 and unit(ha)["stage"] == "normal"


@pytest.mark.parametrize(("entity", "value", "title"), [
    (F, -0.5, "⚠️ Frigo trop froid"), (C, -14.9, "⚠️ Congélateur remonte en température")])
async def test_other_limits(ha, freezer, entity, value, title):
    await setup(ha)
    await put(ha, entity, value)
    await wait(ha, freezer, 11)
    assert titles(ha) == [title]


@pytest.mark.parametrize(("entity", "value"), [(F, 8), (F, 0), (C, -15), (C, -40)])
async def test_limits_included(ha, freezer, entity, value):
    await setup(ha)
    await put(ha, entity, value)
    await wait(ha, freezer, 20)
    assert ha.sent == []


async def test_short_excursion(ha, freezer):
    await setup(ha)
    for _ in range(3):
        await put(ha, F, 9)
        await wait(ha, freezer, 8)
        await put(ha, F, 6)
        await wait(ha, freezer, 1)
    assert ha.sent == [] and unit(ha)["incidents"] == []


async def test_lost_sensor_is_not_normal(ha, freezer):
    """L'automatisation d'origine annonçait un retour à la normale."""
    await setup(ha)
    await put(ha, C, -9)
    await wait(ha, freezer, 11)
    ha.states.async_set(C, "unavailable")
    await wait(ha, freezer, 40)
    assert titles(ha) == ["⚠️ Congélateur remonte en température"]
    assert unit(ha, 1)["stage"] == "alerte"
    await wait(ha, freezer, 25)
    assert titles(ha)[1:] == ["🔋 Capteur du congélateur muet"]


async def test_frozen_sensor(ha, freezer):
    await setup(ha)
    for _ in range(13):
        await wait(ha, freezer, 60)
        await put(ha, C, -18.1 if _ % 2 else -18.2)
    assert titles(ha) == ["🔋 Capteur du frigo muet"]
    assert unit(ha)["stage"] == "muet"
    await put(ha, F, 4.1)
    assert unit(ha)["stage"] == "normal"


async def test_flutter_around_limit(ha, freezer):
    await setup(ha)
    await put(ha, F, 8.4)
    await wait(ha, freezer, 11)
    for value in (7.9, 8.1) * 3:
        await put(ha, F, value)
        await wait(ha, freezer, 2)
    assert titles(ha) == ["⚠️ Frigo trop chaud"]


async def test_restart_keeps_alert(ha, freezer):
    e = await setup(ha)
    await put(ha, F, 10)
    await wait(ha, freezer, 11)
    assert await ha.config_entries.async_unload(e.entry_id)
    await wait(ha, freezer, 5)
    assert await ha.config_entries.async_setup(e.entry_id)
    await wait(ha, freezer, 20)
    assert len(titles(ha)) == 1
    await wait(ha, freezer, 6)
    assert len(titles(ha)) == 2
    assert "depuis 40 min" in ha.sent[-1]["message"]


async def test_seen_from_phone(ha, freezer):
    await setup(ha)
    await put(ha, F, 10)
    await wait(ha, freezer, 11)
    action = ha.sent[0]["data"]["actions"][0]["action"]
    ha.bus.async_fire("mobile_app_notification_action", {"action": action})
    await wait(ha, freezer, 65)
    assert len(titles(ha)) == 1
    await put(ha, F, 5)
    await wait(ha, freezer, 6)
    assert titles(ha)[1:] == ["✅ Frigo revenu à la normale"]


async def test_hot_to_cold(ha, freezer):
    await setup(ha)
    await put(ha, F, 10)
    await wait(ha, freezer, 11)
    await put(ha, F, -1)
    await wait(ha, freezer, 11)
    assert titles(ha) == ["⚠️ Frigo trop chaud", "⚠️ Frigo trop froid"]


async def test_door(ha, freezer):
    await setup(ha, {"door": DOOR})
    ha.states.async_set(DOOR, "on")
    await ha.async_block_till_done()
    assert unit(ha)["stage"] == "porte" and unit(ha)["days"][-1]["opens"] == 1
    await wait(ha, freezer, 2.5)
    assert titles(ha) == ["🚪 Porte du frigo ouverte"]
    ha.states.async_set(DOOR, "unavailable")
    ha.states.async_set(DOOR, "on")
    await wait(ha, freezer, 5)
    assert len(titles(ha)) == 2 and unit(ha)["days"][-1]["opens"] == 1
    ha.states.async_set(DOOR, "off")
    await ha.async_block_till_done()
    assert ha.sent[-1]["message"] == "clear_notification" and unit(ha)["stage"] == "normal"


async def test_options(ha, freezer):
    await setup(ha, repeat=0, back=False, critical=True)
    await put(ha, F, 10)
    await wait(ha, freezer, 90)
    assert len(titles(ha)) == 1 and ha.sent[0]["data"]["push"]["interruption-level"] == "critical"
    await put(ha, F, 5)
    await wait(ha, freezer, 6)
    assert len(titles(ha)) == 1 and ha.sent[-1]["message"] == "clear_notification"


async def call(hass, name, **data):
    await hass.services.async_call(D, name, data, blocking=True)
    await hass.async_block_till_done()


async def test_configure(ha, freezer):
    e = await setup(ha)
    await call(ha, "configure", appliance="congelateur", high=-12.5, delay=5)
    await call(ha, "configure", repeat=60)
    assert unit(ha, 1)["settings"]["high"] == -12.5 and unit(ha, 1)["settings"]["temperature"] == C
    assert ha.states.get(S).attributes["settings"]["repeat"] == 60
    assert e.options["frigo"] == {"temperature": F}
    for bad in ({"appliance": "frigo", "low": 9}, {"appliance": "frigo", "repeat": 5}, {"high": 5}):
        with pytest.raises(ServiceValidationError):
            await call(ha, "configure", **bad)
    with pytest.raises(vol.Invalid):
        await call(ha, "configure", appliance="four", high=5)
    await call(ha, "configure", appliance="frigo", temperature="")
    assert ha.states.get("binary_sensor.frigo_alerte").state == "unavailable"
    assert ha.states.get(S).state == "normal"


async def test_new_sensor_forgets_old_measures(ha, freezer):
    await setup(ha)
    await put(ha, F, 10)
    await wait(ha, freezer, 11)
    temp(ha, "sensor.autre", 5)
    await call(ha, "configure", appliance="frigo", temperature="sensor.autre")
    assert unit(ha)["alert"] is None and unit(ha)["days"][-1]["max"] == 5


async def test_replay(ha, freezer):
    e = await setup(ha)
    u = e.runtime_data.units["frigo"]
    u.reset()
    start = dt_util.utcnow() - timedelta(days=3)
    u.replay([(start + timedelta(minutes=m), v) for m, v in ((0, 4), (10, 9), (15, 12), (40, 5), (60, 9), (65, 4), (90, -2), (110, 3))])
    assert [(i["side"], i["peak"]) for i in u.incidents] == [("haut", 12), ("bas", -2)]
    assert u.pending is None and u.days["2026-12-27"] == {"min": -2, "max": 12}


async def test_test_button(ha):
    await setup(ha)
    await ha.services.async_call("button", "press", {"entity_id": "button.frigo_congelateur_tester"}, blocking=True)
    assert "test" in ha.sent[0]["message"]
    await call(ha, "configure", notify=[])
    with pytest.raises(ServiceValidationError):
        await call(ha, "test")


async def test_config_flow(ha):
    flow = await ha.config_entries.flow.async_init(D, context={"source": "user"})
    hints = {str(k): (k.description or {}).get("suggested_value") for k in flow["data_schema"].schema}
    assert hints["frigo"] == F and hints["congelateur"] == C
    again = await ha.config_entries.flow.async_configure(flow["flow_id"], {})
    assert again["errors"] == {"base": "no_sensor"}
    done = await ha.config_entries.flow.async_configure(flow["flow_id"], {"frigo": F, "congelateur": C, "notify": [PHONE]})
    assert done["type"] == "create_entry"
    await ha.async_block_till_done()
    assert ha.states.get(S).state == "normal"


def test_text():
    assert [degrees(v) for v in (-18.04, 8.0, -0.04, 4.25)] == ["−18 °C", "8 °C", "0 °C", "4,2 °C"]
    assert [lasting(timedelta(minutes=m)) for m in (0, 59, 60, 71, 3000)] == ["1 min", "59 min", "1:00", "1:11", "2 jours"]


def test_files():
    base = Path(__file__).parents[1] / "custom_components" / D
    assert json.loads((base / "manifest.json").read_text())["version"] == VERSION
    card = (base / "frontend" / CARD_FILE).read_text()
    assert f'VERSION = "{VERSION}"' in card
    assert f"## {VERSION}\n" in (base.parents[1] / "CHANGELOG.md").read_text()
    services = yaml.safe_load((base / "services.yaml").read_text())
    for lang in ("fr", "en"):
        texts = json.loads((base / "translations" / f"{lang}.json").read_text())["services"]
        assert {k: set((v or {}).get("fields", {})) for k, v in services.items()} == {k: set(v.get("fields", {})) for k, v in texts.items()}
    assert set(DEFAULTS) <= set(services["configure"]["fields"])


async def test_since(ha):
    now = T0
    assert [since(now - timedelta(minutes=m), now) for m in (40, 122, 900, 4000)] == ["40 min", "09:58", "hier 21:00", "le 27/12 à 17:20"]
