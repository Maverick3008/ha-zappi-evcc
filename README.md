# Zappi evcc bridge

This Home Assistant integration maps myenergi entities to an evcc Home Assistant Charger. It uses existing Home Assistant integrations and stores no cloud credentials.

## Installation and upgrade

1. Install the integration from this repository in HACS. For the beta, select version 0.2.0b4 with pre-releases enabled. Restart Home Assistant.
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

## Beta 2 phase selection and stop feedback

Update with evcc off and restart Home Assistant. Existing mode-control options are retained. The bridge looks for one enabled myenergi phase selector on the same device and config entry as the charge mode. Check the bridge switch attributes `phase_selector` and `pending_mode` in Developer Tools. If discovery is ambiguous or no selector is registered, the bridge logs a warning and retains beta 1 mode behavior without changing phases.

| Mode | Requested Zappi setting |
|---|---|
| Eco | 1 (single phase) |
| Eco+ | auto |
| Fast | 3 |
| Stopped | unchanged |

The selector controls the Zappi Eco settings. Actual AC power and active phases depend on the charger and vehicle. When a change is required, the bridge waits for Stopped, a non-charging plug status and zero measured power. It requests the setting and waits for confirmation before enabling. Allow up to 90 seconds plus service latency for phase feedback. Withdrawn permissions and unloads cancel pending starts. No measured power or plug states are fabricated.

After stopping, the bridge requests refreshes of the myenergi plug sensor and its shared coordinator after approximately 5, 15 and 30 seconds, stopping early on confirmation. Persistent mismatches are logged. The independent evcc poll interval can still produce a transient warning. For rollback to beta 1, stop the loadpoint, reinstall v0.2.0b1, restart Home Assistant and check the phase preference on the charger.

## Beta 3 start feedback

With mode control enabled, each new Eco, Eco+ or Fast command starts a bounded refresh sequence. The bridge requests a myenergi coordinator update through the plug sensor after about 5, 15 and 30 seconds, including after a phase change. Cloud latency can shift these times. Checks stop when the expected mode, Charging and positive measured power agree. Waiting for surplus is valid. Waiting alone never triggers a retry or withdraws permission. Stop, a different mode or unloading cancels obsolete checks. The normal polling interval and evcc's own refresh cycle are unchanged. Existing beta 2 settings carry over.

## Beta 4 delayed phase feedback

With an identified phase selector the bridge allows one second for evcc mode and Always charge updates to arrive together. Off cancels queued starts without this delay. Before a direct start the bridge requests fresh data. An outstanding phase write survives a change of target within the running integration. The switch attribute `pending_phase` shows which acknowledgement is outstanding. A cached 1 cannot satisfy a pending auto request. The bridge waits for auto, requests 1 and waits for that confirmation before starting Eco. If confirmation times out, check myenergi feedback and the charger before retrying.

During a managed session a conflicting phase setting, including a manual change, triggers a pause. The bridge waits for Stopped, an idle plug and 0 W before correcting once. Another mismatch stops the session and logs a warning. Stop evcc before manually changing phase settings. This guard tracks the reported selector, not individual conductor currents. Eco still follows available surplus above its minimum.

To update, stop evcc, install v0.2.0b4 through HACS and restart Home Assistant. Keep the existing options. Verify Smart with Always charge selects Eco and phase 1. Then check Smart with PV permission selects Eco+ and auto. To revert, stop evcc, install v0.2.0b3, restart and verify the selector.
