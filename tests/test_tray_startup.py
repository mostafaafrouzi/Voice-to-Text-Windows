from pathlib import Path
from unittest.mock import Mock, patch

import pytest
from PySide6.QtWidgets import QApplication

from app.core import autostart
from app.core.engine import SpeechState
from app.ui.brand import render
from app.ui.pill_widget import FloatingPillWidget


@pytest.fixture
def pill():
    QApplication.instance() or QApplication([])
    widget = FloatingPillWidget(Mock(state=SpeechState.IDLE, recording_language=None))
    with patch.object(widget, "underMouse", return_value=False):
        yield widget
    widget.close()


def test_widget_appears_only_while_dictating(pill):
    assert not pill.isVisible()
    pill._update_state_ui(SpeechState.LISTENING, "")
    assert pill.isVisible() and not pill._hide_timer.isActive()
    pill._update_state_ui(SpeechState.TRANSCRIBING, "")
    assert not pill._hide_timer.isActive()
    pill._update_state_ui(SpeechState.SUCCESS, "")
    assert pill._hide_timer.isActive()
    pill._update_state_ui(SpeechState.LISTENING, "")
    assert not pill._hide_timer.isActive()
    pill._update_state_ui(SpeechState.ERROR, "x")
    pill._auto_hide()
    assert not pill.isVisible()


def test_widget_opened_by_the_user_stays(pill):
    pill.toggle_visible()
    pill._update_state_ui(SpeechState.LISTENING, "")
    pill._update_state_ui(SpeechState.SUCCESS, "")
    assert pill.isVisible() and not pill._hide_timer.isActive()
    pill.toggle_visible()
    assert not pill.isVisible()


def test_showing_the_widget_during_a_recording_keeps_it_open(pill):
    pill._update_state_ui(SpeechState.LISTENING, "")
    pill.show_pinned()
    pill._update_state_ui(SpeechState.SUCCESS, "")
    pill._auto_hide()
    assert pill.isVisible()


def test_tray_states_have_distinct_icons():
    QApplication.instance() or QApplication([])
    images = [render(16, state).toImage() for state in ("idle", "listening", "transcribing", "error")]
    assert all(a != b for i, a in enumerate(images) for b in images[i + 1:])


@pytest.mark.parametrize("value, upgraded", [
    (r'"C:\App\VoiceToText.exe"', True),
    (r'"C:\App\VoiceToText.exe" --startup', False),
    (r'"C:\Other\VoiceToText.exe"', False),
])
def test_only_this_executables_old_startup_entry_is_upgraded(value, upgraded):
    with patch.object(autostart.sys, "frozen", True, create=True), \
         patch.object(autostart.sys, "executable", r"C:\App\VoiceToText.exe"), \
         patch.object(autostart.winreg, "OpenKey"), \
         patch.object(autostart.winreg, "QueryValueEx", return_value=(value, 1)), \
         patch.object(autostart, "set_autostart") as write:
        autostart.upgrade_autostart()
    assert write.called == upgraded


def test_app_and_installer_register_the_same_startup_flag():
    with patch.object(autostart.sys, "frozen", True, create=True), \
         patch.object(autostart.winreg, "OpenKey"), \
         patch.object(autostart.winreg, "SetValueEx") as write:
        assert autostart.set_autostart(True)
    assert write.call_args.args[-1].endswith('" ' + autostart.STARTUP_FLAG)
    script = Path("installer/setup.iss").read_text(encoding="utf-8")
    assert f'{{#AppExeName}}"" {autostart.STARTUP_FLAG}"' in script
