from app.i18n import tr
import concurrent.futures
import io
import json
import threading
import urllib.request
from dataclasses import dataclass, field

import speech_recognition as sr
from speech_recognition.recognizers.google import create_request_builder

from ..config import config
from .audio_meter import StreamingAudioRecorder
from .live import LIVE_MODELS, LiveAudioRecorder
from .injector import capture_target, inject_text
from .sounds import play_cancel_sound, play_start_sound, play_stop_sound
from .network import proxy_opener
from .text_cleaner import ZWNJ, clean_text, needs_half_space

REQUEST_TIMEOUT = 8
MAX_PENDING_CHUNKS = 12


class SpeechState:
    IDLE = "idle"
    LISTENING = "listening"
    TRANSCRIBING = "transcribing"
    SUCCESS = "success"
    ERROR = "error"


@dataclass
class DictationSession:
    settings: dict
    opener: urllib.request.OpenerDirector
    submitted: int = 0
    delivered: int = 0
    results: dict = field(default_factory=dict)
    futures: set = field(default_factory=set)
    parts: list = field(default_factory=list)
    last_target: tuple | None = None
    live_target: tuple | None = None
    live_pending: list = field(default_factory=list)
    capture_done: bool = False
    error: str = ""


class StreamingSpeechEngine:
    """Recognize complete phrases concurrently and deliver them in recording order."""

    def __init__(self, on_state_change=None, on_level_change=None, on_result=None):
        self.on_state_change = on_state_change
        self.on_level_change = on_level_change
        self.on_result = on_result
        self.on_preview = None
        self._state = SpeechState.IDLE
        self._lock = threading.RLock()
        self._executor = concurrent.futures.ThreadPoolExecutor(
            max_workers=3, thread_name_prefix="SpeechWorker"
        )
        self._session = None
        self._recorder = None
        self._closed = False
        self._latest_text = ""

    @property
    def state(self):
        return self._state

    @property
    def latest_text(self):
        return self._latest_text

    def _set_state(self, state, message=""):
        self._state = state
        if self.on_state_change:
            self.on_state_change(state, message)

    def start_listening(self):
        with self._lock:
            if self._closed or self._session is not None or self._recorder is not None:
                return
            settings = config.all()
            session = DictationSession(settings, proxy_opener(settings["proxy"]))
            self._session = session
            callbacks = dict(
                on_level=lambda level: self._level(level),
                on_phrase_start=capture_target,
                on_finished=lambda error: self._capture_finished(session, error),
            )
            if settings["recognition_mode"] in ("live", "live_fast") and settings["language"] in LIVE_MODELS:
                recorder = LiveAudioRecorder(
                    settings["language"], lambda text: self._preview(session, text),
                    lambda text, target: self._live_words(session, text, target),
                    compact=settings["recognition_mode"] == "live_fast",
                    on_endpoint=lambda: self._live_endpoint(session), **callbacks,
                )
                recorder.next_language = lambda: self._next_live_language(session)
            else:
                recorder = StreamingAudioRecorder(
                    on_chunk=lambda wav, target: self._queue(session, wav, target), **callbacks,
                )
            self._recorder = recorder
            self._set_state(SpeechState.LISTENING)
            play_start_sound()
            recorder.start(
                settings["microphone_index"],
                settings["microphone_name"],
                max(0.8, float(settings["silence_timeout"])),
                settings["auto_stop_on_silence"],
                max(0.8, min(8.0, float(settings["stream_chunk_secs"]))),
                settings["recognition_mode"] == "complete",
            )

    def _preview(self, session, text):
        with self._lock:
            if session is self._session and self.on_preview:
                self.on_preview(text)

    def _live_words(self, session, raw, target):
        with self._lock:
            if session is not self._session:
                return
            settings = session.settings
            cleaned = clean_text(raw, language=settings["language"],
                                 enable_punctuation=settings["enable_persian_punctuation"],
                                 enable_half_space=settings["enable_half_space"],
                                 persian_digits=settings["persian_digits"], capitalize=False,
                                 previous=(session.live_pending or session.parts or [""])[-1])
            if not cleaned:
                return
            if session.live_target is None:
                session.live_target = target
            if session.live_target is None and settings["injection_method"] not in ("clipboard", "clipboard_only"):
                pending = "".join(session.live_pending)
                session.live_pending.append(self._separator(session, pending, cleaned) + cleaned)
                pending = "".join(session.live_pending)
                self._latest_text = pending
                if self.on_result:
                    self.on_result(raw, cleaned)
                return
            for part in session.live_pending:
                part = part.lstrip(" " + ZWNJ)
                self._write(session, session.live_target, part, part)
            session.live_pending.clear()
            self._write(session, session.live_target, raw, cleaned)

    @property
    def recording_language(self):
        with self._lock:
            return self._session.settings["language"] if self._session else None

    def _next_live_language(self, session):
        with self._lock:
            desired = config.get("language")
            if session is self._session and desired in LIVE_MODELS:
                session.settings["language"] = desired
            return session.settings["language"]

    def _live_endpoint(self, session):
        with self._lock:
            session.live_target = None

    def _level(self, level):
        if self.on_level_change:
            self.on_level_change(level)

    def _queue(self, session, wav, target):
        with self._lock:
            if session is not self._session:
                return
            if session.submitted - session.delivered >= MAX_PENDING_CHUNKS:
                session.error = tr('Connection slow. Part of the audio was missed.')
                self.stop_and_finalize()
                return
            sequence = session.submitted
            session.submitted += 1
            future = self._executor.submit(self._recognize, session, wav)
            session.futures.add(future)
            future.add_done_callback(
                lambda completed: self._deliver(session, sequence, target, completed)
            )

    @staticmethod
    def _recognize(session, wav):
        settings = session.settings
        language = settings["language"]
        try:
            with sr.AudioFile(io.BytesIO(wav)) as source:
                audio = sr.Recognizer().record(source)
            request = create_request_builder(
                endpoint="https://www.google.com/speech-api/v2/recognize",
                key=None, language=language, filter_level=0,
            ).build(audio)
            with session.opener.open(request, timeout=REQUEST_TIMEOUT) as response:
                raw = StreamingSpeechEngine._parse_response(response)
            cleaned = clean_text(
                raw, language=language,
                enable_punctuation=settings["enable_persian_punctuation"],
                enable_half_space=settings["enable_half_space"],
                persian_digits=settings["persian_digits"],
                capitalize=False,
            )
            return raw, cleaned, ""
        except sr.UnknownValueError:
            return "", "", ""
        except (OSError, sr.RequestError):
            return "", "", tr('Could not reach the speech service.')
        except Exception:
            return "", "", tr('Could not process audio.')

    @staticmethod
    def _parse_response(response):
        transcripts = {}
        for line in response:
            if line.strip():
                block = json.loads(line)
                for index, segment in enumerate(block["result"], start=block.get("result_index", 0)):
                    alternatives = segment.get("alternative")
                    if alternatives and segment.get("final", True):
                        transcripts[index] = alternatives[0].get("transcript", "").strip()
        return " ".join(transcripts[index] for index in sorted(transcripts) if transcripts[index])

    def _deliver(self, session, sequence, target, future):
        with self._lock:
            if session is not self._session:
                return
            session.futures.discard(future)
            session.results[sequence] = (target, *future.result())
            while session.delivered in session.results:
                destination, raw, cleaned, error = session.results.pop(session.delivered)
                session.delivered += 1
                session.error = error or session.error
                if cleaned:
                    self._write(session, destination, raw, cleaned)
            self._finish_if_ready(session)

    @staticmethod
    def _separator(session, previous, cleaned):
        if not previous or previous.endswith(("\n", "(", "«")) or cleaned[0] in "\n.،,؟!?؛:;)]»":
            return ""
        settings = session.settings
        if settings["enable_half_space"] and settings["language"].startswith("fa") and needs_half_space(previous, cleaned):
            return ZWNJ
        return " "

    def _write(self, session, target, raw, cleaned):
        previous = session.parts[-1] if session.parts else ""
        if session.settings["language"].startswith("en") and (
            not previous or previous.endswith((".", "?", "!", "\n"))
        ):
            cleaned = cleaned[0].upper() + cleaned[1:]
        separator = self._separator(session, previous, cleaned)
        same_target = target == session.last_target
        session.last_target = target
        session.parts.append(separator + cleaned)
        self._latest_text = "".join(session.parts)
        try:
            method = session.settings["injection_method"]
            if method == "direct" and session.live_target is not None:
                method = "live_direct"
            result = inject_text((separator if same_target else "") + cleaned,
                                 target, method,
                                 self._latest_text)
            if not result:
                session.error = tr('Insertion failed. Copy the text from the tray menu.')
        except OSError:
            session.error = tr('Insertion failed. Copy the text from the tray menu.')
        if self.on_result:
            self.on_result(raw, cleaned)

    def _capture_finished(self, session, error):
        with self._lock:
            if session is not self._session:
                return  # A cancelled recorder may finish after a new one has started.
            self._recorder = None
            if session.live_pending:
                session.error = tr('No destination field. Copy the text from the tray menu.')
            session.capture_done = True
            session.error = error or session.error
            if session.delivered < session.submitted:
                self._set_state(SpeechState.TRANSCRIBING)
            self._finish_if_ready(session)

    def _finish_if_ready(self, session):
        if not session.capture_done or session.delivered != session.submitted:
            return
        self._session = None
        if session.error:
            play_cancel_sound()
            self._set_state(SpeechState.ERROR, session.error)
        elif session.parts:
            play_stop_sound()
            self._set_state(SpeechState.SUCCESS)
        else:
            self._set_state(SpeechState.IDLE, tr('No speech detected.'))

    def stop_and_finalize(self):
        with self._lock:
            if self._recorder is not None and self._state == SpeechState.LISTENING:
                self._set_state(SpeechState.TRANSCRIBING)
                self._recorder.stop()

    def cancel(self):
        with self._lock:
            session, self._session = self._session, None
            if self._recorder is not None:
                self._recorder.stop(discard=True)
                self._recorder = None
            if session:
                for future in tuple(session.futures):
                    future.cancel()
                play_cancel_sound()
            self._set_state(SpeechState.IDLE)

    def close(self):
        with self._lock:
            if not self._closed:
                self._closed = True
                self.cancel()
                self._executor.shutdown(wait=False, cancel_futures=True)

    def toggle(self):
        if self.state == SpeechState.LISTENING:
            self.stop_and_finalize()
        elif self.state in (SpeechState.IDLE, SpeechState.SUCCESS, SpeechState.ERROR):
            self.start_listening()


SpeechEngine = StreamingSpeechEngine
