from unittest.mock import patch

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication
from app.config import ConfigManager
from app.ui.settings_win import SettingsDialog


def test_settings_preserve_long_silence_and_selected_mode(tmp_path):
    app = QApplication.instance() or QApplication([])
    path = tmp_path / "config.json"
    cfg = ConfigManager(path)
    cfg.update({"silence_timeout": 4.0, "recognition_mode": "live_fast"})
    with patch("app.i18n.language", return_value="fa"), patch("app.ui.settings_win.config", cfg), patch("app.ui.settings_win.set_autostart"), patch("app.ui.settings_win.get_input_devices", return_value=[]):
        dialog = SettingsDialog(register_hotkey=lambda _: True)
        dialog.show()
        app.processEvents()
        assert dialog.layoutDirection() == Qt.LayoutDirection.RightToLeft
        assert dialog.silence_slider.value() == 40
        assert dialog.mode_combo.currentData() == "live_fast"
        assert not dialog.chunk_slider.isEnabled()
        dialog.mode_combo.setCurrentIndex(dialog.mode_combo.findData("cloud"))
        assert dialog.chunk_slider.isEnabled()
        dialog._save_values()
        saved = ConfigManager(path)
        assert saved.get("recognition_mode") == "cloud"
        assert saved.get("silence_timeout") == 4.0
