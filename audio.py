import array
import math
import os
import random

import pygame

_ROOT = os.path.dirname(os.path.abspath(__file__))
_sounds: dict[str, pygame.mixer.Sound] = {}
# Held off the general pool so a laser or explosion cannot cut the beam short.
_beam_channel = None
# True while pause has held the beam channel. Resume unpauses instead of restarting.
_beam_paused = False
BEAM_FADE_MS = 100

# Options blips. Short, quiet, and a little square so they read as arcade UI.
# Peak is a fraction of full scale, so even at SFX 100% they stay soft.
UI_TAP = {"freq": 840.0, "seconds": 0.042, "square": 0.22, "peak": 0.13, "overtone": 0.0}
UI_CONFIRM = {"freq": 1240.0, "seconds": 0.056, "square": 0.10, "peak": 0.15, "overtone": 0.28}

# Pause-menu cues. Original synthesized ticks, not sampled from another game.
# Open falls in pitch, close rises, move is a short tick, select is a firmer click.
PAUSE_OPEN = {"freqs": (880.0, 520.0), "seconds": 0.072, "square": 0.18, "peak": 0.14}
PAUSE_CLOSE = {"freqs": (520.0, 980.0), "seconds": 0.072, "square": 0.16, "peak": 0.14}
PAUSE_MOVE = {"freq": 1180.0, "seconds": 0.026, "square": 0.28, "peak": 0.11, "overtone": 0.0}
PAUSE_SELECT = {"freq": 760.0, "seconds": 0.048, "square": 0.12, "peak": 0.15, "overtone": 0.35}

# Holiday pause cues. One short toss of sleigh bells, not a looping jingle.
PAUSE_CUES = ("pause_open", "pause_close", "pause_move", "pause_select")
SLEIGH_BELLS = (
    ("sleigh_bells", "SleighBells.wav"),
    ("sleigh_bells_2", "SleighBells2.wav"),
    ("sleigh_bells_3", "SleighBells3.wav"),
)
_sleigh_index = 0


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
        ("beam", "Beam.wav"),
    ):
        path = asset_path("assets", "sounds", filename)
        try:
            _sounds[name] = pygame.mixer.Sound(path)
        except (pygame.error, FileNotFoundError, OSError):
            continue
    _reserve_beam_channel()
    _load_ui_blips()
    _load_sleigh_bells()
    _load_ice_shatter()


def _reserve_beam_channel():
    """Keep channel 0 for the beam. Sound.play() will use the other channels."""
    global _beam_channel
    _beam_channel = None
    try:
        pygame.mixer.set_reserved(1)
        _beam_channel = pygame.mixer.Channel(0)
    except (pygame.error, IndexError):
        _beam_channel = None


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


def synthesize_steps(freqs, seconds, square_mix, peak, sample_rate=44100):
    """Two or more short blips in a row. Used for the pause open and close cues.

    Each step gets an equal slice of `seconds`. The pitch change is what makes
    open and close easy to tell apart.
    """
    if not freqs:
        return synthesize_blip(440.0, seconds, square_mix, peak, 0.0, sample_rate)
    slice_seconds = max(0.012, float(seconds) / len(freqs))
    chunks = []
    total = 0.0
    for freq in freqs:
        raw, length = synthesize_blip(freq, slice_seconds, square_mix, peak, 0.0, sample_rate)
        chunks.append(raw)
        total += length
    return b"".join(chunks), total


def _store_sound(name, raw) -> None:
    try:
        _sounds[name] = pygame.mixer.Sound(buffer=raw)
    except (pygame.error, TypeError, ValueError):
        return


def synthesize_sleigh_toss(variant=0, sample_rate=44100, seconds=0.36, peak=0.22):
    """One short sleigh-bell toss. Layered inharmonic partials, no numpy.

    Used only if the shipped wav is missing. The wav files are the normal path
    so Android does not synthesize this on every launch.
    """
    variants = (
        (
            (0.000, 2140.0, 0.085, 1.00),
            (0.028, 2480.0, 0.078, 0.86),
            (0.055, 1920.0, 0.092, 0.78),
            (0.086, 2760.0, 0.070, 0.70),
        ),
        (
            (0.000, 2280.0, 0.080, 1.00),
            (0.024, 1960.0, 0.090, 0.82),
            (0.051, 2620.0, 0.074, 0.76),
            (0.079, 2380.0, 0.082, 0.68),
            (0.108, 3010.0, 0.062, 0.52),
        ),
        (
            (0.000, 2010.0, 0.088, 0.96),
            (0.031, 2550.0, 0.076, 0.88),
            (0.060, 2230.0, 0.084, 0.74),
            (0.094, 2890.0, 0.066, 0.64),
        ),
    )
    strikes = variants[variant % len(variants)]
    frames = max(1, int(sample_rate * seconds))
    raw = []
    peak_seen = 1e-6
    for i in range(frames):
        t = i / sample_rate
        sample = 0.0
        for start, freq, decay, amp in strikes:
            if t < start:
                continue
            dt = t - start
            env = math.exp(-dt / decay) * min(1.0, dt / 0.0011)
            partials = (
                (1.00, 1.00),
                (2.41, 0.62),
                (3.78, 0.34),
                (5.19, 0.20),
                (6.87, 0.11),
                (8.40, 0.06),
            )
            tone = 0.0
            for ratio, weight in partials:
                inst = freq * ratio * (1.0 - 0.012 * min(dt, 0.08))
                tone += weight * math.sin(2.0 * math.pi * inst * dt)
            click = 0.18 * math.exp(-dt / 0.006) * math.sin(2.0 * math.pi * (freq * 2.7) * dt)
            sample += amp * env * (tone + click)
        if t > seconds - 0.04:
            sample *= max(0.0, (seconds - t) / 0.04)
        raw.append(sample)
        peak_seen = max(peak_seen, abs(sample))
    scale = peak / peak_seen
    samples = array.array("h")
    for value in raw:
        packed = int(max(-32767, min(32767, value * scale * 32767)))
        samples.append(packed)
        samples.append(packed)
    return samples.tobytes(), frames / sample_rate


def _load_sleigh_bells():
    """Load the holiday tosses. A missing file falls back to one synth pass."""
    for index, (name, filename) in enumerate(SLEIGH_BELLS):
        path = asset_path("assets", "sounds", filename)
        try:
            _sounds[name] = pygame.mixer.Sound(path)
            continue
        except (pygame.error, FileNotFoundError, OSError):
            pass
        raw, _length = synthesize_sleigh_toss(index)
        _store_sound(name, raw)


def synthesize_ice_shatter(sample_rate=44100, seconds=0.46, peak=0.28):
    """Sharp crack plus crystalline tinkles. Fallback if IceShatter.wav is missing."""
    frames = max(1, int(sample_rate * seconds))
    rng = random.Random(20261225)
    clinks = []
    for i in range(11):
        clinks.append(
            (
                0.018 + i * 0.028 + rng.uniform(0.0, 0.012),
                rng.uniform(2400.0, 6200.0),
                rng.uniform(0.035, 0.070),
                rng.uniform(0.28, 0.62),
            )
        )
    raw = []
    peak_seen = 1e-6
    noise_rng = random.Random(7)
    for i in range(frames):
        t = i / sample_rate
        crack_env = math.exp(-t / 0.018) if t < 0.08 else 0.0
        noise = noise_rng.uniform(-1.0, 1.0) * crack_env
        crack = 0.85 * crack_env * math.sin(2.0 * math.pi * (1800.0 - 900.0 * t) * t)
        sample = 0.55 * noise + crack
        for start, freq, decay, amp in clinks:
            if t < start:
                continue
            dt = t - start
            env = math.exp(-dt / decay) * min(1.0, dt / 0.0008)
            tone = (
                math.sin(2.0 * math.pi * freq * dt)
                + 0.45 * math.sin(2.0 * math.pi * freq * 2.17 * dt)
                + 0.22 * math.sin(2.0 * math.pi * freq * 3.41 * dt)
            )
            sample += amp * env * tone
        if t > seconds - 0.05:
            sample *= max(0.0, (seconds - t) / 0.05)
        raw.append(sample)
        peak_seen = max(peak_seen, abs(sample))
    scale = peak / peak_seen
    samples = array.array("h")
    for value in raw:
        packed = int(max(-32767, min(32767, value * scale * 32767)))
        samples.append(packed)
        samples.append(packed)
    return samples.tobytes(), frames / sample_rate


def _load_ice_shatter():
    path = asset_path("assets", "sounds", "IceShatter.wav")
    try:
        _sounds["ice_shatter"] = pygame.mixer.Sound(path)
        return
    except (pygame.error, FileNotFoundError, OSError):
        pass
    raw, _length = synthesize_ice_shatter()
    _store_sound("ice_shatter", raw)


def cue_name(name: str) -> str:
    """Holiday pause uses sleigh bells. A rock break becomes an ice shatter."""
    try:
        from holiday_event import is_enabled
    except ImportError:
        is_enabled = None
    holiday = bool(is_enabled and is_enabled())
    if name == "asteroid" and holiday and "ice_shatter" in _sounds:
        return "ice_shatter"
    if name not in PAUSE_CUES:
        return name
    try:
        from holiday_event import is_enabled
    except ImportError:
        return name
    if not is_enabled():
        return name
    variants = [key for key, _filename in SLEIGH_BELLS if key in _sounds]
    if not variants:
        return name
    global _sleigh_index
    chosen = variants[_sleigh_index % len(variants)]
    _sleigh_index += 1
    return chosen


def _load_ui_blips():
    rate, fmt, channels = pygame.mixer.get_init()
    if fmt != -16 or channels != 2 or rate <= 0:
        return
    for name, spec in (("ui_tap", UI_TAP), ("ui_confirm", UI_CONFIRM), ("pause_move", PAUSE_MOVE), ("pause_select", PAUSE_SELECT)):
        raw, _length = synthesize_blip(
            spec["freq"], spec["seconds"], spec["square"], spec["peak"], spec["overtone"], rate
        )
        _store_sound(name, raw)
    for name, spec in (("pause_open", PAUSE_OPEN), ("pause_close", PAUSE_CLOSE)):
        raw, _length = synthesize_steps(
            spec["freqs"], spec["seconds"], spec["square"], spec["peak"], rate
        )
        _store_sound(name, raw)


def play(name: str) -> None:
    sound = _sounds.get(cue_name(name))
    if sound is not None:
        try:
            sound.play()
        except pygame.error:
            return


def start_beam() -> None:
    """Play the 5 second beam once. A second call while it is sounding does nothing."""
    sound = _sounds.get("beam")
    channel = _beam_channel
    if sound is None or channel is None:
        return
    try:
        if channel.get_busy():
            return
        channel.play(sound, loops=0)
    except pygame.error:
        return


def pause_beam() -> None:
    """Hold the 5-second beam tone while the round is paused.

    UI blips still play, because only the beam channel is paused.
    Safe when the beam is already silent or the mixer is missing.
    """
    global _beam_paused
    channel = _beam_channel
    if channel is None:
        return
    try:
        if channel.get_busy() and not _beam_paused:
            channel.pause()
            _beam_paused = True
    except pygame.error:
        return


def resume_beam() -> None:
    """Continue the beam tone from where pause held it."""
    global _beam_paused
    channel = _beam_channel
    if channel is None or not _beam_paused:
        _beam_paused = False
        return
    try:
        channel.unpause()
    except pygame.error:
        pass
    _beam_paused = False


def beam_is_paused() -> bool:
    """Used by tests, and by stop_beam so a fade can still run after pause."""
    return _beam_paused


def stop_beam(fade_ms: int = BEAM_FADE_MS) -> None:
    """Fade the beam out. Safe when it is already silent or the mixer is missing."""
    global _beam_paused
    channel = _beam_channel
    if channel is None:
        _beam_paused = False
        return
    try:
        # A paused channel ignores fadeout until it is running again.
        if _beam_paused:
            channel.unpause()
        _beam_paused = False
        channel.fadeout(fade_ms)
    except pygame.error:
        _beam_paused = False
        return


def set_output(volume: float, muted: bool) -> None:
    """There is no music track, so this is the sound-effect level."""
    level = 0.0 if muted else max(0.0, min(1.0, float(volume)))
    for sound in _sounds.values():
        sound.set_volume(level)
