from unittest.mock import MagicMock, patch

import app.core.injector as injector

TARGET = (101, 12, 104)


def test_focus_change_does_not_send_any_keys():
    with patch.object(injector, "capture_target", return_value=(101, 12, 200)), \
         patch.object(injector.user32, "GetAsyncKeyState", return_value=0), \
         patch.object(injector.user32, "SendInput") as send:
        assert not injector.inject_text("خصوصی", TARGET, "direct", "خصوصی")
        send.assert_not_called()


def test_batched_unicode_injection_preserves_non_bmp_and_half_space():
    text = "می‌رود 🙂"
    with patch.object(injector, "capture_target", return_value=TARGET), \
         patch.object(injector.user32, "GetAsyncKeyState", return_value=0), \
         patch.object(injector.user32, "SendInput", side_effect=lambda count, *_: count) as send:
        assert injector.inject_text(text, TARGET, "unicode", text)
        send.assert_called_once()
        count, events, _ = send.call_args.args
        assert count == len(text.encode("utf-16-le"))
        actual = b"".join(events[i].union.ki.wScan.to_bytes(2, "little") for i in range(0, count, 2))
        assert actual.decode("utf-16-le") == text


def test_clipboard_only_copies_full_session():
    with patch.object(injector, "copy_to_clipboard", return_value=True) as copy, \
         patch.object(injector.user32, "SendInput") as send:
        assert injector.inject_text("بخش دوم", None, "clipboard", "بخش اول بخش دوم")
        copy.assert_called_once_with("بخش اول بخش دوم")
        send.assert_not_called()


def test_clipboard_uses_real_owner_handle_and_closes():
    with patch.object(injector.win32gui, "CreateWindowEx", return_value=123) as create, \
         patch.object(injector.win32gui, "DestroyWindow") as destroy, \
         patch.object(injector.win32clipboard, "OpenClipboard") as open_clip, \
         patch.object(injector.win32clipboard, "CloseClipboard") as close, \
         patch.object(injector.win32clipboard, "EmptyClipboard"), \
         patch.object(injector.win32clipboard, "SetClipboardText") as put:
        assert injector.copy_to_clipboard("سلام")
        assert create.call_count == 1
        open_clip.assert_called_once_with(123)
        put.assert_called_once_with("سلام", injector.win32con.CF_UNICODETEXT)
        close.assert_called_once()
        destroy.assert_called_once_with(123)


def test_direct_input_prefers_pasting_whole_phrase():
    with patch.object(injector, "_paste_phrase", return_value=True) as paste, \
         patch.object(injector, "_send_unicode") as unicode_input:
        assert injector.inject_text("متن یک‌جا\nخط دوم", TARGET, "direct", "")
        paste.assert_called_once_with("متن یک‌جا\nخط دوم", TARGET)
        unicode_input.assert_not_called()


def test_clipboard_changed_after_paste_is_not_restored():
    with patch.object(injector.win32clipboard, "OpenClipboard"), \
         patch.object(injector.win32clipboard, "CloseClipboard"), \
         patch.object(injector.win32clipboard, "GetClipboardSequenceNumber", return_value=33), \
         patch.object(injector.win32clipboard, "EmptyClipboard") as empty:
        injector._restore_text_clipboard(1, 32, "old")
        empty.assert_not_called()


def test_paste_sends_whole_multiline_phrase_and_restores_prior_text():
    clipboard = MagicMock()
    clipboard.EnumClipboardFormats.side_effect = [injector.win32con.CF_UNICODETEXT, 0]
    clipboard.GetClipboardData.return_value = "متن قبلی"
    clipboard.GetClipboardSequenceNumber.return_value = 11
    with patch.object(injector, "win32clipboard", clipboard), \
         patch.object(injector, "capture_target", return_value=TARGET), \
         patch.object(injector, "_wait_for_modifiers", return_value=True), \
         patch.object(injector.win32gui, "CreateWindowEx", return_value=9), \
         patch.object(injector.win32gui, "DestroyWindow"), \
         patch.object(injector.user32, "SendInput", return_value=4) as send, \
         patch.object(injector.time, "sleep"):
        assert injector._paste_phrase("خط یک\nخط دو", TARGET)
        assert [args.args[0] for args in clipboard.SetClipboardText.call_args_list] == [
            "خط یک\r\nخط دو", "متن قبلی"
        ]
        assert clipboard.EmptyClipboard.call_count == 2
        assert [evt.union.ki.wVk for evt in send.call_args.args[1]] == [17, 86, 86, 17]


def test_rich_clipboard_is_never_overwritten_for_direct_paste():
    clipboard = MagicMock()
    clipboard.EnumClipboardFormats.return_value = injector.win32con.CF_BITMAP
    with patch.object(injector, "win32clipboard", clipboard), \
         patch.object(injector, "capture_target", return_value=TARGET), \
         patch.object(injector, "_wait_for_modifiers", return_value=True), \
         patch.object(injector.win32gui, "CreateWindowEx", return_value=9), \
         patch.object(injector.win32gui, "DestroyWindow"), \
         patch.object(injector, "_send_unicode", return_value=True) as alternate:
        assert injector.inject_text("متن", TARGET, "direct", "")
        clipboard.EmptyClipboard.assert_not_called()
        alternate.assert_called_once_with("متن", TARGET)
