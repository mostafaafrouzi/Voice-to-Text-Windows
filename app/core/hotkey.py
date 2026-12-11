import ctypes
from ctypes import wintypes

from PySide6.QtCore import QAbstractNativeEventFilter

from ..config import config

user32 = ctypes.WinDLL("user32", use_last_error=True)
user32.RegisterHotKey.argtypes = (wintypes.HWND, ctypes.c_int, wintypes.UINT, wintypes.UINT)
user32.UnregisterHotKey.argtypes = (wintypes.HWND, ctypes.c_int)

WM_HOTKEY = 0x0312
MOD_NOREPEAT = 0x4000
MODIFIERS = {"alt": 1, "ctrl": 2, "shift": 4, "win": 8}
NAMED_KEYS = {
    "backspace": 0x08, "tab": 0x09, "enter": 0x0D, "capslock": 0x14,
    "esc": 0x1B, "space": 0x20, "pageup": 0x21, "pagedown": 0x22,
    "end": 0x23, "home": 0x24, "left": 0x25, "up": 0x26, "right": 0x27,
    "down": 0x28, "insert": 0x2D, "delete": 0x2E,
}


def parse_hotkey(hotkey):
    *modifiers, key = hotkey.lower().replace(" ", "").split("+")
    if set(modifiers).difference(MODIFIERS) or len(set(modifiers)) != len(modifiers):
        raise ValueError("Invalid modifier")
    function_key = key.startswith("f") and key[1:].isdigit() and 1 <= int(key[1:]) <= 12
    if function_key:
        vk = 0x70 + int(key[1:]) - 1
    elif modifiers and len(key) == 1 and key.isascii() and key.isalnum():
        vk = ord(key.upper())
    elif modifiers and key in NAMED_KEYS:
        vk = NAMED_KEYS[key]
    else:
        raise ValueError("Use modifiers with a letter/number or choose a function key")
    return MOD_NOREPEAT | sum(MODIFIERS[modifier] for modifier in modifiers), vk


class HotkeyManager(QAbstractNativeEventFilter):
    """Register a no-repeat shortcut with Windows on the Qt event thread."""

    def __init__(self, on_triggered_callback):
        super().__init__()
        self._on_triggered = on_triggered_callback
        self._current_hotkey = None
        self._registered = {}
        self._dispatch = {}
        self.on_action = None
        self.error_action = ""

    @property
    def current_hotkey(self):
        return self._current_hotkey

    def start(self):
        shortcuts = {"toggle": config.get("hotkey"), **config.get("shortcuts")}
        if self.configure(shortcuts):
            return True
        # Keep available shortcuts operational when another app owns a saved binding.
        working = {}
        for action, keys in shortcuts.items():
            proposal = {**working, action: keys}
            if self.configure(proposal):
                working = proposal
        return False

    def register(self, hotkey):
        return self.configure({"toggle": hotkey})

    def configure(self, shortcuts):
        desired = {}
        for action, value in shortcuts.items():
            if not value:
                continue
            self.error_action = action
            try:
                binding = parse_hotkey(value)
            except (ValueError, AttributeError):
                return False
            if binding in desired:
                return False
            desired[binding] = action

        added = {}
        for binding, action in desired.items():
            if binding in self._registered:
                continue
            used = set(self._registered.values()) | set(added.values())
            identifier = next(i for i in range(1, 0xBFFF) if i not in used)
            if not user32.RegisterHotKey(None, identifier, *binding):
                for registered in added.values():
                    user32.UnregisterHotKey(None, registered)
                self.error_action = action
                return False
            added[binding] = identifier
        for binding in self._registered.keys() - desired.keys():
            user32.UnregisterHotKey(None, self._registered.pop(binding))
        self._registered.update(added)
        self._dispatch = {self._registered[key]: action for key, action in desired.items()}
        self._current_hotkey = shortcuts.get("toggle", "")
        self.error_action = ""
        return True

    def unregister(self):
        self.configure({})

    def nativeEventFilter(self, event_type, message):
        if event_type in (b"windows_generic_MSG", b"windows_dispatcher_MSG"):
            msg = wintypes.MSG.from_address(int(message))
            if msg.message == WM_HOTKEY and msg.wParam in self._dispatch:
                action = self._dispatch[msg.wParam]
                if action == "toggle":
                    self._on_triggered()
                elif self.on_action:
                    self.on_action(action)
                return True, 0
        return False, 0
