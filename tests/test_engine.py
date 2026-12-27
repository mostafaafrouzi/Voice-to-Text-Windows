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


def test_live_without_a_field_makes_the_text_available_to_copy():
    engine = make_engine()
    engine.on_result = Mock()
    session = engine._session
    try:
        for words in ("کتاب", "ها", "نقطه"):
            engine._live_words(session, words, None)
        engine.on_result.assert_called()
        engine._capture_finished(session, "")
        assert engine.state == SpeechState.ERROR
        assert engine.latest_text == "کتاب\u200cها."
    finally:
        engine.close()


@patch("app.core.engine.inject_text", return_value=True)
def test_live_joins_persian_suffixes_delivered_separately(inject):
    engine = make_engine()
    session = engine._session
    target = (1, 2, 3)
    try:
        engine._live_words(session, "کتاب", None)
        for words in ("ها", "را", "سریع", "تر", "بخوان"):
            engine._live_words(session, words, target)
        expected = "کتاب\u200cها را سریع\u200cتر بخوان"
        assert "".join(call.args[0] for call in inject.call_args_list) == expected
        assert engine.latest_text == expected
        session.settings["enable_half_space"] = False
        engine._live_words(session, "ها", target)
        assert engine.latest_text == expected + " ها"
    finally:
        engine.close()


@patch("app.core.engine.play_cancel_sound")
@patch("app.core.engine.play_start_sound")
@patch("app.core.engine.config.all", side_effect=lambda: dict(DEFAULT_CONFIG))
@patch("app.core.engine.LiveAudioRecorder")
def test_new_recording_starts_while_cancelled_recorder_is_finishing(recorder, *_):
    old, new = Mock(), Mock()
    recorder.side_effect = [old, new]
    engine = StreamingSpeechEngine()
    try:
        engine.start_listening()
        old_session = engine._session
        engine.cancel()
        engine.start_listening()
        new.start.assert_called_once()
        engine._capture_finished(old_session, "")
        assert engine.state == SpeechState.LISTENING
        engine.stop_and_finalize()
        new.stop.assert_called_once_with()
    finally:
        engine.close()
