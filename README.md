# Frigo et congélateur pour Home Assistant

Intégration avec carte incluse : elle surveille la température du frigo et du congélateur, prévient sur le téléphone et garde les 30 derniers jours. Elle lit les capteurs existants, sans les renommer ni les modifier.

![Frigo normal, congélateur en alerte et réglages](images/apercu.png)

## Installation avec HACS

[![Ouvrir dans HACS](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=Zeyik77&repository=ha-frigo&category=integration)

1. Toucher le bouton, ou dans HACS : menu ⋮ → Dépôts personnalisés, coller `https://github.com/Zeyik77/ha-frigo`, type **Intégration**.
2. Télécharger **Frigo et congélateur**, puis redémarrer Home Assistant.
3. Paramètres → Appareils et services → Ajouter une intégration → **Frigo et congélateur**. Vérifier les capteurs proposés et choisir les téléphones.
4. Sur un tableau de bord : Ajouter une carte → **Frigo et congélateur**. Recharger la page si elle n'apparaît pas.

```yaml
type: custom:frigo-card
appliance: both   # both, frigo ou congelateur
compact: false    # true : bannière seule
```

## Alertes

| | Au départ |
|---|---|
| Frigo trop chaud | au-dessus de 8 °C pendant 10 min |
| Frigo trop froid | en dessous de 0 °C pendant 10 min |
| Congélateur qui remonte | au-dessus de −15 °C pendant 10 min |
| Rappel | toutes les 30 min, jusqu'au retour à la normale ou à « J'ai vu » |
| Retour à la normale | après 5 min dans les limites |
| Porte ouverte | après 2 min, puis toutes les 5 min pendant une heure au plus, si un capteur est choisi |
| Capteur muet | indisponible depuis 1 h, ou figé depuis 12 h |

Limites, délais, rappel, téléphones et alerte critique se règlent sur la carte, derrière la roue crantée. Toute personne qui a accès au tableau de bord peut donc les changer.

## Fonctionnement

- **Capteur muet pendant une alerte** : l'alerte reste ouverte, aucun retour à la normale n'est annoncé.
- **Redémarrage** : l'alerte en cours et ses rappels reprennent.
- **30 derniers jours** : au premier démarrage, l'intégration reprend ce que Home Assistant a gardé, puis tient son propre historique. Les alertes passées sont recalculées avec les limites du moment.

## Entités et actions

- `sensor.frigo_congelateur_etat` : normal, porte, surveillance, muet ou alerte.
- `binary_sensor.frigo_alerte` et `binary_sensor.congelateur_alerte`.
- `button.frigo_congelateur_tester`.
- Actions `frigo.configure`, `frigo.acknowledge` et `frigo.test`.
