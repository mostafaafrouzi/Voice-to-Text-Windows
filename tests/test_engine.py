import io
import urllib.request
from concurrent.futures import Future
from unittest.mock import Mock, patch

from app.config import DEFAULT_CONFIG
from app.core.engine import DictationSession, SpeechState, StreamingSpeechEngine


def make_engine():
    engine = StreamingSpeechEngine()
    engine._session = DictationSession(dict(DEFAULT_CONFIG), urllib.request.build_opener())
    return engine


def result(text="", error=""):
    future = Future()
    future.set_result((text, text, error))
    return future


@patch("app.core.engine.inject_text", return_value=True)
def test_capture_and_responses_finish_in_order(inject):
    engine = make_engine()
    session = engine._session
    session.submitted = 3
    target = (1, 2, 3)
    try:
        engine._capture_finished(session, "")
        assert engine.state == SpeechState.TRANSCRIBING
        engine._deliver(session, 1, target, result("متن دوم"))
        engine._deliver(session, 2, target, result("؟"))
        inject.assert_not_called()
        engine._deliver(session, 0, target, result("متن اول"))
        assert [call.args[0] for call in inject.call_args_list] == ["متن اول", " متن دوم", "؟"]
        assert engine.latest_text == "متن اول متن دوم؟"
        assert engine.state == SpeechState.SUCCESS
    finally:
        engine.close()


@patch("app.core.engine.inject_text")
def test_cancel_discards_stale_result(inject):
    engine = make_engine()
    previous = engine._session
    recorder = Mock()
    engine._recorder = recorder
    try:
        engine.cancel()
        recorder.stop.assert_called_once_with(discard=True)
        engine._capture_finished(previous, "old recorder failed")
        engine._session = DictationSession(dict(DEFAULT_CONFIG), urllib.request.build_opener())
        engine._set_state(SpeechState.LISTENING)
        engine._deliver(previous, 0, (1, 2, 3), result("قدیمی"))
        assert engine.state == SpeechState.LISTENING
        inject.assert_not_called()
    finally:
        engine.close()


@patch("app.core.engine.inject_text", return_value=False)
def test_unavailable_target_leaves_recoverable_text(inject):
    engine = make_engine()
    session = engine._session
    session.submitted = 1
    try:
        engine._deliver(session, 0, None, result("سلام"))
        engine._capture_finished(session, "")
        assert engine.latest_text == "سلام"
        assert engine.state == SpeechState.ERROR
    finally:
        engine.close()


@patch("app.core.engine.sr.AudioFile")
@patch("app.core.engine.sr.Recognizer")
@patch("app.core.engine.create_request_builder")
def test_request_uses_session_language_timeout_and_opener(builder, recognizer, audio_file):
    opener = Mock()
    opener.open.return_value.__enter__ = Mock(return_value=io.BytesIO(
        b'{"result":[{"alternative":[{"transcript":"hello"}]}]}'
    ))
    opener.open.return_value.__exit__ = Mock(return_value=False)
    session = DictationSession(dict(DEFAULT_CONFIG, language="en-US"), opener)
    assert StreamingSpeechEngine._recognize(session, b"wav") == ("hello", "hello", "")
    assert builder.call_args.kwargs["language"] == "en-US"
    assert builder.call_args.kwargs["endpoint"].startswith("https://")
    assert opener.open.call_args.kwargs["timeout"] == 8


def test_parse_response_keeps_all_final_segments():
    stream = io.BytesIO(
        b'{"result":[]}\n'
        b'{"result_index":1,"result":[{"alternative":[{"transcript":"two"}],"final":true}]}\n'
        b'{"result_index":0,"result":[{"alternative":[{"transcript":"draft"}],"final":false}]}\n'
        b'{"result_index":0,"result":[{"alternative":[{"transcript":"one"}],"final":true}]}\n'
    )
    assert StreamingSpeechEngine._parse_response(stream) == "one two"

@patch("app.core.engine.inject_text", return_value=True)
def test_live_recovers_initial_words_when_field_becomes_focused(inject):
    engine = make_engine()
    session = engine._session
    target = (1, 2, 3)
    try:
        engine._live_words(session, "سلام", None)
        inject.assert_not_called()
        engine._live_words(session, "دوست من", target)
        engine._live_words(session, "خوبی", (4, 5, 6))
        assert [c.args[:3] for c in inject.call_args_list] == [
            ("سلام", target, "live_direct"), (" دوست من", target, "live_direct"),
            (" خوبی", target, "live_direct")]
        assert engine.latest_text == "سلام دوست من خوبی"
        engine._live_endpoint(session)
        engine._live_words(session, "تازه", (4, 5, 6))
        assert inject.call_args.args[:3] == ("تازه", (4, 5, 6), "live_direct")
    finally:
        engine.close()
