"""Optional push-to-talk speech-to-text (Gemini Live or REST STT) and built-in Windows SAPI TTS."""
import io, logging, os, queue, subprocess, threading, wave
import requests
import gemini_live

SAMPLE_RATE = 16000
MAX_SECONDS = 20

try:
    import sounddevice as sd
except ImportError:
    sd = None

def stt_config(env=None):
    env = env if env is not None else os.environ
    key = (env.get("STT_API_KEY") or "").strip()
    if not key and (env.get("PROVIDER") or "anthropic") == "openai":
        key = (env.get("API_KEY") or "").strip()
    base = (env.get("STT_BASE_URL") or env.get("BASE_URL") or "https://api.openai.com/v1").rstrip("/")
    model = (env.get("STT_MODEL") or "whisper-1").strip()
    return base, key, model

def voice_backend(env=None):
    """GEMINI_API_KEY selects Gemini Live; otherwise use REST STT."""
    return "gemini-live" if gemini_live.config(env)[0] else "stt"

def available(env=None):
    if sd is None:
        return False, "Install sounddevice to enable voice input (pip install sounddevice)."
    if voice_backend(env) == "gemini-live":
        return gemini_live.available(env)
    _, key, _ = stt_config(env)
    if not key:
        return False, "Set STT_API_KEY (or GEMINI_API_KEY) in .env for voice input."
    return True, ""

def pcm16_wav(frames, rate=SAMPLE_RATE):
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(rate)
        wf.writeframes(frames)
    return buf.getvalue()

def transcribe(wav_bytes, env=None):
    base, key, model = stt_config(env)
    if not key:
        raise ValueError("Missing STT_API_KEY")
    r = requests.post(
        f"{base}/audio/transcriptions",
        headers={"Authorization": f"Bearer {key}"},
        data={"model": model},
        files={"file": ("speech.wav", wav_bytes, "audio/wav")},
        timeout=45,
    )
    r.raise_for_status()
    return str(r.json().get("text", "")).strip()

class Recorder:
    """Toggle-based microphone recorder that stays off the UI thread."""
    def __init__(self):
        self._stop = threading.Event()
        self.active = False
        self._thread = None

    def start(self, on_text, on_status):
        ok, reason = available()
        if not ok:
            on_status(reason)
            return False
        if self.active:
            return False
        self._stop.clear()
        self.active = True
        if voice_backend() == "gemini-live":
            on_status("Listening (Gemini Live)... press mic again or pause to send.")
            work = lambda: self._work_gemini(on_text, on_status)
        else:
            on_status("Listening... press mic again or wait to send.")
            work = lambda: self._work_stt(on_text, on_status)
        self._thread = threading.Thread(target=work, daemon=True)
        self._thread.start()
        return True

    def _work_stt(self, on_text, on_status):
        chunks = []
        try:
            def cb(indata, frames, time_info, status):
                chunks.append(bytes(indata))
            with sd.RawInputStream(samplerate=SAMPLE_RATE, channels=1, dtype="int16", callback=cb):
                self._stop.wait(MAX_SECONDS)
        except Exception as e:
            self.active = False
            on_status(f"Mic error: {e}")
            return
        self.active = False
        if not chunks:
            on_status("No audio captured.")
            return
        on_status("Transcribing...")
        try:
            text = transcribe(pcm16_wav(b"".join(chunks)))
        except Exception as e:
            on_status(f"Voice error: {e}")
            return
        if text:
            on_text(text)
        else:
            on_status("Didn't catch any speech.")

    def _work_gemini(self, on_text, on_status):
        audio_q = queue.Queue()
        def cb(indata, frames, time_info, status):
            audio_q.put(bytes(indata))
        key, model = gemini_live.config()
        session = gemini_live.LiveSession(key, model)
        stream, text = None, ""
        try:
            stream = sd.RawInputStream(samplerate=gemini_live.INPUT_RATE, channels=1, dtype="int16", callback=cb)
            stream.start()
            session.connect()
            text = gemini_live.collect_transcript(session, audio_q, self._stop, max_seconds=MAX_SECONDS)
        except Exception as e:
            self.active = False
            on_status(f"Gemini Live error: {e}")
            return
        finally:
            session.close()
            if stream is not None:
                try:
                    stream.stop()
                    stream.close()
                except Exception:
                    pass
        self.active = False
        if text:
            on_text(text)
        else:
            on_status("Didn't catch any speech.")

    def stop(self):
        self._stop.set()

_TTS_SCRIPT = (
    "Add-Type -AssemblyName System.Speech; "
    "$t = [Console]::In.ReadToEnd(); "
    "if ($t.Trim()) { $s = New-Object System.Speech.Synthesis.SpeechSynthesizer; $s.Speak($t) }"
)

def speak(text):
    """Speak short text via built-in Windows SAPI without interpolating untrusted strings."""
    cleaned = str(text or "").strip()[:240]
    if not cleaned:
        return
    def run():
        try:
            flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
            subprocess.run(
                ["powershell", "-NoProfile", "-NonInteractive", "-Command", _TTS_SCRIPT],
                input=cleaned, text=True, timeout=20,
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                creationflags=flags,
            )
        except Exception as e:
            logging.debug("TTS skipped: %s", e)
    threading.Thread(target=run, daemon=True).start()
