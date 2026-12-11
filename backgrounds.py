import math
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

# About one star in five. Stays inside the 15–25% band on every field.
TWINKLE_FRACTION = 0.20


def is_unlocked(background, best_score):
    return best_score >= background["unlock_score"]


def unlocked_backgrounds(best_score):
    return [bg for bg in BACKGROUNDS if is_unlocked(bg, best_score)]


def background_by_id(bg_id):
    for bg in BACKGROUNDS:
        if bg["id"] == bg_id:
            return bg
    return BACKGROUNDS[0]


def twinkle_brightness(phase, speed, time):
    """Smooth sine from half brightness to full. Never a flash, never a size change."""
    return 0.75 + 0.25 * math.sin(time * speed + phase)


class BackgroundField:
    """Paint each sky once. Only the twinkling stars are drawn again each frame."""

    def __init__(self):
        self._cache = {}
        self._twinkles = {}
        self._star_counts = {}
        self.time = 0.0

    def _ensure(self, bg_id):
        if bg_id not in self._cache and background_by_id(bg_id)["id"] != bg_id:
            bg_id = "starfield"
        if bg_id not in self._cache:
            surface, twinkles, total = _paint(bg_id)
            self._cache[bg_id] = surface
            self._twinkles[bg_id] = twinkles
            self._star_counts[bg_id] = total
        return bg_id

    def surface(self, bg_id):
        bg_id = self._ensure(bg_id)
        return self._cache[bg_id]

    def twinkles(self, bg_id):
        bg_id = self._ensure(bg_id)
        return self._twinkles[bg_id]

    def star_count(self, bg_id):
        bg_id = self._ensure(bg_id)
        return self._star_counts[bg_id]

    def draw(self, screen, bg_id, twinkle=True, dt=0.0):
        # dt is 0 on the extra blit used by screen shake, so the phase does not step twice.
        if dt:
            self.time += dt
        bg_id = self._ensure(bg_id)
        screen.blit(self._cache[bg_id], (0, 0))
        stars = self._twinkles[bg_id]
        if not stars:
            return
        now = self.time
        for star in stars:
            color = star["color"]
            if twinkle:
                wave = twinkle_brightness(star["phase"], star["speed"], now)
                color = (
                    int(color[0] * wave),
                    int(color[1] * wave),
                    int(color[2] * wave),
                )
            pygame.draw.circle(screen, color, star["pos"], star["radius"])


def _paint(bg_id):
    # Fixed seeds so the picture does not change every time the menu opens.
    # Twinkle picks use a second seed so the star positions stay put.
    rng = random.Random(bg_id)
    twinkle_rng = random.Random(bg_id + "-twinkle")
    surface = pygame.Surface((SCREEN_WIDTH, SCREEN_HEIGHT))
    if bg_id == "classic":
        surface.fill("black")
        return surface, [], 0
    if bg_id == "nebula":
        stars = _paint_nebula(surface, rng)
    elif bg_id == "aurora":
        stars = _paint_aurora(surface, rng)
    elif bg_id == "ember":
        stars = _paint_ember(surface, rng)
    elif bg_id == "galaxy":
        stars = _paint_galaxy(surface, rng)
    else:
        stars = _paint_starfield(surface, rng)
    twinkles = _split_twinkles(surface, stars, twinkle_rng)
    return surface, twinkles, len(stars)


def _split_twinkles(surface, stars, rng):
    """Bake the steady stars. Keep a small set to redraw as their brightness eases."""
    if not stars:
        return []
    count = int(round(len(stars) * TWINKLE_FRACTION))
    count = max(1, min(len(stars), count))
    chosen = set(rng.sample(range(len(stars)), count))
    twinkles = []
    for index, star in enumerate(stars):
        if index in chosen:
            period = rng.uniform(0.5, 2.0)
            twinkles.append({
                "pos": star["pos"],
                "color": star["color"],
                "radius": star["radius"],
                "phase": rng.uniform(0.0, math.tau),
                "speed": math.tau / period,
            })
        else:
            pygame.draw.circle(surface, star["color"], star["pos"], star["radius"])
    return twinkles


def _paint_starfield(surface, rng):
    surface.fill((4, 6, 18))
    stars = []
    for _ in range(140):
        pos = (rng.randint(0, SCREEN_WIDTH - 1), rng.randint(0, SCREEN_HEIGHT - 1))
        color = rng.choice(((220, 230, 255), (255, 240, 200), (170, 200, 255)))
        radius = 1 if rng.random() < 0.8 else 2
        stars.append({"pos": pos, "color": color, "radius": radius})
    return stars


def _paint_nebula(surface, rng):
    surface.fill((6, 12, 40))
    for _ in range(18):
        pos = (rng.randint(0, SCREEN_WIDTH), rng.randint(0, SCREEN_HEIGHT))
        radius = rng.randint(70, 180)
        color = rng.choice(((16, 36, 90), (28, 24, 80), (12, 48, 96), (20, 20, 60)))
        pygame.draw.circle(surface, color, pos, radius)
    return _scatter_stars(rng, 50, (180, 200, 255))


def _paint_aurora(surface, rng):
    surface.fill((4, 16, 22))
    for band in range(7):
        x = 80 + band * 170 + rng.randint(-30, 30)
        color = rng.choice(((20, 80, 70), (16, 90, 60), (24, 60, 80)))
        pygame.draw.ellipse(surface, color, pygame.Rect(x, -40, 90, SCREEN_HEIGHT + 80))
    return _scatter_stars(rng, 40, (190, 255, 220))


def _paint_ember(surface, rng):
    surface.fill((22, 6, 8))
    for _ in range(16):
        pos = (rng.randint(0, SCREEN_WIDTH), rng.randint(0, SCREEN_HEIGHT))
        radius = rng.randint(50, 150)
        color = rng.choice(((70, 18, 12), (90, 30, 10), (50, 12, 20)))
        pygame.draw.circle(surface, color, pos, radius)
    return _scatter_stars(rng, 40, (255, 200, 140))


def _paint_galaxy(surface, rng):
    surface.fill((10, 6, 24))
    center = pygame.Vector2(SCREEN_WIDTH / 2, SCREEN_HEIGHT / 2)
    outside = []
    for i in range(220):
        angle = i * 0.45
        arm = pygame.Vector2(1, 0).rotate(angle * 40)
        distance = 8 + i * 2.4
        pos = center + arm * distance
        pos.x += rng.uniform(-12, 12)
        pos.y += rng.uniform(-8, 8)
        if not (0 <= pos.x < SCREEN_WIDTH and 0 <= pos.y < SCREEN_HEIGHT):
            continue
        color = (180, 160, 255) if i % 3 else (255, 200, 230)
        star = {"pos": (int(pos.x), int(pos.y)), "color": color, "radius": 1}
        # Stars under the core stay painted there. A later twinkle would sit on top of it.
        if pos.distance_to(center) < 74:
            pygame.draw.circle(surface, color, star["pos"], 1)
        else:
            outside.append(star)
    pygame.draw.circle(surface, (40, 24, 70), center, 70)
    return outside


def _scatter_stars(rng, count, color):
    stars = []
    for _ in range(count):
        pos = (rng.randint(0, SCREEN_WIDTH - 1), rng.randint(0, SCREEN_HEIGHT - 1))
        stars.append({"pos": pos, "color": color, "radius": 1})
    return stars
