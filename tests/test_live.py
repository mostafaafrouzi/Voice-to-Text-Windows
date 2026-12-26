import json
import threading
import time
from unittest.mock import Mock, patch
from app.config import DEFAULT_CONFIG
from app.core.engine import StreamingSpeechEngine
from app.core import live
from app.core.audio_meter import RecorderError
from app.core.live import LiveAudioRecorder, LiveDecoder
import pytest


def word(value, start, end):
    return {"word": value, "start": start, "end": end}


def test_stream_commits_once_and_flushes_the_last_word():
    rec = Mock()
    first = word("سلام", 0.1, 0.4)
    last = word("دنیا", 0.4, 0.8)
    rec.AcceptWaveform.side_effect = [False, False]
    rec.PartialResult.side_effect = [json.dumps({"partial": "سلام"}),
                                    json.dumps({"partial_result": [first]}),
                                    json.dumps({"partial": "سلام دنیا"}),
                                    json.dumps({"partial_result": [first]})]
    rec.FinalResult.return_value = json.dumps({"result": [first, last]})
    with patch("vosk.KaldiRecognizer", return_value=rec), patch("app.core.live.load_model"):
        previews, written = [], []
        decoder = LiveDecoder("fa-IR", previews.append, written.append)
        decoder.feed(b"pcm")
        assert written == ["سلام"]
        decoder.feed(b"pcm")
        decoder.finish()
        assert written == ["سلام", "دنیا"]
        assert previews == ["سلام", "سلام دنیا", ""]


def test_default_routes_persian_to_local_decoder_and_discards_late_words():
    with patch("app.core.engine.LiveAudioRecorder") as recorder, patch("app.core.engine.play_start_sound"), patch("app.core.engine.play_cancel_sound"), patch("app.core.engine.config.all", return_value=dict(DEFAULT_CONFIG)), patch("app.core.engine.inject_text") as inject:
        engine = StreamingSpeechEngine()
        try:
            engine.start_listening()
            language, preview, words = recorder.call_args.args
            assert language == "fa-IR"
            recorder.return_value.start.assert_called_once()
            engine.cancel()
            words("قدیمی", (1, 2, 3))
            inject.assert_not_called()
        finally:
            engine.close()

def test_final_transcript_without_timestamps_survives():
    with patch("vosk.KaldiRecognizer"), patch("app.core.live.load_model"):
        written = []
        decoder = LiveDecoder("fa-IR", lambda _: None, written.append)
        decoder._emit([word("سلام", 0.1, 0.4)], False)
        decoder._final(json.dumps({"text": "سلام دنیا"}))
        assert written == ["سلام", "دنیا"]


def test_retimed_words_are_not_repeated_but_spoken_repetitions_survive():
    with patch("vosk.KaldiRecognizer"), patch("app.core.live.load_model"):
        written = []
        decoder = LiveDecoder("fa-IR", lambda _: None, written.append)
        decoder._emit([word("بله", 0, 0.3)], False)
        decoder._emit([word("بله", 0, 0.9)], False)
        decoder._final(json.dumps({"result": [word("بله", 0, 0.6), word("بله", 0.6, 0.9)]}))
        assert written == ["بله", "بله"]


def test_uncertain_persian_tail_waits_for_revision():
    with patch("vosk.KaldiRecognizer"), patch("app.core.live.load_model"):
        written = []
        decoder = LiveDecoder("fa-IR", lambda _: None, written.append)
        first = word("سلام", 0, 0.4)
        decoder._emit([first, dict(word("دریا", 0.4, 0.9), conf=0.5)], False)
        assert written == ["سلام"]
        decoder._final(json.dumps({"result": [first, word("دنیا", 0.4, 0.9)]}))
        assert written == ["سلام", "دنیا"]


def test_first_word_waits_for_agreement_and_resets_at_phrase_boundary():
    with patch("vosk.KaldiRecognizer") as factory, patch("app.core.live.load_model"):
        rec = factory.return_value
        rec.AcceptWaveform.return_value = False
        written = []
        decoder = LiveDecoder("fa-IR", lambda _: None, written.append)
        for draft in ["می روم"] * 8 + ["سالم باش"] * 4 + ["سلام دنیا"] * 6:
            rec.PartialResult.return_value = json.dumps({"partial": draft})
            decoder.feed(bytes(2560))
        assert written == []
        decoder.feed(bytes(2560))
        assert written == ["سلام"]
        decoder._final(json.dumps({"text": "سلام دنیا"}))
        decoder.feed(bytes(2560))
        assert written == ["سلام", "دنیا"]


def test_ambiguous_command_waits_for_the_next_word():
    with patch("vosk.KaldiRecognizer"), patch("app.core.live.load_model"):
        written = []
        decoder = LiveDecoder("fa-IR", lambda _: None, written.append)
        words = [word("سلام", 0, 0.3), word("نقطه", 0.3, 0.6), word("ضعف", 0.6, 0.9)]
        decoder._emit(words[:2], False)
        assert written == ["سلام"]
        decoder._emit(words, False)
        assert written == ["سلام", "نقطه ضعف"]


class FakeStream:
    samplerate = 16000
    channels = 1

    def __init__(self, reads, overflow_at=None):
        self.reads, self.overflow_at, self.count, self.recorder = reads, overflow_at, 0, None

    def read(self, size):
        self.count += 1
        if self.count >= self.reads:
            self.recorder._stop.set()
        time.sleep(0.001)
        return bytes(size * 2), self.count == self.overflow_at


def make_recorder(stream):
    recorder = LiveAudioRecorder("fa-IR", Mock(), Mock(), on_level=Mock(), on_phrase_start=Mock(), on_finished=Mock())
    stream.recorder = recorder
    return recorder


def test_lost_input_warns_after_recording_everything_else():
    stream = FakeStream(20, overflow_at=5)
    recorder = make_recorder(stream)
    with patch("app.core.live.LiveDecoder") as decoder:
        decoder.return_value.feed.return_value = False
        with pytest.raises(RecorderError):
            recorder._capture(stream, 1.2, False, 3)
        assert decoder.return_value.feed.call_count == stream.count == 20
        decoder.return_value.finish.assert_called_once()


def test_cancel_does_not_wait_for_the_model():
    release = threading.Event()
    stream = FakeStream(10**9)
    recorder = make_recorder(stream)
    with patch("app.core.live.LiveDecoder", side_effect=lambda *_, **__: release.wait(10) and Mock()):
        capture = threading.Thread(target=recorder._capture, args=(stream, 1.2, False, 3), daemon=True)
        capture.start()
        time.sleep(0.05)
        recorder.stop(discard=True)
        capture.join(2)
        finished = not capture.is_alive()
        release.set()
    assert finished


def test_simultaneous_recordings_load_a_model_once():
    live._load_model.cache_clear()
    with patch("vosk.Model", side_effect=lambda _: time.sleep(0.1) or object()) as model:
        threads = [threading.Thread(target=live.load_model, args=("test",)) for _ in range(3)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        assert model.call_count == 1
    live._load_model.cache_clear()
