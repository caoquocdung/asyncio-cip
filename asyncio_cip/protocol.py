"""CIP Protocol Implementation"""
import struct
from typing import Optional, Dict, Any, Union
from .constants import CIPMessageType, CIPJoinType


class CIPProtocol:
    """Core CIP protocol message formatting and parsing"""
    
    @staticmethod
    def wrap_message(msg_type: int, payload: bytes) -> bytes:
        """Wrap payload with CIP message header"""
        length = len(payload)
        return struct.pack('BBH', msg_type, 0x00, length) + payload
    
    @staticmethod
    def create_join_event(join_type: int, payload: bytes) -> bytes:
        """Create a join event message"""
        event_payload = struct.pack('BB', 0x00, len(payload) + 1) + bytes([join_type]) + payload
        return CIPProtocol.wrap_message(CIPMessageType.JOIN_EVENT, event_payload)
    
    @staticmethod
    def format_join_bytes(join: int) -> bytes:
        """Format join number to bytes"""
        join_value = join - 1
        return struct.pack('BB', join_value >> 8, join_value & 0xFF)
    
    @staticmethod
    def create_digital_event(join: int, value: bool) -> bytes:
        """Create digital join event"""
        join_value = join - 1
        high = join_value & 0xFF
        low = (join_value >> 8) & 0x7F
        if not value:
            low |= 0x80
        
        return CIPProtocol.create_join_event(CIPJoinType.DIGITAL, struct.pack('BB', high, low))
    
    @staticmethod
    def create_analog_event(join: int, value: int) -> bytes:
        """Create analog join event (0-65535)"""
        join_bytes = CIPProtocol.format_join_bytes(join)
        value_bytes = struct.pack('BB', value >> 8, value & 0xFF)
        return CIPProtocol.create_join_event(CIPJoinType.ANALOG, join_bytes + value_bytes)
    
    @staticmethod
    def create_serial_event(join: int, value: str) -> bytes:
        """Create serial join event"""
        join_bytes = CIPProtocol.format_join_bytes(join)
        text_bytes = value.encode('utf-8')
        return CIPProtocol.create_join_event(CIPJoinType.SERIAL, join_bytes + b'\x03' + text_bytes)
    
    @staticmethod
    def create_smart_object_digital(smart_object_id: int, join: int, value: bool) -> bytes:
        """Create smart object digital event"""
        base_join = join - 1
        join_low = base_join & 0xFF
        join_high = (base_join >> 8) & 0x7F
        state_bit = 0x00 if value else 0x80
        join_high_with_state = join_high | state_bit
        
        payload = struct.pack('BBBBBB', 0x00, 0x00, 0x00, smart_object_id, 0x03, 0x00)
        payload += struct.pack('BB', join_low, join_high_with_state)
        
        return CIPProtocol.create_join_event(CIPJoinType.SMART_OBJECT, payload)
    
    @staticmethod
    def create_smart_object_analog(smart_object_id: int, join: int, value: int) -> bytes:
        """Create smart object analog event"""
        payload = struct.pack('BBBBBB', 0x00, 0x00, 0x00, smart_object_id, 0x05, 0x14)
        payload += struct.pack('BB', 0x00, join - 1)
        payload += struct.pack('BB', value >> 8, value & 0xFF)
        
        return CIPProtocol.create_join_event(CIPJoinType.SMART_OBJECT, payload)
    
    @staticmethod
    def create_smart_object_serial(smart_object_id: int, join: int, value: str) -> bytes:
        """Create smart object serial event"""
        text_data = value.encode('utf-8')
        subtype = min(len(text_data) + 4, 255)
        
        payload = struct.pack('BBBBBB', 0x00, 0x00, 0x00, smart_object_id, subtype, 0x15)
        payload += struct.pack('BB', 0x00, join - 1)
        payload += b'\x03' + text_data
        
        return CIPProtocol.create_join_event(CIPJoinType.SMART_OBJECT, payload)
    
    @staticmethod
    def create_ping() -> bytes:
        """Create ping message"""
        return CIPProtocol.wrap_message(CIPMessageType.PING, b'\x00\x02\x00\x00')
    
    @staticmethod
    def create_pong() -> bytes:
        """Create pong message"""
        return CIPProtocol.wrap_message(CIPMessageType.PONG, b'\x00\x02\x00\x00')
    
    @staticmethod
    def create_client_signon(ipid: int) -> bytes:
        """Create client signon message"""
        payload = struct.pack('BBBBBBBBB', ipid, 0xA3, 0x42, 0x40, 0x02, 0x00, 0x00, 0xD1, 0x01)
        return CIPProtocol.wrap_message(CIPMessageType.CLIENT_SIGNON, payload)
    
    @staticmethod
    def create_update_request() -> bytes:
        """Create update request message"""
        return CIPProtocol.wrap_message(CIPMessageType.JOIN_EVENT, b'\x00\x00\x05\x00\x00\x02\x03\x00')
    
    @staticmethod
    def parse_message_header(data: bytes) -> Optional[Dict[str, int]]:
        """Parse CIP message header"""
        if len(data) < 4:
            return None
        
        msg_type, _, length = struct.unpack('BBH', data[:4])
        return {
            'type': msg_type,
            'length': length
        }
    
    @staticmethod
    def parse_digital_payload(payload: bytes) -> Dict[str, Any]:
        """Parse digital join payload"""
        if len(payload) < 2:
            raise ValueError("Digital payload too short")
        
        tmp = (payload[0] << 8) + payload[1]
        join = ((tmp >> 8) | ((tmp & 0x7F) << 8)) + 1
        value = (payload[1] & 0x80) == 0
        
        return {'join': join, 'value': value, 'type': 'digital'}
    
    @staticmethod
    def parse_analog_payload(payload: bytes) -> Dict[str, Any]:
        """Parse analog join payload"""
        if len(payload) < 4:
            raise ValueError("Analog payload too short")
        
        join = (payload[0] << 8) + payload[1] + 1
        value = (payload[2] << 8) + payload[3]
        
        return {'join': join, 'value': value, 'type': 'analog'}
    
    @staticmethod
    def parse_serial_payload(payload: bytes) -> Dict[str, Any]:
        """Parse serial join payload"""
        if len(payload) < 3:
            raise ValueError("Serial payload too short")
        
        join = (payload[0] << 8) + payload[1] + 1
        data = payload[3:].decode('utf-8', errors='ignore')
        
        return {'join': join, 'value': data, 'type': 'serial'}
    
    @staticmethod
    def parse_smart_object_payload(payload: bytes) -> Optional[Dict[str, Any]]:
        """Parse smart object payload"""
        if len(payload) < 6:
            return None
        
        smart_object_id = payload[3]
        subtype = payload[4]
        join_type = payload[5]
        
        if subtype == 0x03 and join_type == 0x27 and len(payload) >= 8:
            join = ((payload[7] & 0x7F) << 8) + payload[6] + 1
            value = (payload[7] & 0x80) == 0
            return {
                'smart_object_id': smart_object_id,
                'join': join,
                'value': value,
                'type': 'digital'
            }
        
        elif subtype == 0x05 and join_type == 0x14 and len(payload) >= 10:
            join = payload[7] + 1
            value = (payload[8] << 8) + payload[9]
            return {
                'smart_object_id': smart_object_id,
                'join': join,
                'value': value,
                'type': 'analog'
            }
        
        elif join_type == 0x15 and len(payload) >= 9:
            join = payload[7] + 1
            value = payload[9:].decode('utf-8', errors='ignore')
            return {
                'smart_object_id': smart_object_id,
                'join': join,
                'value': value,
                'type': 'serial'
            }
        
        return None