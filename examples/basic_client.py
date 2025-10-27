#!/usr/bin/env python3
"""
Basic CIP Client Example

This example demonstrates basic client functionality including:
- Connecting to a Crestron processor
- Setting digital, analog, and serial joins
- Handling incoming events
- State management
"""

import asyncio
import logging
from asyncio_cip import CIPClient

# Set up logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)


async def main():
    # Configuration
    CRESTRON_HOST = "192.168.1.201"  # Replace with your Crestron IP
    CLIENT_IPID = 0x03 # Must match your Crestron program
    
    # Create client
    client = CIPClient(CRESTRON_HOST, CLIENT_IPID)
    
    # Set up event handlers
    async def on_connect():
        print("✅ Connected to Crestron processor!")
        
        # Request state update after connection
        await client.update_request()
        
        # Set some initial values
        await client.set_digital(1, True)  # Turn on digital join 1
        await client.set_analog(5, 32768)  # Set analog join 5 to 50%
        await client.set_serial(10, "Hello from Python!")  # Set serial join 10
    
    def on_disconnect():
        print("❌ Disconnected from Crestron processor")
    
    async def on_digital_change(join: int, value: bool):
        print(f"🔘 Digital join {join} changed to {value}")
        
        # Example: Mirror digital join 1 to join 2
        if join == 1:
            await client.set_digital(2, value)
    
    async def on_analog_change(join: int, value: int):
        print(f"📊 Analog join {join} changed to {value}")
        
        # Example: Scale analog value
        if join == 5:
            scaled = int(value * 1.5)  # Scale by 1.5x
            await client.set_analog(6, min(65535, scaled))
    
    async def on_serial_change(join: int, value: str):
        print(f"📝 Serial join {join} changed to '{value}'")
        
        # Example: Echo serial text back
        if join == 10:
            await client.set_serial(11, f"Echo: {value}")
    
    def on_error(error: Exception):
        print(f"❌ Error: {error}")
    
    # Assign event handlers
    client.on_connect = on_connect
    client.on_disconnect = on_disconnect
    client.on_digital_change = on_digital_change
    client.on_analog_change = on_analog_change
    client.on_serial_change = on_serial_change
    client.on_error = on_error
    
    # Subscribe to specific joins using event system
    def digital_100_handler(value: bool):
        print(f"📡 Digital join 100 subscription: {value}")
    
    client.subscribe_digital(100, digital_100_handler)
    
    try:
        # Connect to Crestron processor
        print(f"Connecting to {CRESTRON_HOST}...")
        await client.connect()
        
        # Keep the client running
        print("Client running. Press Ctrl+C to exit.")
        
        # Simulate some activity
        await asyncio.sleep(2)
        
        # Pulse digital join 3
        print("Pulsing digital join 3...")
        await client.pulse_digital(3, 1000)  # 1 second pulse
        
        # Keep running until interrupted
        while True:
            await asyncio.sleep(1)
            
            # Example: Toggle digital join 4 every 5 seconds
            current_state = client.get_digital(4)
            if current_state is not None:
                await client.set_digital(4, not current_state)
            
    except KeyboardInterrupt:
        print("\n⏹️  Shutting down...")
    except Exception as e:
        print(f"❌ Fatal error: {e}")
    finally:
        # Clean shutdown
        await client.disconnect()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("\n👋 Goodbye!")