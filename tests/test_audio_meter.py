import io
import wave
from unittest.mock import Mock

import numpy as np

from app.core.audio_meter import StreamingAudioRecorder, get_input_devices


class FakeStream:
    samplerate = 48000
    channels = 2

    def __init__(self, frames, on_read=None):
        self.frames = iter(frames)
        self.on_read = on_read

    def read(self, count):
        amplitude = next(self.frames)
        if self.on_read:
            self.on_read()
        mono = (np.sin(np.arange(count) * 0.15) * amplitude).astype("<i2")
        return np.repeat(mono, self.channels).tobytes(), False


def test_first_phrase_auto_stops_without_discarding_initial_speech():
    chunk = Mock()
    recorder = StreamingAudioRecorder(Mock(), lambda: "target", chunk, Mock())
    recorder._capture(FakeStream([1000] * 8 + [0] * 30), 0.8, True, 3.0)
    chunk.assert_called_once()
    audio, target = chunk.call_args.args
    assert target == "target"
    with wave.open(io.BytesIO(audio)) as wav:
        assert wav.getnchannels() == 1
        assert wav.getframerate() == 48000
        assert wav.getsampwidth() == 2


def test_manual_stop_flushes_speech_but_cancel_does_not():
    for discard, expected in [(False, 1), (True, 0)]:
        chunk = Mock()
        recorder = StreamingAudioRecorder(Mock(), Mock(), chunk, Mock())
        count = iter(range(4))

        def stop_after_audio():
            if next(count) == 3:
                recorder.stop(discard=discard)

        recorder._capture(FakeStream([1000] * 4, stop_after_audio), 1.2, False, 3.0)
        assert chunk.call_count == expected


def test_devices_returns_list():
    assert isinstance(get_input_devices(), list)


def test_complete_mode_keeps_quiet_phrases_together():
    chunk = Mock()
    recorder = StreamingAudioRecorder(Mock(), lambda: "target", chunk, Mock())
    frames = [0] * 12 + [90] * 10 + [0] * 18 + [95] * 8 + [0] * 30
    recorder._capture(FakeStream(frames), 0.8, True, 1.0, complete=True)
    chunk.assert_called_once()
    with wave.open(io.BytesIO(chunk.call_args.args[0])) as audio:
        assert audio.getnframes() > 48000


def test_live_mode_crosses_preferred_length_without_cutting_continuous_speech():
    chunk = Mock()
    recorder = StreamingAudioRecorder(Mock(), lambda: "target", chunk, Mock())
    frames = [1000] * 100 + [0] * 45
    recorder._capture(FakeStream(frames), 0.8, True, 2.0)
    chunk.assert_called_once()
    with wave.open(io.BytesIO(chunk.call_args.args[0])) as audio:
        assert audio.getnframes() > 3 * audio.getframerate()
