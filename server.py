#!/usr/bin/env python3
"""
Studio Voice — 100% offline local neural TTS server on 127.0.0.1:7470.
EXECUTION_LOCALITY: ON_DEVICE · LEFT_MACHINE: FALSE

Audio polish:
  - Keeps PiperVoice loaded warm in memory (zero per-sentence reload lag)
  - Smooth prosody tuning (noise_scale=0.55, noise_w_scale=0.70)
  - 12ms/18ms anti-click fades, gentle volume leveling, natural breath spacing
  - Technical text normalizer (em-dashes, abbreviations, snake_case, emojis)
"""
import array
import glob
import inspect
import json
import os
import queue
import re
import shlex
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import wave
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

VERSION = "1.1.0"
HOST = "127.0.0.1"
PORT = int(os.environ.get("STUDIO_VOICE_PORT", "7470"))
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
VOICES_DIR = os.path.join(BASE_DIR, "voices")
PIPER_BIN = os.path.join(BASE_DIR, ".venv", "bin", "piper")

# Prosody tuning for smoother, warmer neural speech
NOISE_SCALE = 0.55
NOISE_W_SCALE = 0.70
BASE_LENGTH_SCALE = 1.03

lock = threading.Lock()
model_lock = threading.Lock()
loaded_models = {}
current_gen = 0
current_proc = None
is_playing = False
is_paused = False
preferred_voice = None
preferred_speed = 1.0
_cli_flags = None

try:
    from piper.voice import PiperVoice  # type: ignore
except Exception:
    PiperVoice = None

try:
    from piper.config import SynthesisConfig  # type: ignore
except Exception:
    try:
        from piper import SynthesisConfig  # type: ignore
    except Exception:
        SynthesisConfig = None


def list_piper_voices():
    if not os.path.exists(PIPER_BIN) and PiperVoice is None:
        return []
    files = sorted(glob.glob(os.path.join(VOICES_DIR, "*.onnx")))
    return [os.path.basename(f)[:-5] for f in files]


def resolve_piper_model(requested=None):
    voices = list_piper_voices()
    if not voices:
        return None
    target = requested or preferred_voice
    if target and target in voices:
        return os.path.join(VOICES_DIR, f"{target}.onnx")
    for v in voices:
        if "ryan" in v.lower():
            return os.path.join(VOICES_DIR, f"{v}.onnx")
    return os.path.join(VOICES_DIR, f"{voices[0]}.onnx")


def get_warm_piper_voice(model_path: str):
    if PiperVoice is None:
        return None
    with model_lock:
        if model_path not in loaded_models:
            loaded_models[model_path] = PiperVoice.load(model_path)
        return loaded_models[model_path]


def detect_cli_flags():
    global _cli_flags
    if _cli_flags is not None:
        return _cli_flags
    flags = {"length": "", "noise": "", "noise_w": ""}
    if os.path.exists(PIPER_BIN):
        try:
            out = subprocess.run(
                [PIPER_BIN, "--help"],
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                timeout=5,
            ).stdout
            for key, hyphen, under in (
                ("length", "--length-scale", "--length_scale"),
                ("noise", "--noise-scale", "--noise_scale"),
                ("noise_w", "--noise-w-scale", "--noise_w"),
            ):
                if hyphen in out:
                    flags[key] = hyphen
                elif under in out:
                    flags[key] = under
        except Exception:
            pass
    _cli_flags = flags
    return flags


def find_audio_player():
    for cmd in ("afplay", "paplay", "aplay"):
        path = shutil.which(cmd)
        if path:
            return path
    return None


def active_engine():
    if os.environ.get("VOICE_CMD"):
        return "custom:" + os.environ["VOICE_CMD"].split()[0]
    model = resolve_piper_model()
    if model:
        mode = "warm" if PiperVoice is not None else "cli"
        return f"piper-{mode}:" + os.path.basename(model)[:-5]
    return "macos-say-fallback"


def clean_for_speech(text: str) -> str:
    # Remove fenced code blocks
    text = re.sub(r"\x60{3}[\s\S]*?\x60{3}", " ", text)
    # Replace URLs and loopback addresses cleanly
    text = re.sub(r"https?://127\.0\.0\.1:\d+\S*", "local server", text)
    text = re.sub(r"https?://\S+", " ", text)
    text = re.sub(r"\b127\.0\.0\.1(?::\d+)?\b", "localhost", text)
    # Remove emojis & variation selectors so speech never glitches
    text = re.sub(r"[\U0001F300-\U0001FAFF\u2600-\u27BF\uFE00-\uFE0F\u200D]", " ", text)
    # Natural spoken pauses for dashes and separators
    text = re.sub(r"\s*[—–]\s*", ", ", text)
    text = re.sub(r"\s*[·•|]\s*", ", ", text)
    # Expand common abbreviations
    text = re.sub(r"\be\.g\.", "for example", text, flags=re.IGNORECASE)
    text = re.sub(r"\bi\.e\.", "that is", text, flags=re.IGNORECASE)
    text = re.sub(r"\betc\.", "and so on", text, flags=re.IGNORECASE)
    text = re.sub(r"\bvs\.", "versus", text, flags=re.IGNORECASE)
    # Turn SNAKE_CASE into natural spoken words
    text = re.sub(
        r"\b[A-Z]{2,}_[A-Z0-9_]+\b",
        lambda m: m.group(0).replace("_", " ").lower(),
        text,
    )
    # Strip leftover markdown noise
    text = re.sub(r"[\x60*_#>~]+", " ", text)
    # Collapse duplicate punctuation and whitespace
    text = re.sub(r",\s*,+", ", ", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text


def chunk_sentences(text: str, max_len: int = 240):
    if not text or not text.strip():
        return []
    sentences = re.split(r"(?<=[.!?])\s+", text.strip())
    chunks, buf = [], ""
    for s in sentences:
        s = s.strip()
        if not s:
            continue
        if len(buf) + len(s) + 1 <= max_len:
            buf = f"{buf} {s}".strip()
        else:
            if buf:
                chunks.append(buf)
            if len(s) <= max_len:
                buf = s
            else:
                words = s.split(" ")
                part = ""
                for w in words:
                    if len(part) + len(w) + 1 <= max_len:
                        part = f"{part} {w}".strip()
                    else:
                        if part:
                            chunks.append(part)
                        part = w
                buf = part
    if buf:
        chunks.append(buf)
    return chunks


def apply_studio_polish(wav_path: str, silence_sec: float = 0.14):
    """Apply soft volume leveling, 12ms/18ms anti-click fades, and clean breath spacing."""
    try:
        with wave.open(wav_path, "rb") as rf:
            params = rf.getparams()
            if params.sampwidth != 2 or params.nchannels != 1:
                return
            raw = rf.readframes(params.nframes)
        if not raw:
            return
        samples = array.array("h")
        samples.frombytes(raw)
        n = len(samples)
        if n == 0:
            return

        # Gentle peak normalization to -1.5 dBFS (consistent across voices)
        peak = max(abs(x) for x in samples)
        if peak > 0:
            gain = min(1.8, 27500.0 / peak)
            if abs(gain - 1.0) > 0.03:
                for i in range(n):
                    val = int(samples[i] * gain)
                    if val > 32767:
                        val = 32767
                    elif val < -32768:
                        val = -32768
                    samples[i] = val

        # Smooth fade-in (12ms) and fade-out (18ms) to eliminate clicks/pops
        sr = params.framerate
        fade_in = min(n // 4, int(sr * 0.012))
        fade_out = min(n // 4, int(sr * 0.018))
        for i in range(fade_in):
            samples[i] = int(samples[i] * (i / float(fade_in)))
        for i in range(fade_out):
            idx = n - 1 - i
            samples[idx] = int(samples[idx] * (i / float(fade_out)))

        # Natural breath silence between sentence chunks
        pad = int(sr * silence_sec)
        if pad > 0:
            samples.extend([0] * pad)

        with wave.open(wav_path, "wb") as wf:
            wf.setnchannels(params.nchannels)
            wf.setsampwidth(params.sampwidth)
            wf.setframerate(params.framerate)
            wf.writeframes(samples.tobytes())
    except Exception:
        pass


def build_syn_config(length_scale: float):
    if SynthesisConfig is None:
        return None
    try:
        sig = inspect.signature(SynthesisConfig)
        kwargs = {}
        if "length_scale" in sig.parameters:
            kwargs["length_scale"] = length_scale
        if "noise_scale" in sig.parameters:
            kwargs["noise_scale"] = NOISE_SCALE
        if "noise_w_scale" in sig.parameters:
            kwargs["noise_w_scale"] = NOISE_W_SCALE
        elif "noise_w" in sig.parameters:
            kwargs["noise_w"] = NOISE_W_SCALE
        return SynthesisConfig(**kwargs)
    except Exception:
        return None


def synth_piper_wav(chunk: str, model_path: str, speed: float):
    fd, wav_path = tempfile.mkstemp(suffix=".wav", prefix="studio-voice-")
    os.close(fd)
    length_scale = max(0.55, min(1.8, BASE_LENGTH_SCALE / speed))

    # Fast warm in-memory path
    voice_obj = get_warm_piper_voice(model_path)
    if voice_obj is not None and hasattr(voice_obj, "synthesize_wav"):
        try:
            syn_cfg = build_syn_config(length_scale)
            sig = inspect.signature(voice_obj.synthesize_wav)
            with wave.open(wav_path, "wb") as wf:
                if syn_cfg is not None and "syn_config" in sig.parameters:
                    voice_obj.synthesize_wav(chunk, wf, syn_config=syn_cfg)
                else:
                    voice_obj.synthesize_wav(chunk, wf)
            if os.path.getsize(wav_path) > 44:
                apply_studio_polish(wav_path)
                return wav_path
        except Exception:
            pass

    # Fallback to Piper CLI with smooth prosody flags
    flags = detect_cli_flags()
    cmd = [PIPER_BIN, "--model", model_path, "--output_file", wav_path]
    if flags["length"]:
        cmd.extend([flags["length"], f"{length_scale:.3f}"])
    if flags["noise"]:
        cmd.extend([flags["noise"], f"{NOISE_SCALE:.3f}"])
    if flags["noise_w"]:
        cmd.extend([flags["noise_w"], f"{NOISE_W_SCALE:.3f}"])

    synth = subprocess.run(
        cmd,
        input=chunk.encode("utf-8"),
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    if synth.returncode != 0:
        try:
            os.remove(wav_path)
        except OSError:
            pass
        return None
    apply_studio_polish(wav_path)
    return wav_path


def stop_audio():
    global current_gen, current_proc, is_playing, is_paused
    with lock:
        current_gen += 1
        proc = current_proc
        current_proc = None
        is_playing = False
        is_paused = False
    if proc and proc.poll() is None:
        try:
            os.kill(proc.pid, signal.SIGCONT)
        except Exception:
            pass
        try:
            proc.terminate()
            proc.wait(timeout=1)
        except Exception:
            try:
                proc.kill()
            except Exception:
                pass


def toggle_pause():
    global is_paused
    with lock:
        proc = current_proc
        if not proc or proc.poll() is not None:
            is_paused = False
            return False
        next_paused = not is_paused
        try:
            os.kill(proc.pid, signal.SIGSTOP if next_paused else signal.SIGCONT)
            is_paused = next_paused
        except Exception:
            pass
        return is_paused


def play_wav_file(wav_path: str, player: str, my_gen: int):
    global current_proc
    try:
        with lock:
            if current_gen != my_gen:
                return
            proc = subprocess.Popen([player, wav_path])
            current_proc = proc
        proc.wait()
    finally:
        try:
            os.remove(wav_path)
        except OSError:
            pass


def speak_worker_piper(chunks, model: str, speed: float, my_gen: int):
    global is_playing, current_proc
    player = find_audio_player()
    if not player:
        return
    audio_q: "queue.Queue[str | None]" = queue.Queue(maxsize=4)

    def producer():
        try:
            for chunk in chunks:
                with lock:
                    if current_gen != my_gen:
                        return
                wav_path = synth_piper_wav(chunk, model, speed)
                if not wav_path:
                    continue
                with lock:
                    if current_gen != my_gen:
                        try:
                            os.remove(wav_path)
                        except OSError:
                            pass
                        return
                audio_q.put(wav_path)
        finally:
            audio_q.put(None)

    threading.Thread(target=producer, daemon=True).start()

    try:
        while True:
            wav_path = audio_q.get()
            if wav_path is None:
                break
            with lock:
                if current_gen != my_gen:
                    try:
                        os.remove(wav_path)
                    except OSError:
                        pass
                    continue
            play_wav_file(wav_path, player, my_gen)
    finally:
        while not audio_q.empty():
            leftover = audio_q.get_nowait()
            if leftover:
                try:
                    os.remove(leftover)
                except OSError:
                    pass
        with lock:
            if current_gen == my_gen:
                is_playing = False
                current_proc = None


def speak_worker_fallback(chunks, custom_cmd, my_gen: int):
    global current_proc, is_playing
    say_bin = shutil.which("say")
    try:
        for chunk in chunks:
            with lock:
                if current_gen != my_gen:
                    return
                if custom_cmd:
                    proc = subprocess.Popen(shlex.split(custom_cmd), stdin=subprocess.PIPE)
                elif say_bin:
                    proc = subprocess.Popen([say_bin, chunk])
                else:
                    return
                current_proc = proc
            if custom_cmd:
                proc.communicate(input=chunk.encode("utf-8"))
            else:
                proc.wait()
    finally:
        with lock:
            if current_gen == my_gen:
                is_playing = False
                current_proc = None


def start_speaking(text: str, voice=None, speed=None):
    global is_playing, preferred_voice, preferred_speed
    cleaned = clean_for_speech(text)
    if not cleaned:
        return
    if voice:
        preferred_voice = voice
    if speed is not None:
        preferred_speed = max(0.75, min(1.5, float(speed)))
    chunks = chunk_sentences(cleaned)
    if not chunks:
        return

    stop_audio()
    with lock:
        my_gen = current_gen
        is_playing = True
        use_speed = preferred_speed

    custom_cmd = os.environ.get("VOICE_CMD")
    model = None if custom_cmd else resolve_piper_model(voice)
    if model:
        t = threading.Thread(
            target=speak_worker_piper, args=(chunks, model, use_speed, my_gen), daemon=True
        )
    else:
        t = threading.Thread(
            target=speak_worker_fallback, args=(chunks, custom_cmd, my_gen), daemon=True
        )
    t.start()


class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        pass

    def _send(self, code: int, payload: dict):
        body = json.dumps(payload).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path == "/health":
            with lock:
                playing, paused = is_playing, is_paused
                speed = preferred_speed
            model = resolve_piper_model()
            current_voice = os.path.basename(model)[:-5] if model else ""
            self._send(
                200,
                {
                    "ok": True,
                    "version": VERSION,
                    "engine": active_engine(),
                    "voice": current_voice,
                    "voices": list_piper_voices(),
                    "speed": speed,
                    "playing": playing,
                    "paused": paused,
                    "locality": "ON_DEVICE",
                    "left_machine": False,
                },
            )
        elif self.path == "/voices":
            model = resolve_piper_model()
            current_voice = os.path.basename(model)[:-5] if model else ""
            self._send(
                200,
                {
                    "ok": True,
                    "voice": current_voice,
                    "voices": list_piper_voices(),
                    "speed": preferred_speed,
                },
            )
        else:
            self._send(404, {"ok": False})

    def do_POST(self):
        if self.path == "/stop":
            stop_audio()
            self._send(200, {"ok": True, "playing": False, "paused": False})
            return
        if self.path == "/pause":
            paused = toggle_pause()
            self._send(200, {"ok": True, "paused": paused})
            return
        if self.path == "/speak":
            length = int(self.headers.get("Content-Length", "0"))
            raw = self.rfile.read(length) if length > 0 else b"{}"
            try:
                data = json.loads(raw.decode("utf-8"))
            except Exception:
                self._send(400, {"ok": False, "error": "invalid json"})
                return
            text = str(data.get("text", "")).strip()
            voice = data.get("voice")
            speed = data.get("speed")
            start_speaking(text, voice=voice, speed=speed)
            self._send(200, {"ok": True, "engine": active_engine()})
            return
        self._send(404, {"ok": False})


def _handle_exit(_signum, _frame):
    stop_audio()
    sys.exit(0)


if __name__ == "__main__":
    signal.signal(signal.SIGINT, _handle_exit)
    signal.signal(signal.SIGTERM, _handle_exit)
    # Pre-warm the default Piper voice model on startup for instant first sentence
    default_model = resolve_piper_model()
    if default_model and PiperVoice is not None:
        try:
            get_warm_piper_voice(default_model)
        except Exception:
            pass
    print(
        f"Studio Voice v{VERSION} listening on http://{HOST}:{PORT} "
        f"(engine: {active_engine()}, voices: {list_piper_voices()})",
        flush=True,
    )
    ThreadingHTTPServer((HOST, PORT), Handler).serve_forever()
