"""Short sounds generated in this app (no third-party recordings).

See backend/assets/sfx/LICENSE.md. Files are written on first use into
backend/assets/sfx/ so start.bat does not need an extra install step.
numpy is already installed with the transcription stack.
"""
import math
import struct
import wave
from pathlib import Path
from typing import Dict, List

ASSETS_DIR = Path(__file__).resolve().parent.parent / "assets" / "sfx"
SAMPLE_RATE = 44100

CATALOG = (
    ("punch", "Punch"),
    ("bell", "Bell"),
    ("cash", "Cash"),
    ("whoosh", "Whoosh"),
    ("notification", "Notifikasi"),
    ("pop", "Pop"),
    ("soft_pad", "Musik pelan"),
)


def _env(n: int, attack: float, release: float) -> List[float]:
    out = []
    for i in range(n):
        t = i / SAMPLE_RATE
        a = min(1.0, t / attack) if attack > 0 else 1.0
        r = min(1.0, (n - 1 - i) / SAMPLE_RATE / release) if release > 0 else 1.0
        out.append(max(0.0, min(a, r)))
    return out


def _tone(freq: float, seconds: float, volume: float = 0.4, attack: float = 0.01, release: float = 0.2) -> List[float]:
    n = int(SAMPLE_RATE * seconds)
    env = _env(n, attack, release)
    return [math.sin(2 * math.pi * freq * (i / SAMPLE_RATE)) * volume * env[i] for i in range(n)]


def _mix(tracks: List[List[float]]) -> List[float]:
    length = max(len(t) for t in tracks)
    out = [0.0] * length
    for track in tracks:
        for i, sample in enumerate(track):
            out[i] += sample
    peak = max(1e-6, max(abs(s) for s in out))
    if peak > 0.98:
        out = [s * 0.98 / peak for s in out]
    return out


def _noise(seconds: float, volume: float = 0.35) -> List[float]:
    n = int(SAMPLE_RATE * seconds)
    env = _env(n, 0.005, seconds * 0.45)
    # Deterministic so the file does not change between runs.
    state = 214013
    samples = []
    for i in range(n):
        state = (state * 1103515245 + 12345) & 0x7FFFFFFF
        white = ((state / 0x7FFFFFFF) * 2.0 - 1.0)
        samples.append(white * volume * env[i])
    return samples


def _render(name: str) -> List[float]:
    if name == "punch":
        return _mix([_tone(140, 0.18, 0.7, 0.004, 0.08), _noise(0.12, 0.25)])
    if name == "bell":
        return _mix([_tone(880, 0.7, 0.35, 0.005, 0.45), _tone(1320, 0.55, 0.18, 0.005, 0.35)])
    if name == "cash":
        a = _tone(988, 0.22, 0.4, 0.005, 0.12)
        b = _tone(1318, 0.28, 0.35, 0.005, 0.16)
        gap = [0.0] * int(SAMPLE_RATE * 0.12)
        return _mix([a + gap + b])
    if name == "whoosh":
        n = int(SAMPLE_RATE * 0.45)
        noise = _noise(0.45, 0.5)
        out = []
        for i, sample in enumerate(noise):
            freq = 300 + 1800 * (i / n)
            wobble = 0.5 + 0.5 * math.sin(2 * math.pi * freq * (i / SAMPLE_RATE))
            out.append(sample * wobble)
        return out
    if name == "notification":
        blip = _tone(1175, 0.09, 0.35, 0.004, 0.04)
        gap = [0.0] * int(SAMPLE_RATE * 0.06)
        return blip + gap + blip + gap + _tone(1568, 0.16, 0.4, 0.004, 0.08)
    if name == "pop":
        return _tone(520, 0.08, 0.5, 0.002, 0.04)
    if name == "soft_pad":
        seconds = 8.0
        return _mix([
            _tone(220, seconds, 0.18, 0.4, 0.6),
            _tone(277, seconds, 0.12, 0.5, 0.6),
            _tone(330, seconds, 0.08, 0.5, 0.6),
        ])
    return _tone(440, 0.2, 0.3)


def _write_wav(path: Path, samples: List[float]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "w") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(SAMPLE_RATE)
        frames = b"".join(struct.pack("<h", int(max(-1.0, min(1.0, s)) * 32767)) for s in samples)
        handle.writeframes(frames)


def ensure_library() -> Path:
    ASSETS_DIR.mkdir(parents=True, exist_ok=True)
    for name, _label in CATALOG:
        target = ASSETS_DIR / f"{name}.wav"
        if not target.exists() or target.stat().st_size < 44:
            _write_wav(target, _render(name))
    return ASSETS_DIR


def list_sounds() -> List[Dict[str, str]]:
    folder = ensure_library()
    items = []
    for name, label in CATALOG:
        path = folder / f"{name}.wav"
        items.append({
            "id": name,
            "label": label,
            "path": str(path),
            "url": f"/api/sfx/{name}.wav",
            "kind": "music" if name == "soft_pad" else "sfx",
        })
    return items


def resolve_sound(sound_id: str) -> str:
    safe = "".join(ch for ch in (sound_id or "") if ch.isalnum() or ch in ("_", "-")).lower()
    if safe.endswith(".wav"):
        safe = safe[:-4]
    known = {name for name, _label in CATALOG}
    if safe not in known:
        raise FileNotFoundError(safe)
    ensure_library()
    path = ASSETS_DIR / f"{safe}.wav"
    if not path.exists():
        raise FileNotFoundError(safe)
    return str(path)


def auto_cues(duration: float) -> List[Dict[str, float]]:
    """A small, obvious placement. Not a highlight detector.

    Punch near the start, a whoosh around a third of the way through on longer
    clips, and a short notification near the end of clips longer than 10s.
    """
    dur = max(0.0, float(duration or 0.0))
    cues = [{"id": "punch", "time": 0.2}]
    if dur >= 6.0:
        cues.append({"id": "whoosh", "time": round(dur * 0.35, 1)})
    if dur >= 10.0:
        cues.append({"id": "notification", "time": round(max(0.4, dur - 1.5), 1)})
    return cues
