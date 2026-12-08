from app.i18n import tr
"""Local incremental dictation with Vosk's word-aligned stable prefix."""
import json
import os
import queue
import threading
from functools import lru_cache
from pathlib import Path

import numpy as np

from .audio_meter import StreamingAudioRecorder

LIVE_MODELS = {
    "fa-IR": "vosk-model-small-fa-0.42",
    "en-US": "vosk-model-small-en-us-0.15",
    "en-GB": "vosk-model-small-en-us-0.15",
}

FULL_PERSIAN_MODEL = "vosk-model-fa-0.42"


def full_model_dir():
    return Path(os.environ.get("LOCALAPPDATA", Path.home())) / "VoiceToTextWindows" / "models" / FULL_PERSIAN_MODEL


def selected_model(language, compact=False):
    if language == "fa-IR" and not compact and (full_model_dir() / "graph" / "HCLG.fst").is_file():
        return str(full_model_dir())
    return LIVE_MODELS[language]


@lru_cache(maxsize=2)
def load_model(name):
    import vosk
    vosk.SetLogLevel(-1)
    path = Path(__file__).resolve().parents[2] / "assets" / "models" / name
    return vosk.Model(str(path))


class LiveDecoder:
    def __init__(self, language, on_preview, on_words, compact=False, on_endpoint=None):
        from vosk import KaldiRecognizer
        self.rec = KaldiRecognizer(load_model(selected_model(language, compact)), 16000)
        self.rec.SetWords(True)
        self.on_preview = on_preview
        self.on_words = on_words
        self.end = -1
        self.on_endpoint = on_endpoint
        self.committed = []
        self.draft = ""

    def _emit(self, words, final):
        remaining = [w for w in words if (w["start"] + w["end"]) / 2 > self.end]
        # Hold possible multi-word commands and Persian prefixes until resolved.
        prefixes = {"علامت","سه","دو","برو","خط","سطر","پرانتز","گیومه","می","نمی",
                    "question","exclamation","full","new","open","close","dot"}
        if not final:
            while remaining and remaining[-1]["word"] in prefixes:
                remaining.pop()
        if remaining:
            words = [w["word"] for w in remaining]
            self.committed.extend(words)
            self.on_words(" ".join(words))
            self.end = remaining[-1]["end"]

    def feed(self, pcm):
        if self.rec.AcceptWaveform(pcm):
            self._final(self.rec.Result())
            return True
        else:
            self.rec.SetPartialWords(False)
            draft = json.loads(self.rec.PartialResult()).get("partial", "")
            if draft != self.draft:
                self.on_preview(draft)
                self.draft = draft
            self.rec.SetPartialWords(True)
            self._emit(json.loads(self.rec.PartialResult()).get("partial_result", []), False)

    def _final(self, result):
        final = json.loads(result)
        if final.get("result"):
            self._emit(final["result"], True)
        else:
            words = final.get("text", "").split()
            if words[:len(self.committed)] == self.committed and len(words) > len(self.committed):
                self.on_words(" ".join(words[len(self.committed):]))
        self.committed.clear()
        self.end = -1
        self.draft = ""
        self.on_preview("")
        if self.on_endpoint:
            self.on_endpoint()

    def finish(self):
        self._final(self.rec.FinalResult())


class LiveAudioRecorder(StreamingAudioRecorder):
    def __init__(self, language, on_preview, on_words, compact=False, on_endpoint=None, **callbacks):
        super().__init__(on_chunk=None, **callbacks)
        self.on_endpoint = on_endpoint
        self.next_language = None
        self.language = language
        self.compact = compact
        self.on_preview = on_preview
        self.on_words = on_words

    def _capture(self, stream, silence_timeout, auto_stop, chunk_seconds, complete=False):
        import audioop
        blocks = queue.Queue(maxsize=750)  # Up to one minute during a cold model load.
        done = threading.Event()
        errors = []

        def decode():
            try:
                decoder = LiveDecoder(
                    self.language, self.on_preview,
                    lambda text: self.on_words(text, self._on_phrase_start()), self.compact, self.on_endpoint,
                )
                while not self._cancel.is_set():
                    try:
                        pcm = blocks.get(timeout=0.05)
                    except queue.Empty:
                        if done.is_set() and blocks.empty():
                            break
                        continue
                    if decoder.feed(pcm):
                        next_language = self.next_language() if self.next_language else self.language
                        if next_language in LIVE_MODELS and next_language != self.language:
                            self.language = next_language
                            decoder = LiveDecoder(self.language, self.on_preview,
                                                  lambda text: self.on_words(text, self._on_phrase_start()),
                                                  self.compact, self.on_endpoint)
                if not self._cancel.is_set():
                    decoder.finish()
            except Exception:
                errors.append(tr('Live recognizer unavailable. Check the language model.'))
                self._stop.set()

        thread = threading.Thread(target=decode, name="LiveDecoder", daemon=True)
        thread.start()
        rate = int(stream.samplerate)
        size = round(rate * 0.08)
        resampler = None
        quiet = 0
        spoke = False
        noise = 18.0
        try:
            while not self._stop.is_set():
                data, overflow = stream.read(size)
                if overflow:
                    errors.append(tr('Some microphone input was lost.'))
                    break
                samples = np.frombuffer(data, dtype="<i2")
                if stream.channels > 1:
                    samples = samples.reshape(-1, stream.channels).mean(axis=1).astype("<i2")
                rms = float(samples.std())
                self._on_level(min(1.0, max(0.0, (rms-noise)/1500)))
                if rms > max(22, noise * 1.8 + 14):
                    spoke = True
                    quiet = 0
                else:
                    quiet += size
                    noise = 0.98 * noise + 0.02 * rms
                pcm, resampler = audioop.ratecv(samples.tobytes(), 2, 1, rate, 16000, resampler)
                try:
                    blocks.put_nowait(pcm)
                except queue.Full:
                    errors.append(tr('Audio processing fell behind recording.'))
                    break
                if auto_stop and quiet / rate >= (silence_timeout if spoke else 8.0):
                    break
        finally:
            done.set()
            thread.join()
        if errors:
            from .audio_meter import RecorderError
            raise RecorderError(errors[0])
