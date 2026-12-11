import os

import pygame

_ROOT = os.path.dirname(os.path.abspath(__file__))
_sounds: dict[str, pygame.mixer.Sound] = {}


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


def play(name: str) -> None:
    sound = _sounds.get(name)
    if sound is not None:
        sound.play()


def set_output(volume: float, muted: bool) -> None:
    """There is no music track, so this is the sound-effect level."""
    level = 0.0 if muted else max(0.0, min(1.0, float(volume)))
    for sound in _sounds.values():
        sound.set_volume(level)
