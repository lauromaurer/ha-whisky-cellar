# Climate values are read live, not stored

A Cabinet can be linked to a temperature and a humidity sensor of Home Assistant. The app stores only the entity ids and the target temperature range, and reads the current values from Home Assistant's API when they are shown. Home Assistant already records sensor history, draws graphs and runs automations; a second copy in the app's database would need polling, clean-up and a backup of data that exists elsewhere.

## Consequences

- Any sensor known to Home Assistant works, whatever its protocol; the app talks to no device itself.
- The app shows no climate history and sends no notifications.
- An unreachable sensor or Home Assistant is shown as "unavailable" and never breaks the storage view. A Cabinet without a sensor shows no climate.
