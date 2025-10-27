"""CIP Client Implementation"""
import asyncio
import logging
from typing import Optional, Callable, Any, Union
from .connection import CIPConnection
from .protocol import CIPProtocol
from .events import EventManager, DigitalEvent, AnalogEvent, SerialEvent, SmartObjectEvent
from .constants import DEFAULT_PORT
from .exceptions import CIPConnectionError, CIPProtocolError

logger = logging.getLogger(__name__)


class CIPClient:
    """Async CIP Client for communicating with Crestron processors"""
    
    def __init__(self, host: str, ipid: int, port: int = DEFAULT_PORT):
        """
        Initialize CIP Client
        
        Args:
            host: Crestron processor hostname or IP address
            ipid: IPID (hexadecimal identifier) for the client
            port: CIP port number (default: 41794)
        """
        self.host = host
        self.ipid = ipid
        self.port = port
        self._connection = CIPConnection(host, port)
        self._state = {}  # Track join states
        self._smart_objects = {}  # Track smart object states
        self._update_in_progress = False
        self.events = EventManager()
        
        # Set up connection event handlers
        self._connection.on_connect = self._on_connect
        self._connection.on_disconnect = self._on_disconnect
        self._connection.on_data = self._on_data
        
        # Event handler shortcuts
        self.on_digital_change: Optional[Callable[[int, bool], Any]] = None
        self.on_analog_change: Optional[Callable[[int, int], Any]] = None
        self.on_serial_change: Optional[Callable[[int, str], Any]] = None
        self.on_smart_object_change: Optional[Callable[[int, int, Any, str], Any]] = None
        self.on_connect: Optional[Callable] = None
        self.on_disconnect: Optional[Callable] = None
        self.on_error: Optional[Callable[[Exception], Any]] = None
    
    @property
    def connected(self) -> bool:
        """Check if client is connected"""
        return self._connection.connected
    
    async def connect(self) -> None:
        """Connect to Crestron processor"""
        await self._connection.connect()
    
    async def disconnect(self) -> None:
        """Disconnect from Crestron processor"""
        await self._connection.disconnect()
    
    async def set_digital(self, join: int, value: bool) -> None:
        """Set digital join state"""
        if not self.connected:
            raise CIPConnectionError("Not connected")
        
        # Update local state
        self._state[f'd{join}'] = value
        
        # Send to processor
        data = CIPProtocol.create_digital_event(join, value)
        await self._connection.send(data)
        
        logger.debug(f"Set digital join {join} to {value}")
    
    async def set_analog(self, join: int, value: int) -> None:
        """Set analog join state (0-65535)"""
        if not self.connected:
            raise CIPConnectionError("Not connected")
        
        # Clamp value to valid range
        value = max(0, min(65535, value))
        
        # Update local state
        self._state[f'a{join}'] = value
        
        # Send to processor
        data = CIPProtocol.create_analog_event(join, value)
        await self._connection.send(data)
        
        logger.debug(f"Set analog join {join} to {value}")
    
    async def set_serial(self, join: int, value: str) -> None:
        """Set serial join state"""
        if not self.connected:
            raise CIPConnectionError("Not connected")
        
        # Update local state
        self._state[f's{join}'] = value
        
        # Send to processor
        data = CIPProtocol.create_serial_event(join, value)
        await self._connection.send(data)
        
        logger.debug(f"Set serial join {join} to '{value}'")
    
    async def pulse_digital(self, join: int, duration_ms: int = 500) -> None:
        """Pulse a digital join"""
        await self.set_digital(join, True)
        await asyncio.sleep(duration_ms / 1000.0)
        await self.set_digital(join, False)
    
    async def press_digital(self, join: int) -> None:
        """Press a digital join (stays high until released)"""
        await self.set_digital(join, True)
    
    async def release_digital(self, join: int) -> None:
        """Release a digital join"""
        await self.set_digital(join, False)
    
    def get_digital(self, join: int) -> Optional[bool]:
        """Get current digital join state"""
        return self._state.get(f'd{join}')
    
    def get_analog(self, join: int) -> Optional[int]:
        """Get current analog join state"""
        return self._state.get(f'a{join}')
    
    def get_serial(self, join: int) -> Optional[str]:
        """Get current serial join state"""
        return self._state.get(f's{join}')
    
    async def update_request(self) -> None:
        """Request state update from processor"""
        if not self.connected:
            raise CIPConnectionError("Not connected")
        
        self._update_in_progress = True
        data = CIPProtocol.create_update_request()
        await self._connection.send(data)
        logger.debug("Sent update request")
    
    def subscribe_digital(self, join: int, callback: Callable[[bool], Any]) -> None:
        """Subscribe to digital join changes"""
        self.events.on(f'digital_{join}', callback)
    
    def subscribe_analog(self, join: int, callback: Callable[[int], Any]) -> None:
        """Subscribe to analog join changes"""
        self.events.on(f'analog_{join}', callback)
    
    def subscribe_serial(self, join: int, callback: Callable[[str], Any]) -> None:
        """Subscribe to serial join changes"""
        self.events.on(f'serial_{join}', callback)
    
    def unsubscribe(self, event: str, callback: Callable) -> None:
        """Unsubscribe from an event"""
        self.events.off(event, callback)
    
    async def _on_connect(self) -> None:
        """Handle connection established"""
        logger.info("CIP Client connected")
        
        # Send client signon
        signon_data = CIPProtocol.create_client_signon(self.ipid)
        await self._connection.send(signon_data)
        
        if self.on_connect:
            if asyncio.iscoroutinefunction(self.on_connect):
                await self.on_connect()
    
    async def _on_disconnect(self) -> None:
        """Handle connection lost"""
        logger.info("CIP Client disconnected")
        
        if self.on_disconnect:
            if asyncio.iscoroutinefunction(self.on_disconnect):
                await self.on_disconnect()
    
    async def _on_data(self, data: bytes) -> None:
        """Handle incoming data"""
        try:
            await self._process_message(data)
        except Exception as e:
            logger.error(f"Error processing message: {e}")
            if self.on_error:
                if asyncio.iscoroutinefunction(self.on_error):
                    await self.on_error(e)
                else:
                    self.on_error(e)
    
    async def _process_message(self, data: bytes) -> None:
        """Process incoming CIP message"""
        if len(data) < 4:
            return
        
        # Parse message header
        header = CIPProtocol.parse_message_header(data)
        if not header:
            return
        
        msg_type = header['type']
        payload = data[4:]  # Skip header
        
        # Handle different message types
        if msg_type == CIPProtocol.constants.CIPMessageType.PONG:
            # Pong response - connection is alive
            pass
        
        elif msg_type == CIPProtocol.constants.CIPMessageType.CONNECTION_ACCEPTED:
            logger.info("Connection accepted by processor")
            # Request state update
            await self.update_request()
        
        elif msg_type == CIPProtocol.constants.CIPMessageType.JOIN_EVENT:
            await self._process_join_event(payload)
        
        elif msg_type == CIPProtocol.constants.CIPMessageType.UNICODE:
            await self._process_unicode_message(payload)
    
    async def _process_join_event(self, payload: bytes) -> None:
        """Process join event"""
        if len(payload) < 4:
            return
        
        # Parse event type
        event_type = payload[3]
        
        # Handle different join types
        if event_type == CIPProtocol.constants.CIPJoinType.DIGITAL:
            try:
                event_data = CIPProtocol.parse_digital_payload(payload[4:])
                await self._handle_digital_event(event_data['join'], event_data['value'])
            except Exception as e:
                logger.error(f"Error parsing digital event: {e}")
        
        elif event_type == CIPProtocol.constants.CIPJoinType.ANALOG:
            try:
                event_data = CIPProtocol.parse_analog_payload(payload[4:])
                await self._handle_analog_event(event_data['join'], event_data['value'])
            except Exception as e:
                logger.error(f"Error parsing analog event: {e}")
        
        elif event_type == CIPProtocol.constants.CIPJoinType.SERIAL:
            try:
                event_data = CIPProtocol.parse_serial_payload(payload[4:])
                await self._handle_serial_event(event_data['join'], event_data['value'])
            except Exception as e:
                logger.error(f"Error parsing serial event: {e}")
        
        elif event_type == CIPProtocol.constants.CIPJoinType.SMART_OBJECT:
            try:
                event_data = CIPProtocol.parse_smart_object_payload(payload[4:])
                if event_data:
                    await self._handle_smart_object_event(
                        event_data['smart_object_id'],
                        event_data['join'],
                        event_data['value'],
                        event_data['type']
                    )
            except Exception as e:
                logger.error(f"Error parsing smart object event: {e}")
    
    async def _process_unicode_message(self, payload: bytes) -> None:
        """Process unicode message"""
        if len(payload) < 8:
            return
        
        if payload[6] == 0x39:
            # Smart object serial message
            # This would need additional parsing logic
            pass
    
    async def _handle_digital_event(self, join: int, value: bool) -> None:
        """Handle digital join event"""
        # Update state
        self._state[f'd{join}'] = value
        
        # Create event
        event = DigitalEvent(join, value)
        
        # Call handler
        if self.on_digital_change:
            if asyncio.iscoroutinefunction(self.on_digital_change):
                await self.on_digital_change(join, value)
            else:
                self.on_digital_change(join, value)
        
        # Emit to subscribers
        await self.events.emit(f'digital_{join}', value)
        await self.events.emit('digital', event)
    
    async def _handle_analog_event(self, join: int, value: int) -> None:
        """Handle analog join event"""
        # Update state
        self._state[f'a{join}'] = value
        
        # Create event
        event = AnalogEvent(join, value)
        
        # Call handler
        if self.on_analog_change:
            if asyncio.iscoroutinefunction(self.on_analog_change):
                await self.on_analog_change(join, value)
            else:
                self.on_analog_change(join, value)
        
        # Emit to subscribers
        await self.events.emit(f'analog_{join}', value)
        await self.events.emit('analog', event)
    
    async def _handle_serial_event(self, join: int, value: str) -> None:
        """Handle serial join event"""
        # Update state
        self._state[f's{join}'] = value
        
        # Create event
        event = SerialEvent(join, value)
        
        # Call handler
        if self.on_serial_change:
            if asyncio.iscoroutinefunction(self.on_serial_change):
                await self.on_serial_change(join, value)
            else:
                self.on_serial_change(join, value)
        
        # Emit to subscribers
        await self.events.emit(f'serial_{join}', value)
        await self.events.emit('serial', event)
    
    async def _handle_smart_object_event(self, smart_object_id: int, join: int, value: Any, event_type: str) -> None:
        """Handle smart object event"""
        # Update state
        key = f'so_{smart_object_id}_{join}_{event_type}'
        self._smart_objects[key] = value
        
        # Create event
        event = SmartObjectEvent(smart_object_id, join, value, event_type)
        
        # Call handler
        if self.on_smart_object_change:
            if asyncio.iscoroutinefunction(self.on_smart_object_change):
                await self.on_smart_object_change(smart_object_id, join, value, event_type)
            else:
                self.on_smart_object_change(smart_object_id, join, value, event_type)
        
        # Emit to subscribers
        await self.events.emit(f'smart_object_{smart_object_id}', event)
        await self.events.emit('smart_object', event)