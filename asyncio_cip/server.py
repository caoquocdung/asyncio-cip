"""CIP Server Implementation"""
import asyncio
import logging
from typing import Dict, Set, Optional, Callable, Any
from .connection import CIPConnection
from .protocol import CIPProtocol
from .events import EventManager
from .constants import DEFAULT_PORT
from .exceptions import CIPConnectionError

logger = logging.getLogger(__name__)


class CIPClientHandler:
    """Handles individual client connections"""
    
    def __init__(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter, server: 'CIPServer'):
        self.reader = reader
        self.writer = writer
        self.server = server
        self.ipid: Optional[int] = None
        self._connected = True
        self._receive_task: Optional[asyncio.Task] = None
    
    @property
    def connected(self) -> bool:
        """Check if client is connected"""
        return self._connected and not self.writer.is_closing()
    
    async def start(self) -> None:
        """Start handling client connection"""
        peername = self.writer.get_extra_info('peername')
        logger.info(f"Client connected from {peername}")
        
        self._receive_task = asyncio.create_task(self._receive_handler())
        
        # Send server signon
        await self._send_server_signon()
    
    async def stop(self) -> None:
        """Stop handling client connection"""
        self._connected = False
        
        if self._receive_task:
            self._receive_task.cancel()
            try:
                await self._receive_task
            except asyncio.CancelledError:
                pass
        
        if not self.writer.is_closing():
            self.writer.close()
            try:
                await self.writer.wait_closed()
            except Exception as e:
                logger.warning(f"Error closing client connection: {e}")
        
        peername = self.writer.get_extra_info('peername')
        logger.info(f"Client disconnected from {peername}")
    
    async def send(self, data: bytes) -> None:
        """Send data to client"""
        if not self.connected:
            raise CIPConnectionError("Client not connected")
        
        try:
            self.writer.write(data)
            await self.writer.drain()
        except Exception as e:
            logger.error(f"Error sending data to client: {e}")
            self._connected = False
            raise CIPConnectionError(f"Failed to send data: {e}")
    
    async def _send_server_signon(self) -> None:
        """Send server signon message"""
        # Server signon message
        signon_data = CIPProtocol.wrap_message(CIPProtocol.constants.CIPMessageType.SERVER_SIGNON, b'')
        await self.send(signon_data)
    
    async def _receive_handler(self) -> None:
        """Handle incoming data from client"""
        buffer = b''
        
        try:
            while self.connected:
                try:
                    data = await asyncio.wait_for(
                        self.reader.read(4096),
                        timeout=30.0
                    )
                    
                    if not data:
                        # Connection closed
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
                        
                        await self._process_message(message)
                        
                except asyncio.TimeoutError:
                    continue
                except Exception as e:
                    logger.error(f"Error receiving client data: {e}")
                    break
                    
        except asyncio.CancelledError:
            logger.debug("Client receive handler cancelled")
        except Exception as e:
            logger.error(f"Unexpected error in client receive handler: {e}")
        finally:
            if self.connected:
                await self.stop()
            self.server._remove_client(self)
    
    async def _process_message(self, data: bytes) -> None:
        """Process incoming CIP message from client"""
        if len(data) < 4:
            return
        
        header = CIPProtocol.parse_message_header(data)
        if not header:
            return
        
        msg_type = header['type']
        payload = data[4:]
        
        # Handle different message types
        if msg_type == CIPProtocol.constants.CIPMessageType.CLIENT_SIGNON:
            # Extract IPID from client signon
            if len(payload) >= 5:
                self.ipid = payload[0]
                logger.info(f"Client signed on with IPID: 0x{self.ipid:02X}")
                # Send connection accepted
                await self._send_connection_accepted()
        
        elif msg_type == CIPProtocol.constants.CIPMessageType.PING:
            # Send pong response
            pong_data = CIPProtocol.create_pong()
            await self.send(pong_data)
        
        elif msg_type == CIPProtocol.constants.CIPMessageType.JOIN_EVENT:
            await self._process_join_event(payload)
        
        # Forward to server event handlers
        await self.server._handle_client_message(self, msg_type, payload)
    
    async def _send_connection_accepted(self) -> None:
        """Send connection accepted message"""
        accepted_data = CIPProtocol.wrap_message(CIPProtocol.constants.CIPMessageType.CONNECTION_ACCEPTED, b'')
        await self.send(accepted_data)
    
    async def _process_join_event(self, payload: bytes) -> None:
        """Process join event from client"""
        if len(payload) < 4:
            return
        
        event_type = payload[3]
        
        # Handle different join types
        if event_type == CIPProtocol.constants.CIPJoinType.DIGITAL:
            try:
                event_data = CIPProtocol.parse_digital_payload(payload[4:])
                await self.server._handle_client_digital_event(self, event_data['join'], event_data['value'])
            except Exception as e:
                logger.error(f"Error parsing client digital event: {e}")
        
        elif event_type == CIPProtocol.constants.CIPJoinType.ANALOG:
            try:
                event_data = CIPProtocol.parse_analog_payload(payload[4:])
                await self.server._handle_client_analog_event(self, event_data['join'], event_data['value'])
            except Exception as e:
                logger.error(f"Error parsing client analog event: {e}")
        
        elif event_type == CIPProtocol.constants.CIPJoinType.SERIAL:
            try:
                event_data = CIPProtocol.parse_serial_payload(payload[4:])
                await self.server._handle_client_serial_event(self, event_data['join'], event_data['value'])
            except Exception as e:
                logger.error(f"Error parsing client serial event: {e}")


class CIPServer:
    """CIP Server for accepting connections from Crestron processors"""
    
    def __init__(self, ipid: int, port: int = DEFAULT_PORT):
        """
        Initialize CIP Server
        
        Args:
            ipid: Server IPID (hexadecimal identifier)
            port: Listening port (default: 41794)
        """
        self.ipid = ipid
        self.port = port
        self._server: Optional[asyncio.Server] = None
        self._clients: Dict[CIPClientHandler, CIPClientHandler] = {}
        self._client_tasks: Set[asyncio.Task] = set()
        self.events = EventManager()
        
        # Event handler shortcuts
        self.on_client_connected: Optional[Callable[['CIPClientHandler'], Any]] = None
        self.on_client_disconnected: Optional[Callable[['CIPClientHandler'], Any]] = None
        self.on_digital_event: Optional[Callable[['CIPClientHandler', int, bool], Any]] = None
        self.on_analog_event: Optional[Callable[['CIPClientHandler', int, int], Any]] = None
        self.on_serial_event: Optional[Callable[['CIPClientHandler', int, str], Any]] = None
    
    @property
    def running(self) -> bool:
        """Check if server is running"""
        return self._server is not None
    
    @property
    def client_count(self) -> int:
        """Get number of connected clients"""
        return len(self._clients)
    
    async def start(self) -> None:
        """Start the CIP server"""
        if self.running:
            logger.warning("Server already running")
            return
        
        logger.info(f"Starting CIP server on port {self.port}")
        
        self._server = await asyncio.start_server(
            self._handle_client,
            host='0.0.0.0',
            port=self.port
        )
        
        logger.info(f"CIP server started on port {self.port}")
    
    async def stop(self) -> None:
        """Stop the CIP server"""
        if not self.running:
            return
        
        logger.info("Stopping CIP server...")
        
        # Close server
        if self._server:
            self._server.close()
            await self._server.wait_closed()
            self._server = None
        
        # Disconnect all clients
        clients = list(self._clients.keys())
        for client in clients:
            await client.stop()
        
        # Wait for client tasks to complete
        if self._client_tasks:
            await asyncio.gather(*self._client_tasks, return_exceptions=True)
            self._client_tasks.clear()
        
        logger.info("CIP server stopped")
    
    async def send_to_all_clients(self, data: bytes) -> None:
        """Send data to all connected clients"""
        for client in list(self._clients.keys()):
            if client.connected:
                try:
                    await client.send(data)
                except Exception as e:
                    logger.error(f"Error sending to client: {e}")
    
    async def send_digital_to_all(self, join: int, value: bool) -> None:
        """Send digital join event to all clients"""
        data = CIPProtocol.create_digital_event(join, value)
        await self.send_to_all_clients(data)
    
    async def send_analog_to_all(self, join: int, value: int) -> None:
        """Send analog join event to all clients"""
        data = CIPProtocol.create_analog_event(join, value)
        await self.send_to_all_clients(data)
    
    async def send_serial_to_all(self, join: int, value: str) -> None:
        """Send serial join event to all clients"""
        data = CIPProtocol.create_serial_event(join, value)
        await self.send_to_all_clients(data)
    
    async def _handle_client(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        """Handle new client connection"""
        client = CIPClientHandler(reader, writer, self)
        
        # Add to clients dict
        self._clients[client] = client
        
        # Start client handler
        task = asyncio.create_task(client.start())
        self._client_tasks.add(task)
        
        # Clean up task when done
        def cleanup_task(t):
            self._client_tasks.discard(t)
        
        task.add_done_callback(cleanup_task)
        
        # Call connection handler
        if self.on_client_connected:
            if asyncio.iscoroutinefunction(self.on_client_connected):
                await self.on_client_connected(client)
            else:
                self.on_client_connected(client)
        
        await self.events.emit('client_connected', client)
    
    def _remove_client(self, client: CIPClientHandler) -> None:
        """Remove a disconnected client"""
        if client in self._clients:
            del self._clients[client]
            
            # Call disconnection handler
            if self.on_client_disconnected:
                asyncio.create_task(self._handle_client_disconnection(client))
    
    async def _handle_client_disconnection(self, client: CIPClientHandler) -> None:
        """Handle client disconnection"""
        if asyncio.iscoroutinefunction(self.on_client_disconnected):
            await self.on_client_disconnected(client)
        else:
            self.on_client_disconnected(client)
        
        await self.events.emit('client_disconnected', client)
    
    async def _handle_client_message(self, client: CIPClientHandler, msg_type: int, payload: bytes) -> None:
        """Handle message from client"""
        await self.events.emit('client_message', client, msg_type, payload)
    
    async def _handle_client_digital_event(self, client: CIPClientHandler, join: int, value: bool) -> None:
        """Handle digital event from client"""
        if self.on_digital_event:
            if asyncio.iscoroutinefunction(self.on_digital_event):
                await self.on_digital_event(client, join, value)
            else:
                self.on_digital_event(client, join, value)
        
        await self.events.emit('digital_event', client, join, value)
    
    async def _handle_client_analog_event(self, client: CIPClientHandler, join: int, value: int) -> None:
        """Handle analog event from client"""
        if self.on_analog_event:
            if asyncio.iscoroutinefunction(self.on_analog_event):
                await self.on_analog_event(client, join, value)
            else:
                self.on_analog_event(client, join, value)
        
        await self.events.emit('analog_event', client, join, value)
    
    async def _handle_client_serial_event(self, client: CIPClientHandler, join: int, value: str) -> None:
        """Handle serial event from client"""
        if self.on_serial_event:
            if asyncio.iscoroutinefunction(self.on_serial_event):
                await self.on_serial_event(client, join, value)
            else:
                self.on_serial_event(client, join, value)
        
        await self.events.emit('serial_event', client, join, value)