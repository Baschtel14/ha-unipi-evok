# Changelog

## Unreleased

### Added
- GitHub workflows: validation with hassfest and HACS, and automatic releases with the text of this changelog.
- Integration category in the manifest.

## 1.8.1

### Changed
- The selection lists in the options show short names like `DI1.01`, followed by the name of a renamed entity or device, e.g. `DI1.01 | Front door`.

## 1.8.0

### Added
- Digital inputs can be inverted one by one in the options, e.g. for door and window contacts.
- Analog inputs and outputs can use 0-100 % instead of volts or milliamperes, selected one by one in the options. Entity IDs are kept.

## 1.7.1

### Changed
- Dimmable lights turn on at 100 % after they were off, the last brightness is no longer stored. A light that is already on keeps its brightness.

## 1.7.0

### Changed
- The digital outputs used as dimmable lights are selected one by one in the options instead of all together. If all outputs were lights before, they stay lights and are preselected.

## 1.6.0

### Added
- Digital inputs can be used as buttons, selected in the options. They get an event entity instead of the binary sensor and send the event `unipi_evok.keypress` with `init`, `press`, `hold` (repeated) and `hold_released`. A change creates new entities with other entity IDs.
- Options for the hold time and the repeat interval of the buttons.
- Blueprint for Switch Manager.

### Changed
- The **Visit** button of the controller opens the Evok web interface instead of the API.

### Fixed
- A change received by WebSocket during a poll is no longer overwritten by the older poll result.

## 1.5.0

### Added
- Debounce time of the digital inputs in milliseconds, disabled by default.
- Option for the device structure: one device per section (as before) or one device per port with all its entities. Entity IDs and history are kept.
- Option to use digital outputs with PWM as dimmable lights instead of switches with a separate PWM entity. A change creates new entities with other entity IDs.

## 1.4.2

### Changed
- After a longer outage, the WebSocket reconnects within about 30 seconds instead of up to 5 minutes.

### Added
- This changelog.

## 1.4.1

### Changed
- README rewritten in English, with a feature overview and a trademark disclaimer.

## 1.4.0

### Added
- The controller is also found by the DHCP data of Home Assistant after its IP address has changed.
- New controllers are discovered automatically through DHCP.

### Changed
- The unique ID of the controller never contains the IP address anymore.

## 1.3.0

### Breaking changes
- User LEDs are lights (`light.`) instead of switches (`switch.`). Update your automations and dashboards.

### Changed
- The controller is named after its model and serial number. Existing entity IDs do not change.
- Analog inputs and outputs are disabled by default. Existing entities stay enabled.

### Fixed
- Number inputs no longer jump back when the value is changed quickly.

## 1.2.0

### Added
- User LEDs.
- Pulse counters of the digital inputs, with a reset button.
- Mode selection for analog inputs and outputs.
- PWM duty cycle and frequency of the digital outputs.
- The controller is found by mDNS after its IP address has changed.

### Changed
- The controller is identified by its model and serial number.

## 1.1.2

### Fixed
- Icon.

## 1.1.1

### Added
- Icon.

## 1.1.0

### Added
- Model, serial number and Evok version of the controller.
- Detection of extension modules as separate devices.

## 1.0.1

### Changed
- The built-in sections are child devices of the controller.

## 1.0.0

- Initial release.
