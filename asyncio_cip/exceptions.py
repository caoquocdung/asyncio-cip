"""CIP Protocol Exceptions"""


class CIPException(Exception):
    """Base exception for CIP protocol errors"""
    pass


class CIPConnectionError(CIPException):
    """Connection-related errors"""
    pass


class CIPProtocolError(CIPException):
    """Protocol parsing or formatting errors"""
    pass


class CIPTimeoutError(CIPException):
    """Timeout errors"""
    pass


class CIPAuthenticationError(CIPException):
    """Authentication/IPID errors"""
    pass