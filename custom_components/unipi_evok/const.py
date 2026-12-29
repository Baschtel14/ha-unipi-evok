"""Constants for the Unipi Evok integration."""

from __future__ import annotations

DOMAIN = "unipi_evok"

CONF_TOKEN = "token"
CONF_USE_WEBSOCKET = "use_websocket"
CONF_SCAN_INTERVAL = "scan_interval"
CONF_DEVICE_STRUCTURE = "device_structure"
# Up to version 1.6 for all digital outputs, replaced by CONF_DIMMABLE_OUTPUTS
CONF_OUTPUT_TYPE = "output_type"
CONF_DIMMABLE_OUTPUTS = "dimmable_outputs"
CONF_INVERTED_INPUTS = "inverted_inputs"
CONF_BUTTONS = "buttons"
CONF_HOLD_TIME = "hold_time"
CONF_HOLD_REPEAT = "hold_repeat"
CONF_PERCENT_INPUTS = "percent_inputs"
CONF_PERCENT_OUTPUTS = "percent_outputs"

STRUCTURE_SECTIONS = "sections"
STRUCTURE_PORTS = "ports"
OUTPUT_LIGHT = "light"

DEFAULT_PORT = 8080
DEFAULT_SCAN_INTERVAL = 30
DEFAULT_USE_WEBSOCKET = True
# In milliseconds
DEFAULT_HOLD_TIME = 500
DEFAULT_HOLD_REPEAT = 250

# Event on the bus of Home Assistant for the digital inputs used as buttons
EVENT_KEYPRESS = f"{DOMAIN}.keypress"

# Evok 2.x names -> Evok 3.x names
DEV_ALIASES = {"relay": "ro", "input": "di", "output": "do"}

DEV_RELAY = "ro"
DEV_DIGITAL_OUTPUT = "do"
DEV_DIGITAL_INPUT = "di"
DEV_ANALOG_INPUT = "ai"
DEV_ANALOG_OUTPUT = "ao"
DEV_TEMPERATURE = "temp"
DEV_LED = "led"
DEV_MODBUS_SLAVE = "modbus_slave"
DEV_DEVICE_INFO = "device_info"
