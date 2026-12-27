from app.languages import SPEECH_LANGUAGES
from app.i18n import tr, direction, language
from app.core.input_language import keyboard_language, restore_from_tray
from app.core.injector import capture_target
from app.core.live import LIVE_MODELS
from PySide6.QtCore import QTimer
import sys
import ctypes
from ctypes import wintypes

# تضمین انکودینگ UTF-8 برای ترمینال و دیباگر ویندوز
if sys.stdout and hasattr(sys.stdout, "reconfigure"):
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
if sys.stderr and hasattr(sys.stderr, "reconfigure"):
    try:
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

from PySide6.QtWidgets import QApplication
from PySide6.QtCore import Qt
from PySide6.QtGui import QFont

from app.config import config
from app.version import __version__, __app_name__
from app.core.engine import SpeechEngine, SpeechState
from app.core.injector import copy_to_clipboard
from app.core.audio_meter import get_input_devices
from app.core.autostart import STARTUP_FLAG, upgrade_autostart
from app.core.hotkey import HotkeyManager
from app.core.updater import check_updates_background, UpdateResult
from app.ui.fonts import load_fonts, FONT_FAMILY
from app.ui.pill_widget import FloatingPillWidget
from app.ui.settings_win import SettingsDialog
from app.ui.tray_icon import SystemTrayManager
from app.ui.theme import create_app_icon
from app.ui.theme_manager import resolve_theme, get_colors

MUTEX_NAME = r"Local\VoiceToTextWindows_SingleInstance_v2"
_mutex_handle = None


def ensure_single_instance() -> bool:
    global _mutex_handle
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    k32.CreateMutexW.argtypes = (ctypes.c_void_p, wintypes.BOOL, wintypes.LPCWSTR)
    k32.CreateMutexW.restype = wintypes.HANDLE
    _mutex_handle = k32.CreateMutexW(None, False, MUTEX_NAME)
    return bool(_mutex_handle) and ctypes.get_last_error() != 183


def apply_global_theme(app: QApplication):
    """اعمال تم سراسری بر اساس تنظیمات کاربر."""
    setting = config.get("theme", "system")
    resolved = resolve_theme(setting)
    colors = get_colors(resolved)

    # تنظیم palette برای سازگاری بهتر
    from PySide6.QtGui import QPalette, QColor
    palette = QPalette()
    palette.setColor(QPalette.ColorRole.Window, QColor(colors["bg"]))
    palette.setColor(QPalette.ColorRole.WindowText, QColor(colors["text_primary"]))
    palette.setColor(QPalette.ColorRole.Base, QColor(colors["bg_card"]))
    palette.setColor(QPalette.ColorRole.AlternateBase, QColor(colors["bg_card2"]))
    palette.setColor(QPalette.ColorRole.Text, QColor(colors["text_primary"]))
    palette.setColor(QPalette.ColorRole.ButtonText, QColor(colors["text_primary"]))
    palette.setColor(QPalette.ColorRole.Highlight, QColor(colors["accent"]))
    palette.setColor(QPalette.ColorRole.HighlightedText, QColor("#ffffff"))
    app.setPalette(palette)


def check_compatibility():
    """Exercise the packaged Qt, PortAudio and Vosk binaries without recording."""
    import sounddevice
    from app.core.live import LiveDecoder

    app = QApplication([sys.argv[0]])
    load_fonts()
    engine = SpeechEngine()
    try:
        widget = FloatingPillWidget(engine)
        widget.winId()
        app.processEvents()
        sounddevice.query_hostapis()
        for code in ("fa-IR", "en-US"):
            decoder = LiveDecoder(code, lambda _: None, lambda _: None, compact=True)
            decoder.feed(bytes(16000 * 2))
            decoder.finish()
    finally:
        engine.close()


def main():
    if sys.argv[1:] == ["--check-compatibility"]:
        check_compatibility()
        return

    # شناسه یکتای نرم‌افزار برای شناسایی توسط تسک‌بار و تنظیمات ویندوز ۱۱
    try:
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("MostafaAfrouzi.VoiceToTextWindows.App")
    except Exception:
        pass

    if not ensure_single_instance():
        print(tr('Another instance is running.'))
        sys.exit(0)

    app = QApplication(sys.argv)
    app.setApplicationName(__app_name__)
    app.setApplicationVersion(__version__)
    app.setOrganizationName("MostafaAfrouzi")
    app.setQuitOnLastWindowClosed(False)
    app.setLayoutDirection(direction())

    # بارگذاری فونت Vazirmatn
    load_fonts()
    app.setFont(QFont(FONT_FAMILY, 12))
    app.setWindowIcon(create_app_icon())
    apply_global_theme(app)

    # موتور Streaming
    engine = SpeechEngine()

    # ویجت شناور؛ تا شروع دیکته یا درخواست کاربر پنهان می‌ماند
    pill = FloatingPillWidget(engine)
    upgrade_autostart()

    # سیستم‌تری با آیکون استاندارد
    tray = SystemTrayManager()
    tray.show()

    # مدیریت settings dialog
    settings_dialog_ref = [None]

    def _on_settings_finished(_):
        settings_dialog_ref[0] = None

    def open_settings():
        if settings_dialog_ref[0] is None:
            def configure(keys):
                return "" if hotkey_mgr.configure(keys) else hotkey_mgr.error_action
            dlg = SettingsDialog(configure_shortcuts=configure)
            old_ui = language()
            settings_dialog_ref[0] = dlg

            def on_saved():
                app.setLayoutDirection(direction())
                if language() != old_ui:
                    old_menu = tray.menu
                    tray._init_menu()
                    old_menu.deleteLater()
                    pill.settings_btn.setToolTip(tr("Settings"))
                    pill.hide_btn.setToolTip(tr("Hide widget"))
                    pill.settings_btn.setAccessibleName(tr("Settings"))
                    pill.hide_btn.setAccessibleName(tr("Hide widget"))
                    pill._update_state_ui(engine.state, "")
                    tray.copy_action.setEnabled(bool(engine.latest_text))
                    show_state(engine.state, "")
                pill.refresh_language()
                # اعمال تم جدید
                apply_global_theme(app)
                pill.update_theme()
                tray.refresh_menu()

            dlg.settings_saved.connect(on_saved)
            dlg.finished.connect(_on_settings_finished)

        settings_dialog_ref[0].show()
        settings_dialog_ref[0].raise_()
        settings_dialog_ref[0].activateWindow()

    # کلید میانبر سراسری
    hotkey_mgr = HotkeyManager(on_triggered_callback=lambda: pill.bridge.hotkey_triggered.emit())
    app.installNativeEventFilter(hotkey_mgr)
    hotkey_registered = hotkey_mgr.start()

    # پیام راهنمای کنسول و اعلان سیستم
    cur_hotkey = config.get("hotkey", "ctrl+alt+v").upper()
    print("=" * 60)
    print(tr('Voice-to-Text Windows v{} started.').format(__version__))
    print(tr('Shortcut: {}').format(cur_hotkey))
    print(tr('Tray icon ready.'))

    mics = get_input_devices()
    if not mics:
        print(tr('No microphone detected.'))
        tray.showMessage(
            tr('Microphone unavailable'),
            tr('Connect a microphone or headset.'),
            tray.MessageIcon.Warning,
            6000
        )
    elif hotkey_registered:
        if STARTUP_FLAG not in sys.argv:
            tray.showMessage(
                "Voice-to-Text Windows",
                tr('Ready. Press {} to dictate.').format(cur_hotkey),
                tray.MessageIcon.Information,
                4000
            )
    else:
        tray.showMessage(tr('Shortcut unavailable'), tr('Choose another shortcut in Settings.'))
    print("=" * 60)

    # اتصال سیگنال‌ها
    last_target = None
    last_layout = None
    def poll_input():
        nonlocal last_target, last_layout
        target = capture_target()
        if target:
            last_target = target
        if config.get("follow_keyboard") and target:
            detected = keyboard_language(target, config.get("favorites"))
            if detected and detected != last_layout:
                select_language(detected)
            last_layout = detected
        elif not config.get("follow_keyboard"):
            last_layout = None
        pill.refresh_language()

    def tray_toggle():
        if engine.state in (SpeechState.IDLE, SpeechState.SUCCESS, SpeechState.ERROR):
            restore_from_tray(last_target)
        engine.toggle()
    tray.toggle_listening_requested.connect(tray_toggle)
    def select_language(code):
        config.set("language", code)
        pill.refresh_language()
        tray.refresh_menu()

    def show_state(state, message):
        active = state in (SpeechState.LISTENING, SpeechState.TRANSCRIBING)
        tray.set_state(state, message)
        tray.cancel_action.setEnabled(active)
        tray.toggle_action.setEnabled(state != SpeechState.TRANSCRIBING)
        if state == SpeechState.ERROR:
            tray.showMessage(tr('Dictate'), message, tray.MessageIcon.Warning)

    def copy_latest():
        if not copy_to_clipboard(engine.latest_text):
            tray.showMessage(tr('Clipboard'), tr('Could not copy the text. Try again.'))

    def shortcut(action):
        favorites = config.get("favorites")
        if action == "next":
            current = config.get("language")
            index = favorites.index(current) + 1 if current in favorites else 0
            select_language(favorites[index % len(favorites)])
        elif action == "copy":
            copy_latest()
        elif action == "cancel" and engine.state in (SpeechState.LISTENING, SpeechState.TRANSCRIBING):
            engine.cancel()
        elif action == "widget":
            pill.toggle_visible()
        elif action in SPEECH_LANGUAGES:
            select_language(action)

    hotkey_mgr.on_action = shortcut
    watcher = QTimer(app)
    watcher.setInterval(250)
    watcher.timeout.connect(poll_input)
    watcher.start()
    show_state(engine.state, "")
    engine.on_result = lambda raw, cleaned: pill.bridge.text_ready.emit()
    pill.bridge.text_ready.connect(lambda: tray.copy_action.setEnabled(True), Qt.ConnectionType.QueuedConnection)
    pill.bridge.state_changed.connect(show_state, Qt.ConnectionType.QueuedConnection)
    pill.language_changed.connect(tray.refresh_menu)
    tray.language_selected.connect(select_language)
    tray.copy_requested.connect(copy_latest)
    tray.cancel_requested.connect(engine.cancel)
    tray.show_widget_requested.connect(pill.show_pinned)
    tray.open_settings_requested.connect(open_settings)
    pill.open_settings_requested.connect(open_settings)

    def quit_app():
        hotkey_mgr.unregister()
        engine.close()
        tray.hide()
        pill.close()
        app.quit()

    tray.quit_requested.connect(quit_app)

    # بررسی بروزرسانی در پس‌زمینه (پس از ۸ ثانیه از اجرا)
    if config.get("check_updates_on_start", True):
        def on_update_found(result: UpdateResult):
            # نمایش اعلان در سیستم‌تری
            tray.showMessage(
                tr('Update available'),
                tr('Version {} is available. Open Settings to download.').format(result.latest_version),
                tray.MessageIcon.Information,
                5000
            )
            # اگر settings باز بود آن را نیز آگاه کن
            if settings_dialog_ref[0]:
                settings_dialog_ref[0].notify_update_available(result)

        pill.bridge.update_available.connect(on_update_found, Qt.ConnectionType.QueuedConnection)
        check_updates_background(
            on_update_available=pill.bridge.update_available.emit,
            delay_seconds=8.0
        )

    exit_code = app.exec()
    hotkey_mgr.unregister()
    engine.close()
    sys.exit(exit_code)


if __name__ == "__main__":
    main()
