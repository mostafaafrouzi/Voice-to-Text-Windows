"""Local incremental dictation with Vosk's word-aligned stable prefix."""
import json
import os
import queue
import threading
from functools import lru_cache
from pathlib import Path

import numpy as np

from ..i18n import tr
from .audio_meter import RecorderError, StreamingAudioRecorder
from .text_cleaner import AMBIGUOUS_COMMANDS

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


_model_lock = threading.Lock()


def load_model(name):
    # A new recording can start while a cancelled one is still loading the same model.
    with _model_lock:
        return _load_model(name)


@lru_cache(maxsize=2)
def _load_model(name):
    import vosk
    vosk.SetLogLevel(-1)
    path = Path(__file__).resolve().parents[2] / "assets" / "models" / name
    return vosk.Model(str(path))


# Trailing words held until the next word or the end of the phrase settles their meaning.
COMMAND_PREFIXES = AMBIGUOUS_COMMANDS | {
    "علامت", "سه", "دو", "برو", "خط", "سطر", "پرانتز", "گیومه", "می", "نمی",
    "question", "exclamation", "full", "new", "open", "close", "dot",
}


class LiveDecoder:
    def __init__(self, language, on_preview, on_words, compact=False, on_endpoint=None):
        from vosk import KaldiRecognizer
        self.rec = KaldiRecognizer(load_model(selected_model(language, compact)), 16000)
        self.rec.SetWords(True)
        self.on_preview = on_preview
        self.on_words = on_words
        self.on_endpoint = on_endpoint
        self.committed = []
        self.end = -1
        self.draft = ""
        self.persian = language == "fa-IR"
        self.first_candidate = ""
        self.stable_samples = 0

    def _emit(self, words, final):
        tokens = [w["word"] for w in words]
        count = len(self.committed)
        if tokens[:count] == self.committed:
            # Partial results describe the entire phrase. Word times can move
            # as the decoder refines them, even when the words stay identical.
            start = count
        elif self.committed[:len(tokens)] == tokens:
            return
        elif self.end >= 0:
            # A revision earlier in the phrase can shift the token index.
            # Match the last written word by its overlap with the old boundary.
            start = 0
            for i, word in enumerate(words):
                if word["start"] >= self.end:
                    break
                if word["word"] == self.committed[-1] or (word["start"] + word["end"]) / 2 <= self.end:
                    start = i + 1
        else:
            # A first word emitted from a stable preview has no timestamp yet.
            start = count
        if start and start <= len(words):
            self.end = max(self.end, words[start - 1]["end"])
        remaining = words[start:]
        if not final:
            if self.persian and remaining and remaining[-1].get("conf", 1) < 0.8:
                remaining.pop()
            while remaining and remaining[-1]["word"] in COMMAND_PREFIXES:
                remaining.pop()
        if remaining:
            emitted = [w["word"] for w in remaining]
            self.committed.extend(emitted)
            self.on_words(" ".join(emitted))
            self.end = remaining[-1]["end"]

    def _early_first_word(self, draft, samples):
        # Wait for following speech and agreement over 480 ms of input audio.
        # Silence, an isolated command prefix, or a revision resets the wait.
        tokens = draft.split()
        candidate = tokens[0] if len(tokens) > 1 else ""
        if candidate != self.first_candidate:
            self.first_candidate = candidate
            self.stable_samples = 0
        elif candidate and candidate not in COMMAND_PREFIXES:
            self.stable_samples += samples
            if self.stable_samples >= 7680:
                self.committed.append(candidate)
                self.on_words(candidate)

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
            if self.persian and not self.committed:
                self._early_first_word(draft, len(pcm) // 2)

    def _final(self, result):
        final = json.loads(result)
        if final.get("result"):
            self._emit(final["result"], True)
        else:
            words = final.get("text", "").split()
            if len(words) > len(self.committed):
                self.on_words(" ".join(words[len(self.committed):]))
        self.first_candidate = ""
        self.stable_samples = 0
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
        lost_input = False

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
                lost_input |= overflow  # Keep recording and warn once at the end.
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
            # A cancelled decoder discards its work; do not hold the microphone for a model load.
            if not self._cancel.is_set():
                thread.join()
        if lost_input:
            errors.append(tr('Some microphone input was lost.'))
        if errors:
            raise RecorderError(errors[0])
