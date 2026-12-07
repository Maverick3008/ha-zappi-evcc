# ha-zappi-evcc

A Home Assistant custom integration that presents existing myenergi Zappi entities as a compact set of entities for **evcc** to consume. It does not talk to the Zappi or myenergi cloud directly: it reads/writes the source entities already maintained by your myenergi integration.

## Confirmed mapping

| Purpose | Existing HA entity / values | Bridge entity behavior |
|---|---|---|
| Charging enable | Existing Charge Mode `select` | On → select **Fast**; Off → **Stopped** |
| Maximum charge current | `number.zappi_charger_max_current_a` | Writable number forwarding the selected amperage |
| Charging power | `sensor.hub_24278485_myenergi_hub_24278485_power_charging` | Read-only power sensor in W |
| Plug / charging state | Existing Plug status sensor | `EV Disconnected` → `A`; `EV Connected` or `Waiting for EV` → `B`; `Charging` → `C` |

The plug-status source entity ID is not included in the confirmed context, and the Charge Mode entity ID is not confirmed either. Select both during setup. The power sensor and max-current number are prefilled with the confirmed IDs and can be changed if your entity IDs differ.

## Installation (HACS custom repository)

1. In HACS, open **Integrations → ⋮ → Custom repositories**.
2. Add the GitHub repository URL after you create/publish this repository; choose **Integration** as the category.
3. Install **Zappi evcc bridge**, then restart Home Assistant.
4. Go to **Settings → Devices & services → Add integration**, search for **Zappi evcc bridge**, and select the Charge Mode `select` and Plug status source `sensor`. Confirm/edit the power and current entity IDs.
5. In evcc, configure its Home Assistant integration/source to consume the generated bridge entities.

Alternatively, copy `custom_components/ha_zappi_evcc` into `<config>/custom_components/ha_zappi_evcc/` and restart Home Assistant. HACS is the intended distribution route here; no repository has been published or connected to GitHub by this scaffold task.

## Entities created

Entities use the `Zappi evcc bridge` device name. Their generated entity IDs are based on `switch.zappi_evcc_bridge_charging_enabled`, `number.zappi_evcc_bridge_max_current`, `sensor.zappi_evcc_bridge_charging_power`, and `sensor.zappi_evcc_bridge_plug_state` (Home Assistant may adjust IDs to avoid collisions). The last sensor reports literal evcc state letters A/B/C; check your evcc version's expected HA entity configuration before relying on it.

## Requirements

- Home Assistant with the myenergi integration already configured and exposing the source entities above.
- The Charge Mode entity must be a `select` with options `Fast` and `Stopped`.
- The current entity must be a writable `number`; power and plug status sources must be sensors.
- No API keys, cloud credentials, or tokens are requested or stored.

## Troubleshooting

- Missing source entities: confirm their exact entity IDs and domains in **Developer tools → States**, then reconfigure the integration.
- Charge mode options differ: this implementation deliberately uses the confirmed labels `Fast` and `Stopped`; a different locale/options list needs a code or configuration adjustment.
- Unknown plug status: the bridge reports `unknown`; verify the source state's exact text.

## Development

Run tests with `pytest -q` in a Home Assistant development environment. See [QUALITY_SCALE.md](docs/QUALITY_SCALE.md) for the quality-scale status and remaining work. This is an initial scaffold, not a certified Home Assistant or evcc integration.
