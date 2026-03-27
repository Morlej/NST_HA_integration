"""Constants for the NST integration."""

from __future__ import annotations

DOMAIN = "nst"
PLATFORMS = ["sensor", "binary_sensor", "select", "switch", "number"]

DEFAULT_PORT = 7090
DEFAULT_POLL_INTERVAL = 3
DEFAULT_PRESET_REFRESH_INTERVAL = 60

CONF_FRIENDLY_NAME = "friendly_name"
CONF_POLL_INTERVAL = "poll_interval"
CONF_PRESET_REFRESH_INTERVAL = "preset_refresh_interval"
CONF_OUTPUT_GROUPS = "output_groups"
CONF_OUTPUT_GROUPS_JSON = "output_groups_json"

ATTR_USED_PRESETS = "used_presets"

MSG_DIRECTION_REQUEST = 1
MSG_DIRECTION_ACK_SUCCESS = 2
MSG_DIRECTION_ACK_FAILURE = 3

HEADER_FORMAT = "<IIIII"
HEADER_SIZE = 20

CMD_GET_DEVICE_INFO = 1
CMD_GET_CHANNEL_NAMES = 2
CMD_GET_CHANNEL_GAINS = 3
CMD_GET_CHANNEL_MUTES = 4
CMD_GET_PRESET_STATUS = 7
CMD_GET_PRESET_NAME = 8

CMD_RECALL_PRESET = 1001
CMD_SET_GAIN = 1002
CMD_SET_MUTE = 1003
CMD_SET_MATRIX_GAIN = 1004
CMD_SET_MATRIX_MUTE = 1005
CMD_GLOBAL_MUTE = 1006

GAIN_MIN_HUNDREDTH_DB = -3000
GAIN_MAX_HUNDREDTH_DB = 1500

UDP_TIMEOUT_SECONDS = 0.5
UDP_TIMEOUT_PRESET_RECALL = 5.0
UDP_MAX_RETRIES = 1
UDP_BUFFER_SIZE = 65535

GROUP_STATE_UNKNOWN = "unknown"

DIAGNOSTICS_REDACT = {"host"}

# Device type IDs from the protocol spec appendix.
DEVICE_TYPE_NAMES: dict[int, str] = {
    201: "NST D48",
    202: "FFA Matrix DSP",
    204: "Funktion One F1-ID48",
    206: "FFA 4004DSP",
    207: "FFA 6004DSP",
    209: "NST ID48",
    210: "Funktion One F40QD",
    211: "Funktion One F60QD",
    225: "FFA 2004DSP",
    228: "FFA 8004DSP",
    230: "Funktion One F20QD",
    231: "Funktion One F80QD",
    240: "DAS ID48S",
    301: "NST D48S",
    302: "NST ID48S",
    311: "NST D48X",
    312: "NST ID48X",
    313: "FFA F48X",
    314: "FFA IF48X",
    501: "NST VMX88",
    502: "NST VMO16",
    505: "TPI Director",
    506: "TPI Producer",
    507: "TPI Director S",
    508: "NST VMX88L",
    521: "FFA 2004DSP G3D",
    524: "FFA 8004DSP G3D",
    525: "TPI PMX",
}

# Device types supported by this integration (VMX and VMO families).
SUPPORTED_DEVICE_TYPES: set[int] = {501, 502, 505, 506, 507, 508, 525}
