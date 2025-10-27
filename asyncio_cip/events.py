"""Event management system"""
import asyncio
from typing import Callable, Any, Dict, List, Optional
from collections import defaultdict


class EventManager:
    """Manages event handlers and event emission"""
    
    def __init__(self):
        self._handlers: Dict[str, List[Callable]] = defaultdict(list)
        self._once_handlers: Dict[str, List[Callable]] = defaultdict(list)
    
    def on(self, event: str, handler: Callable) -> None:
        """Register an event handler"""
        self._handlers[event].append(handler)
    
    def once(self, event: str, handler: Callable) -> None:
        """Register a one-time event handler"""
        self._once_handlers[event].append(handler)
    
    def off(self, event: str, handler: Callable) -> None:
        """Remove an event handler"""
        if event in self._handlers:
            try:
                self._handlers[event].remove(handler)
            except ValueError:
                pass
        
        if event in self._once_handlers:
            try:
                self._once_handlers[event].remove(handler)
            except ValueError:
                pass
    
    def remove_all_listeners(self, event: Optional[str] = None) -> None:
        """Remove all event handlers"""
        if event is None:
            self._handlers.clear()
            self._once_handlers.clear()
        else:
            self._handlers.pop(event, None)
            self._once_handlers.pop(event, None)
    
    async def emit(self, event: str, *args, **kwargs) -> None:
        """Emit an event to all registered handlers"""
        # Call regular handlers
        handlers = self._handlers.get(event, []).copy()
        for handler in handlers:
            try:
                if asyncio.iscoroutinefunction(handler):
                    await handler(*args, **kwargs)
                else:
                    handler(*args, **kwargs)
            except Exception as e:
                # Log error but continue with other handlers
                print(f"Error in event handler for {event}: {e}")
        
        # Call once handlers and remove them
        once_handlers = self._once_handlers.get(event, []).copy()
        self._once_handlers[event].clear()
        
        for handler in once_handlers:
            try:
                if asyncio.iscoroutinefunction(handler):
                    await handler(*args, **kwargs)
                else:
                    handler(*args, **kwargs)
            except Exception as e:
                print(f"Error in once handler for {event}: {e}")
    
    def listener_count(self, event: str) -> int:
        """Get the number of listeners for an event"""
        return len(self._handlers.get(event, [])) + len(self._once_handlers.get(event, []))


class CIPEvent:
    """Base CIP event"""
    
    def __init__(self, join: int, value: Any, event_type: str):
        self.join = join
        self.value = value
        self.type = event_type
    
    def __repr__(self):
        return f"CIPEvent(join={self.join}, value={self.value}, type={self.type})"


class DigitalEvent(CIPEvent):
    """Digital join event"""
    
    def __init__(self, join: int, value: bool):
        super().__init__(join, value, "digital")


class AnalogEvent(CIPEvent):
    """Analog join event"""
    
    def __init__(self, join: int, value: int):
        super().__init__(join, value, "analog")


class SerialEvent(CIPEvent):
    """Serial join event"""
    
    def __init__(self, join: int, value: str):
        super().__init__(join, value, "serial")


class SmartObjectEvent(CIPEvent):
    """Smart object event"""
    
    def __init__(self, smart_object_id: int, join: int, value: Any, event_type: str):
        super().__init__(join, value, event_type)
        self.smart_object_id = smart_object_id
    
    def __repr__(self):
        return f"SmartObjectEvent(smart_object_id={self.smart_object_id}, join={self.join}, value={self.value}, type={self.type})"


class ConnectionEvent:
    """Connection-related events"""
    
    def __init__(self, event_type: str, **kwargs):
        self.type = event_type
        self.data = kwargs
    
    def __repr__(self):
        return f"ConnectionEvent(type={self.type}, data={self.data})"