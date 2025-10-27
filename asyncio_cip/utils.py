"""Utility functions for CIP protocol"""
import ipaddress
from typing import Union


def validate_ip_address(address: str) -> bool:
    """Validate IP address format"""
    try:
        ipaddress.ip_address(address)
        return True
    except ValueError:
        return False


def validate_ipid(ipid: Union[int, str]) -> int:
    """Validate and convert IPID to integer"""
    if isinstance(ipid, str):
        if ipid.startswith('0x'):
            return int(ipid, 16)
        else:
            return int(ipid)
    elif isinstance(ipid, int):
        if 0 <= ipid <= 255:
            return ipid
        else:
            raise ValueError("IPID must be between 0 and 255")
    else:
        raise ValueError("IPID must be integer or hex string")


def clamp_analog_value(value: Union[int, float]) -> int:
    """Clamp analog value to valid range (0-65535)"""
    return max(0, min(65535, int(value)))


def format_join_number(join: int) -> str:
    """Format join number for display"""
    return f"{join:04d}"


def parse_crestron_device_string(device_string: str) -> dict:
    """Parse Crestron device string format like '192.168.1.100:41794'"""
    if ':' in device_string:
        host, port = device_string.rsplit(':', 1)
        try:
            port = int(port)
            return {'host': host, 'port': port}
        except ValueError:
            raise ValueError("Invalid port number in device string")
    else:
        return {'host': device_string, 'port': 41794}