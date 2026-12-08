import ctypes
from ctypes import wintypes

from .injector import capture_target, user32


def keyboard_language(target, favorites):
    if not target:
        return None
    thread = user32.GetWindowThreadProcessId(target[2], None)
    if not thread:
        return None
    layout = user32.GetKeyboardLayout(thread) & 0xFFFF
    name = ctypes.create_unicode_buffer(85)
    if not ctypes.windll.kernel32.LCIDToLocaleName(layout, name, len(name), 0):
        return None
    if name.value in favorites:
        return name.value
    base = name.value.split("-")[0]
    return next((code for code in favorites if code.split("-")[0] == base), None)


def restore_from_tray(target):
    if not target or capture_target() == target:
        return
    name = ctypes.create_unicode_buffer(128)
    user32.GetClassNameW(user32.GetForegroundWindow(), name, len(name))
    if name.value not in {"Shell_TrayWnd", "Shell_SecondaryTrayWnd", "NotifyIconOverflowWindow",
                          "TopLevelWindowForOverflowXamlIsland"}:
        return
    pid = wintypes.DWORD()
    if user32.GetWindowThreadProcessId(target[0], ctypes.byref(pid)) and pid.value == target[1]:
        user32.SetForegroundWindow(wintypes.HWND(target[0]))
