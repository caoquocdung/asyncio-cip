"""Connection management for CIP protocol"""
import asyncio
import logging
from typing import Optional, Callable, Any
from .constants import (
    DEFAULT_BUFFER_SIZE, DEFAULT_PORT, PING_INTERVAL, PING_LOST_BEFORE_DISCONNECT,
    CONNECTION_TIMEOUT, RECONNECT_DELAY, RECONNECT_MAX_DELAY,
    RECONNECT_BACKOFF_FACTOR
)
from .protocol import CIPProtocol
from .events import EventManager
from .exceptions import CIPConnectionError, CIPTimeoutError

logger = logging.getLogger(__name__)


class CIPConnection:
    """Manages TCP connection for CIP protocol"""
    
    def __init__(self, host: str, port: int = DEFAULT_PORT):
        self.host = host
        self.port = port
        self._reader: Optional[asyncio.StreamReader] = None
        self._writer: Optional[asyncio.StreamWriter] = None
        self._connected = False
        self._connecting = False
        self._shutdown = False
        self._ping_task: Optional[asyncio.Task] = None
        self._receive_task: Optional[asyncio.Task] = None
        self._reconnect_delay = RECONNECT_DELAY
        self._pings_sent = 0
        self._pongs_received = 0
        self.events = EventManager()
        
        # Event handlers
        self.on_connect: Optional[Callable] = None
        self.on_disconnect: Optional[Callable] = None
        self.on_error: Optional[Callable] = None
        self.on_data: Optional[Callable] = None
    
    @property
    def connected(self) -> bool:
        """Check if connection is established"""
        return self._connected and self._writer is not None and not self._writer.is_closing()
    
    @property
    def connecting(self) -> bool:
        """Check if currently connecting"""
        return self._connecting
    
    async def connect(self, timeout: float = CONNECTION_TIMEOUT) -> None:
        """Establish connection to CIP server"""
        if self._connected or self._connecting:
            logger.warning("Already connected or connecting")
            return
        
        self._connecting = True
        self._shutdown = False
        
        try:
            logger.info(f"Connecting to {self.host}:{self.port}")
            self._reader, self._writer = await asyncio.wait_for(
                asyncio.open_connection(self.host, self.port),
                timeout=timeout
            )
            
            self._connected = True
            self._connecting = False
            self._reconnect_delay = RECONNECT_DELAY  # Reset reconnect delay
            
            logger.info(f"Connected to {self.host}:{self.port}")
            
            # Start background tasks
            self._ping_task = asyncio.create_task(self._ping_handler())
            self._receive_task = asyncio.create_task(self._receive_handler())
            
            if self.on_connect:
                if asyncio.iscoroutinefunction(self.on_connect):
                    await self.on_connect()
                else:
                    self.on_connect()
                    
            await self.events.emit('connect')
            
        except asyncio.TimeoutError:
            self._connecting = False
            raise CIPTimeoutError(f"Connection timeout to {self.host}:{self.port}")
        except Exception as e:
            self._connecting = False
            raise CIPConnectionError(f"Failed to connect to {self.host}:{self.port}: {e}")
    
    async def disconnect(self) -> None:
        """Disconnect from CIP server"""
        if self._shutdown:
            return
        
        self._shutdown = True
        self._connected = False
        
        logger.info("Disconnecting...")
        
        # Cancel background tasks
        if self._ping_task:
            self._ping_task.cancel()
            try:
                await self._ping_task
            except asyncio.CancelledError:
                pass
        
        if self._receive_task:
            self._receive_task.cancel()
            try:
                await self._receive_task
            except asyncio.CancelledError:
                pass
        
        # Close writer
        if self._writer:
            self._writer.close()
            try:
                await self._writer.wait_closed()
            except Exception as e:
                logger.warning(f"Error closing writer: {e}")
        
        self._reader = None
        self._writer = None
        
        logger.info("Disconnected")
        
        if self.on_disconnect:
            if asyncio.iscoroutinefunction(self.on_disconnect):
                await self.on_disconnect()
            else:
                self.on_disconnect()
                
        await self.events.emit('disconnect')
    
    async def send(self, data: bytes) -> None:
        """Send data to the connection"""
        if not self.connected:
            raise CIPConnectionError("Not connected")
        
        if not self._writer:
            raise CIPConnectionError("Writer not available")
        
        try:
            self._writer.write(data)
            await self._writer.drain()
        except Exception as e:
            logger.error(f"Error sending data: {e}")
            self._connected = False
            raise CIPConnectionError(f"Failed to send data: {e}")
    
    async def _ping_handler(self) -> None:
        """Handle periodic ping messages"""
        try:
            while self.connected and not self._shutdown:
                await asyncio.sleep(PING_INTERVAL)
                
                if self.connected:
                    try:
                        ping_data = CIPProtocol.create_ping()
                        await self.send(ping_data)
                        self._pings_sent += 1
                        logger.debug(f"Ping sent ({self._pings_sent} total)")
                        
                        # Check for ping timeout
                        if self._pings_sent - self._pongs_received >= PING_LOST_BEFORE_DISCONNECT:
                            logger.warning("Ping timeout detected")
                            await self.disconnect()
                            break
                            
                    except Exception as e:
                        logger.error(f"Error sending ping: {e}")
                        break
                        
        except asyncio.CancelledError:
            logger.debug("Ping handler cancelled")
        except Exception as e:
            logger.error(f"Unexpected error in ping handler: {e}")
    
    async def _receive_handler(self) -> None:
        """Handle incoming data"""
        buffer = b''
        
        try:
            while self.connected and not self._shutdown:
                try:
                    # Read data with timeout
                    data = await asyncio.wait_for(
                        self._reader.read(DEFAULT_BUFFER_SIZE),
                        timeout=PING_INTERVAL * 2
                    )
                    
                    if not data:
                        # Connection closed
                        logger.info("Connection closed by remote host")
                        break
                    
                    buffer += data
                    
                    # Process complete messages
                    while len(buffer) >= 4:
                        header = CIPProtocol.parse_message_header(buffer)
                        if not header:
                            break
                        
                        total_length = 4 + header['length']
                        if len(buffer) < total_length:
                            break
                        
                        # Extract complete message
                        message = buffer[:total_length]
                        buffer = buffer[total_length:]
                        
                        # Handle pong messages
                        if header['type'] == CIPProtocol.constants.CIPMessageType.PONG:
                            self._pongs_received += 1
                            logger.debug(f"Pong received ({self._pongs_received} total)")
                        
                        # Emit data event
                        if self.on_data:
                            if asyncio.iscoroutinefunction(self.on_data):
                                await self.on_data(message)
                            else:
                                self.on_data(message)
                        
                        await self.events.emit('data', message)
                        
                except asyncio.TimeoutError:
                    logger.debug("Receive timeout")
                    continue
                except Exception as e:
                    logger.error(f"Error receiving data: {e}")
                    break
                    
        except asyncio.CancelledError:
            logger.debug("Receive handler cancelled")
        except Exception as e:
            logger.error(f"Unexpected error in receive handler: {e}")
        finally:
            if self.connected:
                await self.disconnect()
    
    async def reconnect(self) -> None:
        """Attempt to reconnect with exponential backoff"""
        if self._shutdown:
            return
        
        logger.info("Attempting reconnection...")
        
        while not self.connected and not self._shutdown:
            try:
                await self.connect()
                logger.info("Reconnection successful")
                break
            except Exception as e:
                logger.warning(f"Reconnection failed: {e}")
                
                # Exponential backoff
                await asyncio.sleep(self._reconnect_delay)
                self._reconnect_delay = min(
                    self._reconnect_delay * RECONNECT_BACKOFF_FACTOR,
                    RECONNECT_MAX_DELAY
                )