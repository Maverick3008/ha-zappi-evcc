# Zappi evcc bridge

This Home Assistant integration maps myenergi entities to an evcc Home Assistant Charger. It uses existing Home Assistant integrations and stores no cloud credentials.

## Installation and upgrade

1. Install the integration from this repository in HACS. For the beta, select version 0.2.0b6 with pre-releases enabled. Restart Home Assistant.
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
| Other Smart permission with at least 1400 W of available solar surplus at entry | Eco+ |
| Other Smart request without confirmed surplus at entry | Stopped |

Only an evcc switch-on grants permission from a stopped state. Changing inputs can switch modes during a session. An unavailable Always charge selection uses the same solar check in Smart outside tariff and plan slots. The bridge does not create tariffs or plans. A minimum SoC request alone does not select Fast.

**Power limits:** In mode control the number records evcc requests locally and never writes amperes to myenergi. Its value is not a measured current. Use this mode only when independent site and charger limits are sufficient and evcc current limiting is not required for load management. Check the existing Zappi current limit. Fast can use the full available power. Configure phase switching and minimum green level on the Zappi separately. For solar only use 100% green in Eco+. EVCC may still pause charging and may assume three phases for estimates.

## Beta 5 solar check

Update with evcc off, install v0.2.0b5 in HACS and restart Home Assistant. Existing mode-control settings are retained. The check is automatic for the following default Home Assistant names. Override individual power sensors under Configure if needed. Verify the resolved IDs in the bridge switch attribute `solar_sources`. Use the same EVCC site and loadpoint as the mode input.

| Measurement | Default | Convention |
|---|---|---|
| Solar generation | sensor.evcc_pv_power | positive generation |
| Grid | sensor.evcc_grid_power | positive import |
| Home battery | sensor.evcc_battery_power | positive discharge |
| Loadpoint | sensor.evcc_NAME_charge_power | derived from select.evcc_NAME_mode |

The bridge converts W and kW. Before entering Eco+, available power is the lower of PV generation and the loadpoint power minus grid import and positive battery discharge, floored at zero. This counts solar power already consumed by a charging vehicle. Export is negative grid import. There is no separate reserve added to the 1400 W minimum. An absent default battery sensor is treated as no battery. Select it explicitly if it was renamed. An unavailable configured battery sensor blocks solar starts.

Missing, invalid or stale required readings (over 150 seconds) block entry. Grid and loadpoint reporting times must be within 15 seconds. The bridge checks again after a phase transition. If Always charge ends without enough surplus, it stops without requesting auto or Eco+. New PV readings alone cannot start the car. EVCC must grant permission. When already in Eco+, EVCC and the charger regulate temporary fluctuations. A zero or unavailable PV report stops the solar session. This is a start check, not a guarantee of zero grid imports. It does not change Fast, active plan or tariff slots, Always charge or legacy control.

To revert to beta 4, stop EVCC, clear any optional power overrides in Configure, install v0.2.0b4 and restart. Beta 4 lacks this solar check.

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

## Beta 6 permission and device feedback

With mode control enabled, keep using the same bridge switch for EVCC enabled status and control. During a phase change or a confirmed solar wait, the switch can be on while myenergi reports Stopped. This represents an accepted EVCC permission while the bridge temporarily inhibits output. For actual charging use plug state C and the measured power. Automations that need the wallbox setting itself should read the myenergi mode or the switch attribute `zappi_mode`.

Start and stop feedback checks are bounded to three attempts (about 5, 15 and 30 seconds plus service latency). Phase confirmation has its own 90-second schedule. Once verification fails, the switch exposes the device state again and records a warning. A rejected service call fails immediately. Missing myenergi feedback still makes the switch unavailable. Manual changes outside transitions remain visible.

When Always charge ends without enough surplus, the charger stays stopped. A solar wait ends when EVCC turns off. An early return to solar charging requires a renewed EVCC decision and sufficient surplus. The bridge derives `binary_sensor.evcc_NAME_enabled` and `sensor.evcc_NAME_pv_action` from the configured mode ID for this check. If these entities are renamed, a new explicit enable may be needed. PV readings alone do not enable charging.

| Switch attribute | Meaning |
|---|---|
| evcc_permission | Permission retained by the bridge |
| zappi_mode | Latest reported myenergi mode |
| sync_status | synced, switching, starting, stopping, waiting_for_surplus, mismatch, unavailable or legacy |
| sync_fault | Last failed verification or command until the next transition |

Stop evcc before updating via HACS, then restart Home Assistant. No new settings are required for standard entity names. Check the switch state through a phase change and after disabling Always charge at night. No alerts are deleted. For rollback stop evcc, reinstall v0.2.0b5 and restart.
