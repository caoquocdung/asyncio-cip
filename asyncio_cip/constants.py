"""CIP Protocol Constants"""

# Message Types
class CIPMessageType:
    ACK = 0x00
    SERVER_SIGNON = 0x01
    CONNECTION_ACCEPTED = 0x02
    CONNECTION_REFUSED = 0x04
    JOIN_EVENT = 0x05
    CLIENT_SIGNON = 0x0A
    PING = 0x0D
    PONG = 0x0E
    WHO_IS = 0x0F
    UNICODE = 0x12

# Join Types
class CIPJoinType:
    DIGITAL = 0x27
    DIGITAL_ALT = 0x26
    ANALOG = 0x14
    ANALOG_ALT = 0x13
    SERIAL = 0x15
    SERIAL_ALT = 0x12
    SERIAL_ALT2 = 0x16
    SERIAL_UNICODE = 0x17
    SMART_OBJECT = 0x37
    TIME_SYNC = 0x32
    UPDATE = 0x1C

# Connection Constants
DEFAULT_PORT = 41794
PING_INTERVAL = 5.0  # seconds
PING_LOST_BEFORE_DISCONNECT = 2
CONNECTION_TIMEOUT = 5.0
RECONNECT_DELAY = 5.0
RECONNECT_MAX_DELAY = 60.0
RECONNECT_BACKOFF_FACTOR = 2.0

# Smart Object Constants
class SmartObjectProfile:
    DYNAMIC_LIST = "dynamicList"
    PAGE_REFERENCE = "pageReference"
    BUTTON_LIST = "buttonList"
    KEYPAD = "keypad"

# Buffer Sizes
MAX_BUFFER_SIZE = 65536
DEFAULT_BUFFER_SIZE = 4096