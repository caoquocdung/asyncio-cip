"""Smart Objects support for CIP protocol"""
import asyncio
import logging
from typing import Dict, Any, Optional, Callable, List
from .protocol import CIPProtocol
from .constants import SmartObjectProfile

logger = logging.getLogger(__name__)


class SmartObject:
    """Base Smart Object class"""
    
    def __init__(self, object_id: int, profile: str, config: Dict[str, Any] = None):
        self.object_id = object_id
        self.profile = profile
        self.config = config or {}
        self.state: Dict[str, Any] = {}
        self.events = asyncio.Event()
    
    def get_state(self, key: str, default: Any = None) -> Any:
        """Get state value"""
        return self.state.get(key, default)
    
    def set_state(self, key: str, value: Any) -> None:
        """Set state value"""
        self.state[key] = value
    
    def create_digital_event(self, join: int, value: bool) -> bytes:
        """Create smart object digital event"""
        return CIPProtocol.create_smart_object_digital(self.object_id, join, value)
    
    def create_analog_event(self, join: int, value: int) -> bytes:
        """Create smart object analog event"""
        return CIPProtocol.create_smart_object_analog(self.object_id, join, value)
    
    def create_serial_event(self, join: int, value: str) -> bytes:
        """Create smart object serial event"""
        return CIPProtocol.create_smart_object_serial(self.object_id, join, value)


class DynamicList(SmartObject):
    """Dynamic List Smart Object"""
    
    def __init__(self, object_id: int, config: Dict[str, Any] = None):
        super().__init__(object_id, SmartObjectProfile.DYNAMIC_LIST, config)
        self.items: List[Dict[str, Any]] = []
        self.max_items = self.config.get('max_items', 50)
        self.allow_multiple_selection = self.config.get('allow_multiple_selection', False)
        self.selected_items: set = set()
    
    async def set_item_count(self, count: int) -> bytes:
        """Set the number of items in the list"""
        count = max(1, min(self.max_items, count))
        self.set_state('item_count', count)
        
        # Adjust items list
        while len(self.items) < count:
            self.items.append({'text': '', 'enabled': True})
        while len(self.items) > count:
            self.items.pop()
        
        return self.create_analog_event(1, count)
    
    async def set_item_text(self, item_index: int, text: str) -> bytes:
        """Set text for a specific item"""
        if 0 <= item_index < len(self.items):
            self.items[item_index]['text'] = text
            return self.create_serial_event(item_index, text)
        return b''
    
    async def set_item_enabled(self, item_index: int, enabled: bool) -> bytes:
        """Enable or disable a specific item"""
        if 0 <= item_index < len(self.items):
            self.items[item_index]['enabled'] = enabled
            return self.create_digital_event(item_index, enabled)
        return b''
    
    async def select_item(self, item_index: int) -> None:
        """Select an item"""
        if 0 <= item_index < len(self.items):
            if self.allow_multiple_selection:
                self.selected_items.add(item_index)
            else:
                self.selected_items = {item_index}
            self.set_state('selected_item', item_index)
    
    def get_selected_items(self) -> List[int]:
        """Get list of selected item indices"""
        return sorted(list(self.selected_items))


class PageReference(SmartObject):
    """Page Reference Smart Object"""
    
    def __init__(self, object_id: int, config: Dict[str, Any] = None):
        super().__init__(object_id, SmartObjectProfile.PAGE_REFERENCE, config)
        self.total_pages = self.config.get('total_pages', 1)
        self.current_page = 1
        self.show_nav_buttons = self.config.get('show_nav_buttons', True)
        self.page_buttons: Dict[int, Dict[str, Any]] = {}
    
    async def select_page(self, page_number: int) -> bytes:
        """Select a specific page"""
        if 1 <= page_number <= self.total_pages:
            self.current_page = page_number
            self.set_state('current_page', page_number)
            return self.create_analog_event(1, page_number)
        return b''
    
    async def set_button_enabled(self, page_number: int, button_number: int, enabled: bool) -> bytes:
        """Enable or disable a navigation button"""
        join = 4000 + page_number * 10 + button_number
        return self.create_digital_event(join, enabled)
    
    async def set_button_feedback(self, page_number: int, button_number: int, highlighted: bool) -> bytes:
        """Set button feedback state"""
        join = 4100 + page_number * 10 + button_number
        return self.create_digital_event(join, highlighted)
    
    async def set_button_highlight(self, page_number: int, button_number: int, highlighted: bool) -> bytes:
        """Set button highlight state"""
        join = 4200 + page_number * 10 + button_number
        return self.create_digital_event(join, highlighted)
    
    def next_page(self) -> int:
        """Go to next page"""
        if self.current_page < self.total_pages:
            return self.current_page + 1
        return self.current_page
    
    def previous_page(self) -> int:
        """Go to previous page"""
        if self.current_page > 1:
            return self.current_page - 1
        return self.current_page


class ButtonList(SmartObject):
    """Button List Smart Object"""
    
    def __init__(self, object_id: int, config: Dict[str, Any] = None):
        super().__init__(object_id, SmartObjectProfile.BUTTON_LIST, config)
        self.button_count = self.config.get('button_count', 8)
        self.allow_toggle = self.config.get('allow_toggle', True)
        self.columns = self.config.get('columns', 2)
        self.buttons: List[Dict[str, Any]] = []
        
        # Initialize buttons
        for i in range(self.button_count):
            self.buttons.append({
                'text': f'Button {i+1}',
                'enabled': True,
                'state': False
            })
    
    async def set_button_text(self, button_index: int, text: str) -> bytes:
        """Set text for a button"""
        if 0 <= button_index < len(self.buttons):
            self.buttons[button_index]['text'] = text
            return self.create_serial_event(button_index, text)
        return b''
    
    async def set_button_enabled(self, button_index: int, enabled: bool) -> bytes:
        """Enable or disable a button"""
        if 0 <= button_index < len(self.buttons):
            self.buttons[button_index]['enabled'] = enabled
            return self.create_digital_event(button_index, enabled)
        return b''
    
    async def set_button_state(self, button_index: int, state: bool) -> bytes:
        """Set button state (for toggle buttons)"""
        if 0 <= button_index < len(self.buttons) and self.allow_toggle:
            self.buttons[button_index]['state'] = state
            return self.create_digital_event(button_index, state)
        return b''
    
    def get_button_state(self, button_index: int) -> Optional[bool]:
        """Get button state"""
        if 0 <= button_index < len(self.buttons):
            return self.buttons[button_index]['state']
        return None


class Keypad(SmartObject):
    """Keypad Smart Object"""
    
    def __init__(self, object_id: int, config: Dict[str, Any] = None):
        super().__init__(object_id, SmartObjectProfile.KEYPAD, config)
        self.allow_decimal = self.config.get('allow_decimal', True)
        self.max_value = self.config.get('max_value', 9999)
        self.min_value = self.config.get('min_value', 0)
        self.max_digits = self.config.get('max_digits', 4)
        self.current_value = ''
        self.display_text = ''
    
    async def send_key(self, key_value: str) -> bytes:
        """Send a key press"""
        if len(key_value) == 1 and (key_value.isdigit() or (key_value == '.' and self.allow_decimal)):
            self.current_value += key_value
            # Limit length
            if len(self.current_value) > self.max_digits:
                self.current_value = self.current_value[:self.max_digits]
            return self.create_serial_event(1, key_value)
        return b''
    
    async def set_display_text(self, text: str) -> bytes:
        """Set display text"""
        self.display_text = text
        return self.create_serial_event(2, text)
    
    async def set_enabled(self, enabled: bool) -> bytes:
        """Enable or disable the keypad"""
        return self.create_digital_event(1, enabled)
    
    def clear(self) -> None:
        """Clear current value"""
        self.current_value = ''
    
    def get_numeric_value(self) -> Optional[float]:
        """Get current value as number"""
        try:
            return float(self.current_value)
        except ValueError:
            return None


class SmartObjectManager:
    """Manages multiple smart objects"""
    
    def __init__(self):
        self.smart_objects: Dict[int, SmartObject] = {}
    
    def create_smart_object(self, object_id: int, profile: str, config: Dict[str, Any] = None) -> SmartObject:
        """Create a new smart object"""
        if profile == SmartObjectProfile.DYNAMIC_LIST:
            obj = DynamicList(object_id, config)
        elif profile == SmartObjectProfile.PAGE_REFERENCE:
            obj = PageReference(object_id, config)
        elif profile == SmartObjectProfile.BUTTON_LIST:
            obj = ButtonList(object_id, config)
        elif profile == SmartObjectProfile.KEYPAD:
            obj = Keypad(object_id, config)
        else:
            obj = SmartObject(object_id, profile, config)
        
        self.smart_objects[object_id] = obj
        return obj
    
    def get_smart_object(self, object_id: int) -> Optional[SmartObject]:
        """Get smart object by ID"""
        return self.smart_objects.get(object_id)
    
    def remove_smart_object(self, object_id: int) -> bool:
        """Remove smart object"""
        if object_id in self.smart_objects:
            del self.smart_objects[object_id]
            return True
        return False
    
    def list_smart_objects(self) -> List[int]:
        """Get list of smart object IDs"""
        return list(self.smart_objects.keys())