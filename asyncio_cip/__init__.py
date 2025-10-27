"""
AsyncIO CIP - Async Python library for Crestron CIP protocol

This library provides async implementations for both CIP client and server,
supporting digital, analog, serial joins, and Smart Objects.
"""

from .client import CIPClient
from .server import CIPServer
from .smart_objects import (
    SmartObject, DynamicList, PageReference, ButtonList, Keypad, SmartObjectManager
)
from .events import (
    CIPEvent, DigitalEvent, AnalogEvent, SerialEvent, SmartObjectEvent, EventManager
)
from .constants import (
    CIPMessageType, CIPJoinType, SmartObjectProfile,
    DEFAULT_PORT, PING_INTERVAL
)
from .exceptions import (
    CIPException, CIPConnectionError, CIPProtocolError,
    CIPTimeoutError, CIPAuthenticationError
)

__version__ = "1.0.0"
__author__ = "AsyncIO CIP Team"
__email__ = "info@asyncio-cip.com"

__all__ = [
    # Main classes
    'CIPClient',
    'CIPServer',
    
    # Smart Objects
    'SmartObject',
    'DynamicList',
    'PageReference',
    'ButtonList',
    'Keypad',
    'SmartObjectManager',
    
    # Events
    'CIPEvent',
    'DigitalEvent',
    'AnalogEvent',
    'SerialEvent',
    'SmartObjectEvent',
    'EventManager',
    
    # Constants
    'CIPMessageType',
    'CIPJoinType',
    'SmartObjectProfile',
    'DEFAULT_PORT',
    'PING_INTERVAL',
    
    # Exceptions
    'CIPException',
    'CIPConnectionError',
    'CIPProtocolError',
    'CIPTimeoutError',
    'CIPAuthenticationError',
]