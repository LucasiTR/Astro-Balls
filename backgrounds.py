import random

import pygame
from constants import SCREEN_HEIGHT, SCREEN_WIDTH

# Classic is the original black screen. The others are optional.
BACKGROUNDS = (
    {"id": "classic", "name": "Classic", "unlock_score": 0},
    {"id": "starfield", "name": "Stars", "unlock_score": 0},
    {"id": "nebula", "name": "Nebula", "unlock_score": 0},
    {"id": "aurora", "name": "Aurora", "unlock_score": 1000},
    {"id": "ember", "name": "Ember", "unlock_score": 2500},
    {"id": "galaxy", "name": "Galaxy", "unlock_score": 5000},
)


def is_unlocked(background, best_score):
    return best_score >= background["unlock_score"]


def unlocked_backgrounds(best_score):
    return [bg for bg in BACKGROUNDS if is_unlocked(bg, best_score)]


def background_by_id(bg_id):
    for bg in BACKGROUNDS:
        if bg["id"] == bg_id:
            return bg
    return BACKGROUNDS[0]


class BackgroundField:
    """Draw each space field once and reuse the surface. A phone can blit that cheaply."""

    def __init__(self):
        self._cache = {}

    def surface(self, bg_id):
        if bg_id not in self._cache and background_by_id(bg_id)["id"] != bg_id:
            bg_id = "starfield"
        if bg_id not in self._cache:
            self._cache[bg_id] = _paint(bg_id)
        return self._cache[bg_id]


def _paint(bg_id):
    # Fixed seeds so the picture does not shimmer every time the menu opens.
    rng = random.Random(bg_id)
    surface = pygame.Surface((SCREEN_WIDTH, SCREEN_HEIGHT))
    if bg_id == "classic":
        surface.fill("black")
        return surface
    if bg_id == "nebula":
        _paint_nebula(surface, rng)
    elif bg_id == "aurora":
        _paint_aurora(surface, rng)
    elif bg_id == "ember":
        _paint_ember(surface, rng)
    elif bg_id == "galaxy":
        _paint_galaxy(surface, rng)
    else:
        _paint_starfield(surface, rng)
    return surface


def _paint_starfield(surface, rng):
    surface.fill((4, 6, 18))
    for _ in range(140):
        pos = (rng.randint(0, SCREEN_WIDTH - 1), rng.randint(0, SCREEN_HEIGHT - 1))
        color = rng.choice(((220, 230, 255), (255, 240, 200), (170, 200, 255)))
        radius = 1 if rng.random() < 0.8 else 2
        pygame.draw.circle(surface, color, pos, radius)


def _paint_nebula(surface, rng):
    surface.fill((6, 12, 40))
    for _ in range(18):
        pos = (rng.randint(0, SCREEN_WIDTH), rng.randint(0, SCREEN_HEIGHT))
        radius = rng.randint(70, 180)
        color = rng.choice(((16, 36, 90), (28, 24, 80), (12, 48, 96), (20, 20, 60)))
        pygame.draw.circle(surface, color, pos, radius)
    _scatter_stars(surface, rng, 50, (180, 200, 255))


def _paint_aurora(surface, rng):
    surface.fill((4, 16, 22))
    for band in range(7):
        x = 80 + band * 170 + rng.randint(-30, 30)
        color = rng.choice(((20, 80, 70), (16, 90, 60), (24, 60, 80)))
        pygame.draw.ellipse(surface, color, pygame.Rect(x, -40, 90, SCREEN_HEIGHT + 80))
    _scatter_stars(surface, rng, 40, (190, 255, 220))


def _paint_ember(surface, rng):
    surface.fill((22, 6, 8))
    for _ in range(16):
        pos = (rng.randint(0, SCREEN_WIDTH), rng.randint(0, SCREEN_HEIGHT))
        radius = rng.randint(50, 150)
        color = rng.choice(((70, 18, 12), (90, 30, 10), (50, 12, 20)))
        pygame.draw.circle(surface, color, pos, radius)
    _scatter_stars(surface, rng, 40, (255, 200, 140))


def _paint_galaxy(surface, rng):
    surface.fill((10, 6, 24))
    center = pygame.Vector2(SCREEN_WIDTH / 2, SCREEN_HEIGHT / 2)
    for i in range(220):
        angle = i * 0.45
        arm = pygame.Vector2(1, 0).rotate(angle * 40)
        distance = 8 + i * 2.4
        pos = center + arm * distance
        pos.x += rng.uniform(-12, 12)
        pos.y += rng.uniform(-8, 8)
        if 0 <= pos.x < SCREEN_WIDTH and 0 <= pos.y < SCREEN_HEIGHT:
            color = (180, 160, 255) if i % 3 else (255, 200, 230)
            pygame.draw.circle(surface, color, (int(pos.x), int(pos.y)), 1)
    pygame.draw.circle(surface, (40, 24, 70), center, 70)


def _scatter_stars(surface, rng, count, color):
    for _ in range(count):
        pos = (rng.randint(0, SCREEN_WIDTH - 1), rng.randint(0, SCREEN_HEIGHT - 1))
        pygame.draw.circle(surface, color, pos, 1)
