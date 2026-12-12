# Zappi evcc bridge

This Home Assistant integration maps myenergi entities to an evcc Home Assistant Charger. It uses existing Home Assistant integrations and stores no cloud credentials.

## Installation and upgrade

1. Install the integration from this repository in HACS. For the beta, select version 0.2.0b1 with pre-releases enabled. Restart Home Assistant.
2. Keep existing entries. For a new entry, add **Zappi evcc bridge** and select the myenergi charge mode, maximum current, charging power and plug status.
3. In evcc select the bridge plug state (A/B/C), the same bridge switch for enabled status and control, the bridge maximum current and the bridge power sensor (W) as a separate meter.
4. Existing installations retain Fast/Stopped and current forwarding by default. To enable the beta behavior, stop charging in evcc first. In Home Assistant go to **Settings → Devices & services → Zappi evcc bridge → Configure**. Enable mode control and select these four evcc entities from the same loadpoint.

| Field | Example entity pattern |
|---|---|
| Mode | select.evcc_NAME_mode |
| Always charge | select.evcc_NAME_always_charge |
| Smart cost active | binary_sensor.evcc_NAME_smart_cost_active |
| Plan active | binary_sensor.evcc_NAME_plan_active |

## Mode control

| Condition in priority order | Zappi |
|---|---|
| Permission withdrawn, mode off or unknown | Stopped |
| Now | Fast |
| Smart during an active low-cost or scheduled slot | Fast |
| Smart with Always charge on or once | Eco |
| Other Smart permission | Eco+ |

Only an evcc switch-on grants permission from a stopped state. Changing inputs can switch modes during a session. An unavailable Always charge selection defaults to Eco+ in Smart outside tariff and plan slots. The bridge does not create tariffs or plans. A minimum SoC request alone does not select Fast.

**Power limits:** In mode control the number records evcc requests locally and never writes amperes to myenergi. Its value is not a measured current. Use this mode only when independent site and charger limits are sufficient and evcc current limiting is not required for load management. Check the existing Zappi current limit. Fast can use the full available power. Configure phase switching and minimum green level on the Zappi separately. For solar only use 100% green in Eco+. EVCC may still pause charging and may assume three phases for estimates.

## Verification and rollback

Check Stopped, Eco+, Eco and Fast on the physical charger and verify charging power, including a loss of surplus. Allow time for cloud updates. To roll back, stop charging, disable mode control and save. This restores current forwarding. No entity needs to be recreated.

Run Python 3.12 with Home Assistant 2025.1.4 and pytest installed, then run `python -m pytest -q`. Tests use simulated entity states and services. They do not operate a charger.
