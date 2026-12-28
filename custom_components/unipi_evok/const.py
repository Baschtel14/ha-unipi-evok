"""Constants for the Unipi Evok integration."""

from __future__ import annotations

DOMAIN = "unipi_evok"

CONF_TOKEN = "token"
CONF_USE_WEBSOCKET = "use_websocket"
CONF_SCAN_INTERVAL = "scan_interval"
CONF_DEVICE_STRUCTURE = "device_structure"
CONF_OUTPUT_TYPE = "output_type"

STRUCTURE_SECTIONS = "sections"
STRUCTURE_PORTS = "ports"
OUTPUT_SWITCH = "switch"
OUTPUT_LIGHT = "light"

DEFAULT_PORT = 8080
DEFAULT_SCAN_INTERVAL = 30
DEFAULT_USE_WEBSOCKET = True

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
