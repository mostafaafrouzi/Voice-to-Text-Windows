import json
from unittest.mock import Mock, patch
from app.config import DEFAULT_CONFIG
from app.core.engine import StreamingSpeechEngine
from app.core.live import LiveDecoder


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
