from app.i18n import tr, direction
from .language_menu import populate_languages
from .about import show_about
from .brand import tray_icon as status_icon
from PySide6.QtCore import Signal, Qt
from PySide6.QtGui import QAction
from PySide6.QtWidgets import QMenu, QSystemTrayIcon
from .theme import get_check_icon_path
from .theme_manager import resolve_theme, get_colors
from .fonts import load_fonts, get_font, FONT_FAMILY
from ..config import config
from ..languages import SPEECH_LANGUAGES, language_name
from ..core.autostart import is_autostart_enabled, set_autostart


class SystemTrayManager(QSystemTrayIcon):
    """
    مدیریت آیکون سیستم‌تری ویندوز با منوی دسترسی سریع و تم هماهنگ.
    """

    toggle_listening_requested = Signal()
    language_selected = Signal(str)
    copy_requested = Signal()
    cancel_requested = Signal()
    show_widget_requested = Signal()
    open_settings_requested = Signal()
    quit_requested = Signal()

    def __init__(self, parent=None):
        super().__init__(status_icon("idle"), parent)
        self.setToolTip(tr('Voice-to-Text Windows'))
        load_fonts()

        self._init_menu()
        self.update_theme()
        self.activated.connect(self._on_tray_activated)

    def _init_menu(self):
        self.menu = QMenu()
        self.menu.setLayoutDirection(direction())

        # اکشن شروع / توقف
        hotkey_str = config.get("hotkey", "ctrl+alt+v").upper()
        self.toggle_action = QAction(tr('Start / stop dictation ({})').format(hotkey_str), self.menu)
        self.toggle_action.triggered.connect(self.toggle_listening_requested.emit)
        self.menu.addAction(self.toggle_action)

        self.menu.addSeparator()

        self.language_menu = self.menu.addMenu(tr('Speech language'))
        populate_languages(self.language_menu, self.language_selected.emit)
        self.copy_action = self.menu.addAction(tr('Copy last dictation'))
        self.copy_action.setEnabled(False)
        self.copy_action.triggered.connect(self.copy_requested.emit)
        self.cancel_action = self.menu.addAction(tr('Cancel dictation'))
        self.cancel_action.setEnabled(False)
        self.cancel_action.triggered.connect(self.cancel_requested.emit)
        self.menu.addAction(tr('Show widget'), self.show_widget_requested.emit)

        # تنظیمات
        self.settings_action = QAction(tr('Settings…'), self.menu)
        self.settings_action.triggered.connect(self.open_settings_requested.emit)
        self.menu.addAction(self.settings_action)
        self.menu.addAction(tr('About'), lambda: show_about())

        # اجرای خودکار با ویندوز
        self.autostart_action = QAction(tr('Start with Windows'), self.menu)
        self.autostart_action.setCheckable(True)
        self.autostart_action.setChecked(is_autostart_enabled())
        self.autostart_action.triggered.connect(self._on_autostart_toggled)
        self.menu.addAction(self.autostart_action)

        self.menu.addSeparator()

        # خروج
        self.quit_action = QAction(tr('Quit'), self.menu)
        self.quit_action.triggered.connect(self.quit_requested.emit)
        self.menu.addAction(self.quit_action)

        self.setContextMenu(self.menu)

    def update_theme(self):
        setting = config.get("theme", "system")
        resolved = resolve_theme(setting)
        c = get_colors(resolved)
        check_path = get_check_icon_path()

        self.menu.setFont(get_font(12))
        self.menu.setStyleSheet(f"""
            QMenu {{
                background-color: {c["bg_card"]};
                border: 1px solid {c["border"]};
                border-radius: 8px;
                padding: 6px;
                font-family: '{FONT_FAMILY}', 'Segoe UI', Tahoma;
                font-size: 12px;
            }}
            QMenu::item {{
                padding: 6px 20px 6px 14px;
                border-radius: 6px;
                color: {c["text_primary"]};
                background: transparent;
            }}
            QMenu::item:selected {{
                background-color: {c["accent"]};
                color: #ffffff;
            }}
            QMenu::separator {{
                height: 1px;
                background-color: {c["border"]};
                margin: 4px 6px;
            }}
            QMenu::indicator {{
                width: 16px;
                height: 16px;
            }}
            QMenu::indicator:checked {{
                image: url({check_path});
            }}
        """)

    def refresh_menu(self):
        hotkey_str = config.get("hotkey", "ctrl+alt+v").upper()
        self.toggle_action.setText(tr('Start / stop dictation ({})').format(hotkey_str))
        current = config.get("language")
        self.language_menu.setTitle(tr('Speech language · {}').format(language_name(current)))
        populate_languages(self.language_menu, self.language_selected.emit)
        self.autostart_action.setChecked(is_autostart_enabled())
        self.update_theme()

    def _on_autostart_toggled(self, checked: bool):
        set_autostart(checked)
        config.set("autostart", checked)

    def set_state(self, state, message=""):
        self.setIcon(status_icon(state))
        status = {"listening": "On · click to stop", "transcribing": "Processing", "error": "Microphone error"}
        self.setToolTip(tr('Voice-to-Text Windows') + "\n" + (message or tr(status.get(state, "Off · click to dictate"))))

    def _on_tray_activated(self, reason):
        if reason == QSystemTrayIcon.ActivationReason.Trigger:
            self.toggle_listening_requested.emit()
