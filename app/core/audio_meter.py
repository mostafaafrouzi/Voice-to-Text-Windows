from app.i18n import tr
import io
import threading
import wave
from collections import deque

import numpy as np

SAMPLE_RATE = 16000
CHANNELS = 1
FRAME_SECONDS = 0.032


def get_input_devices() -> list[dict]:
    """List inputs in the same PortAudio device namespace used by the recorder."""
    try:
        import sounddevice as sd

        default_input = sd.default.device[0]
        host_apis = sd.query_hostapis()
        return [
            {
                "index": index,
                "name": f"{device['name']} ({host_apis[device['hostapi']]['name']})",
                "is_default": index == default_input,
            }
            for index, device in enumerate(sd.query_devices())
            if device["max_input_channels"]
        ]
    except (ImportError, OSError, ValueError):
        return []


class RecorderError(Exception):
    pass


class StreamingAudioRecorder:
    """Capture bounded phrases and flush the final phrase before reporting completion."""

    def __init__(self, on_level, on_phrase_start, on_chunk, on_finished):
        self._on_level = on_level
        self._on_phrase_start = on_phrase_start
        self._on_chunk = on_chunk
        self._on_finished = on_finished
        self._stop = threading.Event()
        self._cancel = threading.Event()

    def start(self, device_index, device_name, silence_timeout, auto_stop, chunk_seconds, complete):
        threading.Thread(
            target=self._record_loop,
            args=(device_index, device_name, silence_timeout, auto_stop, chunk_seconds, complete),
            daemon=True,
            name="AudioRecorder",
        ).start()

    def stop(self, *, discard=False):
        if discard:
            self._cancel.set()
        self._stop.set()

    @staticmethod
    def _open_stream(device_index):
        import sounddevice as sd

        device = sd.query_devices(device_index, "input")
        rate = int(device["default_samplerate"])
        for channels in dict.fromkeys((1, device["max_input_channels"])):
            try:
                return sd.RawInputStream(
                    device=device_index,
                    samplerate=rate,
                    blocksize=0,
                    channels=channels,
                    dtype="int16",
                )
            except sd.PortAudioError:
                if channels == device["max_input_channels"]:
                    raise

    def _record_loop(self, device_index, device_name, silence_timeout, auto_stop, chunk_seconds, complete):
        error = ""
        try:
            if not self._stop.is_set():
                if device_name:
                    matching = [item["index"] for item in get_input_devices() if item["name"] == device_name]
                    if device_index not in matching:
                        if len(matching) != 1:
                            error = tr('The selected microphone is unavailable.')
                            return
                        device_index = matching[0]
                with self._open_stream(device_index) as stream:
                    self._capture(stream, silence_timeout, auto_stop, chunk_seconds, complete)
        except RecorderError as exc:
            error = str(exc)
        except Exception:
            error = tr('Microphone disconnected or unavailable.')
        finally:
            self._on_level(0.0)
            self._on_finished(error)

    def _capture(self, stream, silence_timeout, auto_stop, chunk_seconds, complete=False):
        rate = int(stream.samplerate)
        blocksize = round(rate * FRAME_SECONDS)
        pre_roll = deque(maxlen=10)
        phrase = []
        target = None
        voice_frames = 0
        quiet_frames = 0
        has_spoken = False
        noise = 18.0
        pause_frames = round(0.42 / FRAME_SECONDS)
        short_pause_frames = round(0.22 / FRAME_SECONDS)
        preferred_frames = round(chunk_seconds / FRAME_SECONDS)
        max_frames = round((45.0 if complete else max(7.0, chunk_seconds + 1.0)) / FRAME_SECONDS)
        continuation = False

        def emit_phrase():
            if voice_frames >= (1 if continuation else 3) and not self._cancel.is_set():
                self._on_chunk(self._build_wav(phrase, rate), target)

        while not self._stop.is_set():
            data, _ = stream.read(blocksize)
            samples = np.frombuffer(data, dtype="<i2")
            if samples.size == 0:
                raise OSError("The input stream returned no audio.")
            if stream.channels > 1:
                samples = samples.reshape(-1, stream.channels).mean(axis=1).astype("<i2")
            clean = samples.astype(np.float32)
            clean -= clean.mean()
            rms = float(np.sqrt(np.mean(clean ** 2)))
            threshold = max(22, noise * 1.8 + 14)
            voiced = rms > (threshold * 0.72 if phrase and quiet_frames < pause_frames else threshold)
            self._on_level(min(1.0, max(0.0, (rms - noise) / 1500)))
            frame = samples.tobytes()

            if voiced:
                if not phrase and not continuation:
                    target = self._on_phrase_start()
                    phrase.extend(pre_roll)
                    pre_roll.clear()
                voice_frames += 1
                quiet_frames = 0
                has_spoken |= voice_frames >= 3
            else:
                quiet_frames += 1
                if not phrase or quiet_frames >= pause_frames:
                    noise = 0.98 * noise + 0.02 * rms

            if phrase or voiced or continuation:
                phrase.append(frame)
                if complete and len(phrase) >= max_frames:
                    break
                pause = short_pause_frames if len(phrase) >= preferred_frames else pause_frames
                reached_limit = len(phrase) >= max_frames
                if not complete and (quiet_frames >= pause or reached_limit):
                    emit_phrase()
                    continuation = reached_limit and quiet_frames < short_pause_frames
                    if not continuation and quiet_frames:
                        pre_roll.extend(phrase[-min(quiet_frames, pre_roll.maxlen):])
                    phrase.clear()
                    voice_frames = 0
            else:
                pre_roll.append(frame)

            if auto_stop and quiet_frames * FRAME_SECONDS >= (silence_timeout if has_spoken else 8.0):
                break

        if complete and quiet_frames > 6:
            del phrase[-(quiet_frames - 6):]
        emit_phrase()

    @staticmethod
    def _build_wav(frames, rate=SAMPLE_RATE):
        if not frames:
            return b""
        with io.BytesIO() as buffer:
            with wave.open(buffer, "wb") as wav:
                wav.setparams((CHANNELS, 2, rate, 0, "NONE", "not compressed"))
                wav.writeframes(b"".join(frames))
            return buffer.getvalue()
