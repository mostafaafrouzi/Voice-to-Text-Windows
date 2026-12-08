from PySide6.QtCore import Signal, Qt
from PySide6.QtGui import QAction
from PySide6.QtWidgets import QMenu, QSystemTrayIcon
from .theme import create_app_icon, get_check_icon_path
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
        super().__init__(create_app_icon(), parent)
        self.setToolTip("تایپ صوتی ویندوز")
        load_fonts()

        self._init_menu()
        self.update_theme()
        self.activated.connect(self._on_tray_activated)

    def _init_menu(self):
        self.menu = QMenu()
        self.menu.setLayoutDirection(Qt.LayoutDirection.RightToLeft)

        # اکشن شروع / توقف
        hotkey_str = config.get("hotkey", "ctrl+alt+v").upper()
        self.toggle_action = QAction(f"🎤 شروع / توقف تایپ صوتی (\u200E{hotkey_str}\u200E)", self.menu)
        self.toggle_action.triggered.connect(self.toggle_listening_requested.emit)
        self.menu.addAction(self.toggle_action)

        self.menu.addSeparator()

        self.language_menu = self.menu.addMenu("زبان گفتار")
        self.language_actions = {}
        for code, name in SPEECH_LANGUAGES.items():
            action = self.language_menu.addAction(name)
            action.setCheckable(True)
            action.triggered.connect(lambda checked, code=code: self.language_selected.emit(code))
            self.language_actions[code] = action
        self.copy_action = self.menu.addAction("کپی آخرین دیکته")
        self.copy_action.setEnabled(False)
        self.copy_action.triggered.connect(self.copy_requested.emit)
        self.cancel_action = self.menu.addAction("لغو دیکته")
        self.cancel_action.setEnabled(False)
        self.cancel_action.triggered.connect(self.cancel_requested.emit)
        self.menu.addAction("نمایش ویجت", self.show_widget_requested.emit)

        # تنظیمات
        self.settings_action = QAction("⚙️ تنظیمات...", self.menu)
        self.settings_action.triggered.connect(self.open_settings_requested.emit)
        self.menu.addAction(self.settings_action)

        # اجرای خودکار با ویندوز
        self.autostart_action = QAction("🚀 اجرای خودکار با ویندوز", self.menu)
        self.autostart_action.setCheckable(True)
        self.autostart_action.setChecked(is_autostart_enabled())
        self.autostart_action.triggered.connect(self._on_autostart_toggled)
        self.menu.addAction(self.autostart_action)

        self.menu.addSeparator()

        # خروج
        self.quit_action = QAction("❌ خروج از برنامه", self.menu)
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
        self.toggle_action.setText(f"🎤 شروع / توقف تایپ صوتی (\u200E{hotkey_str}\u200E)")
        current = config.get("language")
        self.language_menu.setTitle(f"زبان گفتار · {language_name(current)}")
        for code, action in self.language_actions.items():
            action.setChecked(code == current)
        self.autostart_action.setChecked(is_autostart_enabled())
        self.update_theme()

    def _on_autostart_toggled(self, checked: bool):
        set_autostart(checked)
        config.set("autostart", checked)

    def _on_tray_activated(self, reason):
        if reason == QSystemTrayIcon.ActivationReason.Trigger:
            self.show_widget_requested.emit()
