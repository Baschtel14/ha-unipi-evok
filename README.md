# Unipi Neuron (Evok) for Home Assistant

Custom integration that connects Unipi controllers to Home Assistant through the local [Evok](https://github.com/UniPiTechnology/evok) 3.x API. It is set up entirely in the UI and needs no cloud.

> [!IMPORTANT]
> This is an unofficial community project. It is not affiliated with, endorsed by or supported by Unipi Technology s.r.o. See [Trademarks and disclaimer](#trademarks-and-disclaimer).

> [!NOTE]
> This project is mainly developed by AI. Use it at your own risk.

## Features

- **Inputs and outputs:** relays, digital inputs and outputs, analog inputs and outputs, user LEDs and 1-Wire temperature sensors.
- **Advanced I/O functions:** pulse counters with reset, PWM duty cycle and frequency, the debounce time of digital inputs, and the mode of analog channels (e.g. voltage or current).
- **Live updates:** push over WebSocket, with regular polling as a fallback.
- **Automatic discovery:** controllers are found through the DHCP data of Home Assistant.
- **Handles IP address changes:** the controller is identified by model and serial number and found again by mDNS or DHCP.
- **Inverted inputs:** for normally closed contacts, e.g. of doors and windows.
- **Analog values in percent:** 0-100 % instead of volts or milliamperes, selectable for every channel.
- **Buttons:** digital inputs can be used as push buttons with short press and hold, also in [Switch Manager](#buttons).
- **Dimmable lights:** digital outputs with PWM can be used as lights with brightness instead of switches.
- **Selectable device structure:** one device per built-in section or one device per port.
- **Extension modules:** new modules and I/Os are added without a restart.
- **Access control:** supports the full-access and the read-only token of Evok, and HTTPS.
- **Diagnostics:** communication status, WebSocket status, Evok version and a diagnostics download without host, token and serial numbers.
- **Languages:** English and German.

## Requirements

- Home Assistant 2026.9 or newer
- A Unipi controller running Evok 3.x that Home Assistant can reach over the network

Evok 3 supports Neuron, Patron, Gate and Unipi 1.1 controllers and Unipi extension modules. This integration is developed for a Neuron M203; other models have not been tested but should be coverd.

## Installation

### Marketplace

[![Open your Home Assistant instance and open a repository in the Marketplace.](https://my.home-assistant.io/badges/marketplace_repository.svg)](https://my.home-assistant.io/redirect/marketplace_repository/?owner=Baschtel14&repository=ha-unipi-evok&category=Integration)

### HACS

1. In HACS, open the menu and select **Custom repositories**.
2. Add `https://github.com/Baschtel14/ha-unipi-evok` with the type **Integration**.
3. Download the integration and restart Home Assistant.

### Manual

1. Copy `custom_components/unipi_evok` to `/config/custom_components/`.
2. Restart Home Assistant.

## Prepare Evok

Evok 3.1 only listens on `127.0.0.1` by default. Change these settings in `/etc/evok/config.yaml` on the controller, then restart Evok:

```yaml
apis:
  port: 8080
  address: ""  # listen on all interfaces
  token: "<a long random string>"  # optional, recommended
  websocket:
    enabled: true  # push updates
```

- Without `token`, anyone who can reach the port can switch the outputs.
- With `read_token`, Home Assistant can read values but not change anything. Evok requires `token` to be set as well.

## Setup

Go to **Settings > Devices & services**. A Neuron or Patron with its default hostname (e.g. `M203-sn87`) and Evok on port 8080 can appear under **Discovered**. Otherwise select **Add integration > Unipi Neuron (Evok)** and enter the connection:

| Setting | Description |
|---|---|
| Host | IP address or hostname of the controller |
| Port | Port of the Evok API, 8080 by default |
| Token | Only needed if a token is set in Evok |
| Use HTTPS / Verify certificate | For access through an HTTPS reverse proxy |

The connection can be changed later with **Reconfigure**.

### Options

| Option | Default | Description |
|---|---|---|
| Use WebSocket push | On | Live updates, polling stays active as fallback |
| Polling interval | 30 s | Time between full polls |
| Device structure | Sections | One device per section or one device per port, see [Devices](#devices) |
| Digital outputs used as dimmable lights | None | Outputs with PWM that are one light instead of a switch with a separate PWM duty cycle |
| Inverted digital inputs | None | Inputs that are on while the contact is open, e.g. for doors and windows |
| Digital inputs used as buttons | None | Inputs with a push button, see [Buttons](#buttons) |
| Hold after | 500 ms | A longer press is a hold, a shorter one a normal press |
| Repeat hold every | 250 ms | Interval of the repeated `hold` event, 0 sends it only once |
| Analog inputs in percent | None | Inputs with 0-100 % of the range instead of the unit of the mode |
| Analog outputs in percent | None | Outputs with 0-100 % of the range instead of the unit of the mode |

The selection lists show short names, e.g. `DI1.01`. If you renamed the entity, or the device of the port, its name follows: `DI1.01 | Front door`. An alias set in Evok is shown if there is no other name.

- **Changing the device structure** moves the entities to new devices. Entity IDs and history are kept. The areas of the old devices and automations that use these devices have to be set again.
- **Changing the dimmable lights** removes the entities of the output and creates new ones with other entity IDs (`switch.` or `light.`). Automations and dashboards have to be adjusted, and the history does not carry over.
- **Changing the buttons** removes the binary sensor of the input and creates an event entity, or the other way round (`binary_sensor.` or `event.`). Automations and dashboards have to be adjusted, and the history does not carry over.
- **Changing the analog outputs to percent** keeps the entity, but automations then set percent instead of volts or milliamperes and have to be adjusted.
- **Changing the analog inputs to percent** also keeps the entity. Home Assistant can report the changed unit of the long-term statistics.

## Entities

Which entities are created depends on the hardware.

### Enabled by default

| Evok device | Entity | Description |
|---|---|---|
| `ro` | Switch | Relay |
| `do` | Switch or light | Digital output, a dimmable light if selected in the options |
| `di` | Binary sensor or event | Digital input, an event entity if selected as a button in the options |
| `led` | Light | User LED, on/off only |
| `temp` | Sensor | 1-Wire temperature |
| `modbus_slave` | Binary sensor (diagnostic) | Communication with a section or an extension |
| Controller | Sensor (diagnostic) | Evok version |
| Controller | Binary sensor (diagnostic) | WebSocket connection |

### Disabled by default

Enable these in the entity settings of the device if you need them.

| Evok device | Entity | Description |
|---|---|---|
| `ai` | Sensor | Analog input, unit depends on the mode, or percent if selected in the options |
| `ai`, `ao` | Select | Mode of the analog channel, e.g. voltage or current |
| `ao` | Number | Analog output, unit and range depend on the mode, or 0-100 % if selected in the options |
| `di` | Sensor | Pulse counter |
| `di` | Button | Reset the pulse counter |
| `di` | Number | Debounce time in ms |
| `do` | Number | PWM duty cycle, 0-100 % (not for lights) |
| `do` | Number | PWM frequency |

### Good to know

- **Debounce time:** a digital input only changes after its signal has been stable for this time. 0 turns the debounce off.
- **Door and window contacts:** Home Assistant shows a door or window as open while its binary sensor is on. If the contact is closed while the door is closed, invert the input. Then select **Door** or **Window** under **Show as** in the settings of the entity. The pulse counter is not inverted.
- **Percent of analog channels:** 0 % and 100 % are the limits of the current mode, e.g. 0 and 10 V or 0 and 20 mA. A 4-20 mA signal therefore starts at 20 %. Resistances stay in ohms.
- **Dimmable lights:** they turn on at 100 % unless a brightness is given, the last brightness is not stored. If a lamp flickers, raise the PWM frequency of the output. Outputs without PWM and relays stay switches.
- **After a power loss** the controller loads the settings stored in its non-volatile memory. The integration does not store changes of the debounce time or PWM there.
- **Analog mode:** check the wiring before you change the mode. Evok sets an analog output to 0 when its mode changes.
- **Resistance mode of `ao`:** the value is a measurement and cannot be set.
- **PWM duty cycle:** a value above 0 replaces the switch state of the output. Using the switch ends the PWM.
- **PWM frequency:** it applies to all outputs of the same group. The step size grows at high frequencies because the hardware cannot produce every value.

## Buttons

A digital input cannot tell whether a push button or a switch is connected to it. Select the inputs with a push button in the options. The WebSocket has to be turned on because polling is too slow for buttons.

Every press is sent as the event `unipi_evok.keypress` on the event bus and also updates the event entity:

| Moment | `type` on the event bus | Event entity |
|---|---|---|
| Button pressed | `init` | `press_start` |
| Released after a short press | `press` | `press_end` |
| Held, repeated until the release | `hold` | `long_press_start` (once) |
| Released after a hold | `hold_released` | `long_press_end` |

`hold` is repeated for up to 60 seconds. If the connection is lost during a hold, `hold_released` is sent right away.

```yaml
event_type: unipi_evok.keypress
data:
  id: m203-sn87_1_01  # controller and circuit
  type: press
  circuit: "1_01"
  name: Digital input 1.01
  entity_id: event.digital_input_1_01
```

`hold` also contains `repeat`, which starts at 0. Example of an automation trigger:

```yaml
triggers:
  - trigger: event
    event_type: unipi_evok.keypress
    event_data:
      id: m203-sn87_1_01
      type: press
```

### Switch Manager

1. Copy [`unipi-evok-button.yaml`](blueprints/switch_manager/unipi-evok-button.yaml) to `/config/blueprints/switch_manager/`.
2. Run the action `switch_manager.reload` or restart Home Assistant.
3. Add a switch with the blueprint **Unipi digital input (button)** for every button. The identifier is the `id` of the event, e.g. `m203-sn87_1_01`.

The action **hold** runs with every repeated event, e.g. to dim a light step by step. The option to loop until the release is not needed.

## Devices

- **Controller:** main device with model, serial number and Evok version, e.g. "Unipi M203 SN87". 1-Wire sensors belong to it.
- **Sections (default):** the built-in I/O groups are child devices of the controller.
- **Ports (option):** every relay, input and output is a child device with all its entities, e.g. a digital input with its counter and debounce time. User LEDs and the communication status of the sections then belong to the controller.
- **Extension modules:** separate devices connected through the controller. Every unit on a serial bus (Modbus RTU) counts as an extension.

## Web interface

**Visit** on the device page of the controller opens the Evok web interface at `http://<host>/`. It is part of the optional package `evok-web` and can be installed on the controller with `sudo apt install evok-web`. If the integration is connected by HTTPS, the address and port of this connection are used.

## IP address changes

If a controller set up by IP address stops responding, the integration looks for it by its default hostname (e.g. `m203-sn87`), first by mDNS and then in the DHCP data of Home Assistant. It only uses a new address if a controller with the same model and serial number answers there.

- The controller must have been connected before and must keep its default hostname.
- mDNS usually works only within the same network segment and needs support on the controller.
- For a controller in another subnet or VLAN, Home Assistant needs a router integration whose device trackers provide IP address, MAC address and hostname. You can check the known devices under **Settings > System > Network > DHCP browser**.
- If you enter a hostname instead of an IP address, it is never replaced. Your DNS must then point to the current address.

## Trademarks and disclaimer

This is an independent, non-commercial community project. It is not affiliated with, authorized, sponsored, endorsed or supported by Unipi Technology s.r.o., the Home Assistant project or the Open Home Foundation.

"Unipi", "Neuron", "Patron", "Evok" and other product names, logos and brands are the property of their respective owners. They are used only to identify the compatible hardware and software and do not imply any affiliation or endorsement. The [license](LICENSE) of this project does not grant any rights to these names, logos or brands.

Please report problems with this integration in the [issue tracker](https://github.com/Baschtel14/ha-unipi-evok/issues), not to Unipi support.

The software is provided without warranty. Do not use it for safety-critical functions.

## License

[MIT](LICENSE) © 2026 Baschtel14
