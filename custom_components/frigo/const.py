"""Constantes de l'intégration Frigo et congélateur."""

from datetime import timedelta
from typing import Any

from homeassistant.const import Platform

DOMAIN = "frigo"
VERSION = "1.0.1"
PLATFORMS = [Platform.BINARY_SENSOR, Platform.BUTTON, Platform.SENSOR]

CARD_FILE = "frigo-card.js"
CARD_URL = f"/{DOMAIN}/{CARD_FILE}"

# Réglages de chaque appareil
CONF_TEMPERATURE = "temperature"
CONF_DOOR = "door"
CONF_POWER = "power"
CONF_HIGH = "high"
CONF_LOW = "low"  # frigo seulement
CONF_DELAY = "delay"  # minutes hors limites avant l'alerte
CONF_DOOR_DELAY = "door_delay"  # minutes porte ouverte avant l'alerte, 0 pour aucune
# Réglages communs
CONF_NOTIFY = "notify"
CONF_REPEAT = "repeat"  # minutes entre deux rappels, 0 pour aucun
CONF_CRITICAL = "critical"
CONF_BACK = "back"  # prévenir du retour à la normale
CONF_SILENT = "silent"  # prévenir quand un capteur ne répond plus

FRIDGE, FREEZER = "frigo", "congelateur"
NAMES = {FRIDGE: "Frigo", FREEZER: "Congélateur"}
OF = {FRIDGE: "du frigo", FREEZER: "du congélateur"}

_COMMON: dict[str, Any] = {CONF_TEMPERATURE: "", CONF_DOOR: "", CONF_POWER: "", CONF_DELAY: 10, CONF_DOOR_DELAY: 2}
APPLIANCE_DEFAULTS: dict[str, dict[str, Any]] = {
    FRIDGE: {**_COMMON, CONF_HIGH: 8.0, CONF_LOW: 0.0},
    FREEZER: {**_COMMON, CONF_HIGH: -15.0, CONF_LOW: None},
}
DEFAULTS: dict[str, Any] = {CONF_NOTIFY: [], CONF_REPEAT: 30, CONF_CRITICAL: False, CONF_BACK: True, CONF_SILENT: True}

STAGES = ["normal", "porte", "surveillance", "muet", "alerte"]  # du moins grave au plus grave

DAYS = 30
TICK = timedelta(seconds=30)
BACK_AFTER = timedelta(minutes=5)  # dans les limites aussi longtemps : retour à la normale confirmé
LOST_AFTER = timedelta(hours=1)  # capteur indisponible
FROZEN_AFTER = timedelta(hours=12)  # capteur qui ne change plus du tout : pile vide, le plus souvent
DOOR_REPEAT = timedelta(minutes=5)
DOOR_MAX = 12
ACTION_SEEN = "FRIGO_VU_"
