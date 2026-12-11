import array
import math
import os

import pygame

_ROOT = os.path.dirname(os.path.abspath(__file__))
_sounds: dict[str, pygame.mixer.Sound] = {}

# Options blips. Short, quiet, and a little square so they read as arcade UI.
# Peak is a fraction of full scale, so even at SFX 100% they stay soft.
UI_TAP = {"freq": 840.0, "seconds": 0.042, "square": 0.22, "peak": 0.13, "overtone": 0.0}
UI_CONFIRM = {"freq": 1240.0, "seconds": 0.056, "square": 0.10, "peak": 0.15, "overtone": 0.28}


def asset_path(*parts: str) -> str:
    """Path to a file shipped next to the game, independent of the working directory."""
    return os.path.join(_ROOT, *parts)


def init() -> None:
    """Load the short effects. A missing mixer (common on a headless run) leaves the game silent."""
    _sounds.clear()
    if pygame.mixer.get_init() is None:
        try:
            pygame.mixer.init(44100, -16, 2, 512)
        except pygame.error:
            return

    for name, filename in (
        ("laser", "Laser.wav"),
        ("explosion", "Ship.wav"),
        ("asteroid", "Asteroid.wav"),
    ):
        path = asset_path("assets", "sounds", filename)
        try:
            _sounds[name] = pygame.mixer.Sound(path)
        except (pygame.error, FileNotFoundError, OSError):
            continue
    _load_ui_blips()


def synthesize_blip(freq, seconds, square_mix, peak, overtone=0.0, sample_rate=44100):
    """Stereo 16-bit blip. Sine plus a little square, with a fast decay.

    Returns the raw mixer buffer and the length in seconds. No numpy, so the
    Android build does not need an extra package.
    """
    frames = max(1, int(sample_rate * seconds))
    samples = array.array("h")
    for i in range(frames):
        t = i / sample_rate
        attack = min(1.0, t / 0.0015)
        release = 1.0 if seconds <= 0.003 else min(1.0, (seconds - t) / 0.003)
        envelope = attack * math.exp(-t / 0.012) * max(0.0, release)
        sine = math.sin(2.0 * math.pi * freq * t)
        square = 1.0 if sine >= 0.0 else -1.0
        wave = (1.0 - square_mix) * sine + square_mix * square
        if overtone:
            wave = (wave + overtone * math.sin(2.0 * math.pi * freq * 1.5 * t)) / (1.0 + overtone)
        sample = int(max(-32767, min(32767, wave * envelope * peak * 32767)))
        samples.append(sample)
        samples.append(sample)
    return samples.tobytes(), frames / sample_rate


def _load_ui_blips():
    rate, fmt, channels = pygame.mixer.get_init()
    if fmt != -16 or channels != 2 or rate <= 0:
        return
    for name, spec in (("ui_tap", UI_TAP), ("ui_confirm", UI_CONFIRM)):
        raw, _length = synthesize_blip(
            spec["freq"], spec["seconds"], spec["square"], spec["peak"], spec["overtone"], rate
        )
        try:
            _sounds[name] = pygame.mixer.Sound(buffer=raw)
        except (pygame.error, TypeError, ValueError):
            continue


def play(name: str) -> None:
    sound = _sounds.get(name)
    if sound is not None:
        sound.play()


def set_output(volume: float, muted: bool) -> None:
    """There is no music track, so this is the sound-effect level."""
    level = 0.0 if muted else max(0.0, min(1.0, float(volume)))
    for sound in _sounds.values():
        sound.set_volume(level)
