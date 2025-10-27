# AsyncIO CIP

A modern, async Python library for communicating with Crestron control processors via the Crestron Internet Protocol (CIP).

## Features

- ✅ **Full Async Support** - Built on `asyncio` for high-performance concurrent operations
- ✅ **Client & Server** - Both client and server implementations
- ✅ **Complete Protocol** - Supports digital, analog, serial, and unicode joins
- ✅ **Smart Objects** - Advanced UI controls (Dynamic Lists, Page References, Button Lists, Keypads)
- ✅ **Auto-reconnection** - Robust connection management with exponential backoff
- ✅ **Event-driven** - Comprehensive event system for real-time updates
- ✅ **Type Safety** - Full type hints and modern Python practices
- ✅ **Well-tested** - Comprehensive test suite included

## Installation

```bash
pip install asyncio-cip
```

## Quick start
### Client Example

```Python
import asyncio
from asyncio_cip import CIPClient

async def main():
    # Create client
    client = CIPClient("192.168.1.50", ipid=0x04)
    
    # Set up event handlers
    async def on_digital_change(join: int, value: bool):
        print(f"Digital join {join} changed to {value}")
    
    client.on_digital_change = on_digital_change
    
    # Connect and interact
    await client.connect()
    await client.set_digital(1, True)  # Turn on digital join 1
    await client.set_analog(5, 32768)  # Set analog join 5 to 50%
    await client.set_serial(10, "Hello Crestron!")

asyncio.run(main())
```

### Server Example

```Python
import asyncio
from asyncio_cip import CIPServer

async def main():
    # Create server
    server = CIPServer(ipid=0x04, port=41794)
    
    # Handle client events
    async def on_digital_event(client, join: int, value: bool):
        print(f"Client sent digital join {join} = {value}")
        # Broadcast to all clients
        await server.send_digital_to_all(2, value)
    
    server.on_digital_event = on_digital_event
    
    # Start server
    await server.start()
    
    # Keep running
    await asyncio.Event().wait()

asyncio.run(main())
```

## API Reference
### CIPClient
```Python
client = CIPClient(host: str, ipid: int, port: int = 41794)

# Connection
await client.connect()
await client.disconnect()

# Digital joins
await client.set_digital(join: int, value: bool)
value = client.get_digital(join: int)

# Analog joins (0-65535)
await client.set_analog(join: int, value: int)
value = client.get_analog(join: int)

# Serial joins
await client.set_serial(join: int, value: str)
value = client.get_serial(join: int)

# Special operations
await client.pulse_digital(join: int, duration_ms: int = 500)
await client.press_digital(join: int)
await client.release_digital(join: int)
await client.update_request()

# Event handling
client.on_digital_change = handler
client.on_analog_change = handler
client.on_serial_change = handler
client.on_smart_object_change = handler
client.on_connect = handler
client.on_disconnect = handler
client.on_error = handler

# Event subscriptions
client.subscribe_digital(join: int, callback: Callable)
client.subscribe_analog(join: int, callback: Callable)
client.subscribe_serial(join: int, callback: Callable)
```

### CIPServer
```Python
server = CIPServer(ipid: int, port: int = 41794)

# Server management
await server.start()
await server.stop()

# Broadcasting
await server.send_digital_to_all(join: int, value: bool)
await server.send_analog_to_all(join: int, value: int)
await server.send_serial_to_all(join: int, value: str)

# Event handling
server.on_client_connected = handler
server.on_client_disconnected = handler
server.on_digital_event = handler
server.on_analog_event = handler
server.on_serial_event = handler
```

