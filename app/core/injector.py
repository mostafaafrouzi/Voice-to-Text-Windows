import ctypes
from ctypes import wintypes
import time

import win32clipboard
import win32con
import win32gui

user32 = ctypes.windll.user32
kernel32 = ctypes.windll.kernel32
user32.GetForegroundWindow.restype = wintypes.HWND
user32.IsWindow.argtypes = (wintypes.HWND,)
user32.GetClassNameW.argtypes = (wintypes.HWND, wintypes.LPWSTR, ctypes.c_int)
user32.GetWindowThreadProcessId.argtypes = (wintypes.HWND, ctypes.POINTER(wintypes.DWORD))

KEYEVENTF_KEYUP = 0x0002
KEYEVENTF_UNICODE = 0x0004
MODIFIERS = (0x10, 0x11, 0x12, 0x5B, 0x5C)
PASTE_SHORTCUT = ((0x11, 0), (0x56, 0), (0x56, KEYEVENTF_KEYUP), (0x11, KEYEVENTF_KEYUP))
PLAIN_TEXT_FORMATS = {win32con.CF_UNICODETEXT, win32con.CF_TEXT, win32con.CF_OEMTEXT, win32con.CF_LOCALE}


class GUITHREADINFO(ctypes.Structure):
    _fields_ = [
        ("cbSize", wintypes.DWORD),
        ("flags", wintypes.DWORD),
        ("hwndActive", wintypes.HWND),
        ("hwndFocus", wintypes.HWND),
        ("hwndCapture", wintypes.HWND),
        ("hwndMenuOwner", wintypes.HWND),
        ("hwndMoveSize", wintypes.HWND),
        ("hwndCaret", wintypes.HWND),
        ("rcCaret", wintypes.RECT),
    ]


class MOUSEINPUT(ctypes.Structure):
    _fields_ = [
        ("dx", wintypes.LONG), ("dy", wintypes.LONG), ("mouseData", wintypes.DWORD),
        ("dwFlags", wintypes.DWORD), ("time", wintypes.DWORD), ("dwExtraInfo", ctypes.c_size_t),
    ]


class KEYBDINPUT(ctypes.Structure):
    _fields_ = [
        ("wVk", wintypes.WORD), ("wScan", wintypes.WORD), ("dwFlags", wintypes.DWORD),
        ("time", wintypes.DWORD), ("dwExtraInfo", ctypes.c_size_t),
    ]


class INPUT_UNION(ctypes.Union):
    _fields_ = [("mi", MOUSEINPUT), ("ki", KEYBDINPUT)]


class INPUT(ctypes.Structure):
    _fields_ = [("type", wintypes.DWORD), ("union", INPUT_UNION)]


user32.SendInput.argtypes = (wintypes.UINT, ctypes.POINTER(INPUT), ctypes.c_int)
user32.SendInput.restype = wintypes.UINT


def capture_target():
    """Capture the foreground window and focused Win32 control without moving focus."""
    hwnd = user32.GetForegroundWindow()
    if not hwnd or not user32.IsWindow(hwnd):
        return None
    pid = wintypes.DWORD()
    thread = user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    if not thread or pid.value == kernel32.GetCurrentProcessId():
        return None
    name = ctypes.create_unicode_buffer(256)
    user32.GetClassNameW(hwnd, name, len(name))
    if name.value in {"Progman", "WorkerW", "Shell_TrayWnd", "Shell_SecondaryTrayWnd", "NotifyIconOverflowWindow", "TopLevelWindowForOverflowXamlIsland"}:
        return None
    info = GUITHREADINFO(cbSize=ctypes.sizeof(GUITHREADINFO))
    if not user32.GetGUIThreadInfo(thread, ctypes.byref(info)) or not info.hwndFocus:
        return None
    return hwnd, pid.value, info.hwndFocus


def copy_to_clipboard(text):
    if not text:
        return False
    try:
        owner = win32gui.CreateWindowEx(0, "Static", "", 0, 0, 0, 0, 0, -3, 0, 0, None)
    except win32gui.error:
        return False
    try:
        for _ in range(5):
            try:
                win32clipboard.OpenClipboard(owner)
                try:
                    win32clipboard.EmptyClipboard()
                    win32clipboard.SetClipboardText(text, win32con.CF_UNICODETEXT)
                finally:
                    win32clipboard.CloseClipboard()
                return True
            except win32clipboard.error:
                time.sleep(0.015)
        return False
    finally:
        win32gui.DestroyWindow(owner)


def _wait_for_modifiers():
    deadline = time.monotonic() + 0.25
    while any(user32.GetAsyncKeyState(key) & 0x8000 for key in MODIFIERS):
        if time.monotonic() >= deadline:
            return False
        time.sleep(0.01)
    return True


def _send_unicode(text, target):
    if target is None or not _wait_for_modifiers():
        return False
    units = text.encode("utf-16-le")
    events = (INPUT * len(units))()
    for offset in range(0, len(units), 2):
        code = int.from_bytes(units[offset:offset + 2], "little")
        events[offset] = INPUT(1, INPUT_UNION(ki=KEYBDINPUT(0, code, KEYEVENTF_UNICODE, 0, 0)))
        events[offset + 1] = INPUT(
            1, INPUT_UNION(ki=KEYBDINPUT(0, code, KEYEVENTF_UNICODE | KEYEVENTF_KEYUP, 0, 0))
        )
    if capture_target() != target:
        return False
    return user32.SendInput(len(events), events, ctypes.sizeof(INPUT)) == len(events)


def _restore_text_clipboard(owner, sequence, previous):
    for attempt in range(5):
        try:
            win32clipboard.OpenClipboard(owner)
            try:
                if win32clipboard.GetClipboardSequenceNumber() == sequence:
                    win32clipboard.EmptyClipboard()
                    if previous is not None:
                        win32clipboard.SetClipboardText(previous, win32con.CF_UNICODETEXT)
                return
            finally:
                win32clipboard.CloseClipboard()
        except win32clipboard.error:
            if attempt < 4:
                time.sleep(0.015)


def _paste_phrase(text, target):
    """Return None if the clipboard is unsuitable and Unicode input can be used."""
    if target is None or not _wait_for_modifiers() or capture_target() != target:
        return False
    try:
        owner = win32gui.CreateWindowEx(0, "Static", "", 0, 0, 0, 0, 0, -3, 0, 0, None)
    except win32gui.error:
        return None

    sequence = previous = None
    try:
        try:
            win32clipboard.OpenClipboard(owner)
            try:
                fmt = win32clipboard.EnumClipboardFormats(0)
                while fmt:
                    if fmt not in PLAIN_TEXT_FORMATS:
                        return None
                    fmt = win32clipboard.EnumClipboardFormats(fmt)
                if win32clipboard.IsClipboardFormatAvailable(win32con.CF_UNICODETEXT):
                    previous = win32clipboard.GetClipboardData(win32con.CF_UNICODETEXT)
                win32clipboard.EmptyClipboard()
                try:
                    value = text.replace("\r\n", "\n").replace("\n", "\r\n")
                    win32clipboard.SetClipboardText(value, win32con.CF_UNICODETEXT)
                    for name in ("CanIncludeInClipboardHistory", "CanUploadToCloudClipboard"):
                        win32clipboard.SetClipboardData(win32clipboard.RegisterClipboardFormat(name), bytes(4))
                finally:
                    sequence = win32clipboard.GetClipboardSequenceNumber()
            finally:
                win32clipboard.CloseClipboard()
        except win32clipboard.error:
            return None

        if capture_target() != target or win32clipboard.GetClipboardSequenceNumber() != sequence:
            return False
        keys = (INPUT * len(PASTE_SHORTCUT))(*(
            INPUT(1, INPUT_UNION(ki=KEYBDINPUT(key, 0, flags, 0, 0)))
            for key, flags in PASTE_SHORTCUT
        ))
        sent = user32.SendInput(len(keys), keys, ctypes.sizeof(INPUT))
        if sent:
            time.sleep(0.18)
        return sent == len(keys)
    finally:
        if sequence is not None:
            _restore_text_clipboard(owner, sequence, previous)
        win32gui.DestroyWindow(owner)


def _native_edit(text, target):
    """Replace the selection in a focused standard Windows edit control."""
    if target is None:
        return False
    focus = target[2]
    name = ctypes.create_unicode_buffer(256)
    user32.GetClassNameW(focus, name, len(name))
    if name.value.lower() != "edit" and not name.value.lower().startswith("richedit"):
        return None
    if not user32.IsWindowUnicode(wintypes.HWND(focus)):
        return None
    if capture_target() != target:
        return False
    if user32.GetWindowLongW(wintypes.HWND(focus), -16) & 0x800:  # ES_READONLY
        return False
    value = text.replace("\r\n", "\n").replace("\n", "\r\n")
    result = ctypes.c_size_t()
    return bool(user32.SendMessageTimeoutW(wintypes.HWND(focus), 0x00C2, 1,  # EM_REPLACESEL
                                           ctypes.c_wchar_p(value), 2, 500, ctypes.byref(result)))


def inject_text(text, target, method, session_text):
    if method in ("clipboard", "clipboard_only"):
        return copy_to_clipboard(session_text)
    if method == "live_direct":
        result = _native_edit(text, target)
        if result is not None:
            return result
        return _send_unicode(text, target)
    if method not in ("unicode", "sendinput"):
        pasted = _paste_phrase(text, target)
        if pasted is not None:
            return pasted
    return _send_unicode(text, target)
