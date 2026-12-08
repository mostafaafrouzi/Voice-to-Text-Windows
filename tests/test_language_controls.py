import json
from unittest.mock import patch

from PySide6.QtWidgets import QApplication, QSystemTrayIcon

from app.config import ConfigManager
from app.core.hotkey import HotkeyManager
from app.ui.about import website_url
from app.ui.tray_icon import SystemTrayManager


def test_migration_preserves_existing_language_and_sanitizes_favorites(tmp_path):
    path = tmp_path / "config.json"
    assert ConfigManager(path).get("ui_language") == "system"
    path.write_text(json.dumps({"language": "en-US", "favorites": ["en-US", "xx", "fa-IR", "en-US"]}))
    settings = ConfigManager(path)
    assert settings.get("ui_language") == "fa"
    assert settings.get("language") == "en-US"
    assert settings.get("favorites") == ["en-US", "fa-IR"]


def test_hotkey_conflict_keeps_previous_actions():
    manager = HotkeyManager(lambda: None)
    with patch("app.core.hotkey.user32.RegisterHotKey", side_effect=[True, True, False]), patch("app.core.hotkey.user32.UnregisterHotKey") as remove:
        assert manager.configure({"toggle": "ctrl+alt+v"})
        previous = dict(manager._dispatch)
        assert not manager.configure({"toggle": "alt+ctrl+v", "copy": "ctrl+alt+c", "next": "ctrl+alt+l"})
        remove.assert_called_once()
        assert manager._dispatch == previous
        assert manager.error_action == "next"
        assert not manager.configure({"next": "ctrl+alt+v", "widget": "alt+ctrl+v"})
        assert manager._dispatch == previous


def test_tray_left_click_toggles_and_right_click_preserves_recording():
    app = QApplication.instance() or QApplication([])
    tray = SystemTrayManager()
    clicks = []
    tray.toggle_listening_requested.connect(lambda: clicks.append(True))
    tray._on_tray_activated(QSystemTrayIcon.Trigger)
    tray._on_tray_activated(QSystemTrayIcon.Context)
    assert clicks == [True]
    assert tray.contextMenu() is not None
    tray._on_tray_activated(QSystemTrayIcon.Trigger)
    assert clicks == [True, True]


def test_about_links_follow_interface_language():
    for lang, path in [("fa", "/"), ("en", "/en/")]:
        with patch("app.ui.about.language", return_value=lang):
            for site, host in [("agency", "marunagency.com"), ("developer", "afrouzi.ir")]:
                url = website_url(site)
                assert (url.host(), url.path()) == (host, path)
                assert "utm_content=" + site + "_" + lang in url.query()
