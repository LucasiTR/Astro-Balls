"""Holiday special event for Astro-Balls.

On by default on this branch. The 0.3.0 palette and starry background stay
the foundation: frost, snow, and a few festive accents, not a new art style.

Luke can tweak the look here:
- Set HOLIDAY_EVENT_ENABLED to False to restore the plain 0.3.0 look.
- Or launch with ASTRO_HOLIDAY=0 (off) or ASTRO_HOLIDAY=1 (on).
- Colors, snow counts, and flake speeds are the constants below.
"""

import math
import os
import random

import pygame

from constants import LINE_WIDTH, SCREEN_HEIGHT, SCREEN_WIDTH

# Master switch. True on this special-event branch. Flip to False to turn the
# whole theme off without hunting through the other files.
HOLIDAY_EVENT_ENABLED = True

# Ice and snow. Cool whites so they sit on the dark 0.3.0 sky without neon.
COLOR_FROST = (214, 236, 248)
COLOR_FROST_DIM = (156, 196, 220)
COLOR_SNOW = (236, 246, 255)
COLOR_SNOW_SOFT = (196, 220, 236)
COLOR_ICE_EDGE = (170, 214, 236)
COLOR_ICE_CORE = (168, 214, 236)
COLOR_ICE_HIGHLIGHT = (248, 252, 255)
COLOR_ICE_WASH = (150, 206, 230, 58)
COLOR_ICE_SHEEN = (198, 228, 242, 62)
COLOR_ICE_MOTTLE = (176, 216, 234, 48)
COLOR_ICE_GLAZE = (226, 242, 250, 70)
# Quiet holiday accents. Used as thin trims, never as button fills.
COLOR_HOLLY = (46, 122, 78)
COLOR_BERRY = (176, 48, 62)
COLOR_WARM_LIGHT = (232, 196, 96)

# Ambient snowfall over the starfield. Keep this modest so stars still read.
AMBIENT_SNOW_COUNT = 54
AMBIENT_FALL_SPEED = (22.0, 48.0)
AMBIENT_DRIFT = 10.0

# Frost that flakes off moving rocks. Faster rocks shed a little more.
# Rock flakes are larger and brighter than ambient snow so the trail reads in play.
ROCK_FLAKE_CHANCE = 0.62
ROCK_FLAKE_SPEED_SCALE = 180.0
ROCK_FLAKE_LIFE = (1.05, 1.85)
ROCK_FLAKE_SIZES = (2, 2, 3, 3, 4)
SPLIT_BURST_COUNT = 16

# Snow that drifts off menu buttons and the pause panel.
UI_FLAKE_CHANCE = 0.28
UI_FLAKE_LIFE = (0.85, 1.6)

# Hard cap so a busy board cannot flood a phone with particles.
MAX_PLAY_FLAKES = 168
MAX_UI_FLAKES = 48

# Cached holiday sprites. A handful of ice variants per rock size keeps the
# look varied without rebuilding frost, icicles, or snowflakes every frame.
ICE_VARIANTS = 8
MAX_ASTEROID_SPRITES = 72
MAX_FLAKE_SPRITES = 48
SHARD_SHAPES = 7
SHARD_ANGLES = 8
SHARD_SIZES = (12, 17, 22)
MAX_SHARD_SPRITES = 168
MAX_SHARDS = 96
SHATTER_LIFE = 0.42

# Runtime override used by tests. None means "follow the flag and env".
_runtime_enabled = None

_play_snow = None
_ui_snow = None
_asteroid_cache = {}
_asteroid_cache_order = []
_flake_cache = {}
_flake_cache_order = []
_pause_panel_cache = {}
_pause_chip_cache = {}
_shard_cache = {}
_shard_cache_order = []
_shards = []
_shatter_rng = random.Random(91)


def is_enabled() -> bool:
    """True when the holiday theme should draw.

    Order: test override, then ASTRO_HOLIDAY, then HOLIDAY_EVENT_ENABLED.
    """
    if _runtime_enabled is not None:
        return bool(_runtime_enabled)
    env = os.environ.get("ASTRO_HOLIDAY")
    if env is not None and env.strip() != "":
        return env.strip().lower() not in ("0", "false", "off", "no")
    return bool(HOLIDAY_EVENT_ENABLED)


def set_enabled(value) -> None:
    """Force the theme on or off. Pass None to follow the flag and env again."""
    global _runtime_enabled
    _runtime_enabled = None if value is None else bool(value)
    if not is_enabled():
        reset()


def reset() -> None:
    """Clear live flakes. Call when a round starts or the theme turns off."""
    play_snow().clear()
    ui_snow().clear()
    _shards.clear()


def play_snow():
    global _play_snow
    if _play_snow is None:
        _play_snow = SnowField(ambient=True, cap=MAX_PLAY_FLAKES, seed=11)
    return _play_snow


def ui_snow():
    global _ui_snow
    if _ui_snow is None:
        _ui_snow = SnowField(ambient=False, cap=MAX_UI_FLAKES, seed=29)
    return _ui_snow


def play_flake_count() -> int:
    return len(play_snow().flakes)


def ui_flake_count() -> int:
    return len(ui_snow().flakes)


def asteroid_cache_size() -> int:
    return len(_asteroid_cache)


def flake_cache_size() -> int:
    return len(_flake_cache)


def shard_cache_size() -> int:
    return len(_shard_cache)


def shatter_shard_count() -> int:
    return len(_shards)


def clear_sprite_caches() -> None:
    """Drop cached holiday sprites. Tests use this to start from a known cache."""
    _asteroid_cache.clear()
    _asteroid_cache_order.clear()
    _flake_cache.clear()
    _flake_cache_order.clear()
    _pause_panel_cache.clear()
    _pause_chip_cache.clear()
    _shard_cache.clear()
    _shard_cache_order.clear()


def _display_ready() -> bool:
    return bool(pygame.display.get_init() and pygame.display.get_surface() is not None)


def _prepare_sprite(surface):
    """Convert once a display exists so Android blits stay cheap."""
    if not _display_ready():
        return surface
    try:
        return surface.convert_alpha()
    except pygame.error:
        return surface


def _remember(cache, order, key, value, cap):
    cache[key] = value
    order.append(key)
    while len(order) > cap:
        old = order.pop(0)
        cache.pop(old, None)
    return value


class SnowField:
    """Fine flakes. Ambient snow falls across the sky. Other flakes spawn from rocks or UI."""

    def __init__(self, ambient=False, cap=96, seed=1):
        self.ambient = ambient
        self.cap = cap
        self.rng = random.Random(seed)
        self.flakes = []
        self.ambient_count = 0

    def clear(self):
        self.flakes.clear()
        self.ambient_count = 0

    def update(self, dt, rocks=(), ui_rects=()):
        if dt <= 0:
            return
        self._step(dt)
        if self.ambient:
            self._keep_ambient()
        for rock in rocks:
            self._shed_from_rock(rock, dt)
        for rect in ui_rects:
            self._shed_from_rect(rect, dt)
        if len(self.flakes) > self.cap:
            dropped = self.flakes[: len(self.flakes) - self.cap]
            self.ambient_count -= sum(1 for flake in dropped if flake.get("kind") == "ambient")
            self.flakes = self.flakes[-self.cap :]

    def burst(self, position, radius, count=SPLIT_BURST_COUNT):
        """A short puff of frost when a rock splits."""
        for _ in range(count):
            if len(self.flakes) >= self.cap:
                return
            angle = self.rng.uniform(0.0, math.tau)
            dist = self.rng.uniform(0.2, 1.0) * max(4.0, radius)
            speed = self.rng.uniform(18.0, 52.0)
            self.flakes.append(
                _flake(
                    position.x + math.cos(angle) * dist,
                    position.y + math.sin(angle) * dist,
                    math.cos(angle) * speed,
                    math.sin(angle) * speed * 0.45 + self.rng.uniform(12.0, 28.0),
                    self.rng.uniform(*ROCK_FLAKE_LIFE),
                    self.rng.choice(ROCK_FLAKE_SIZES),
                    self.rng,
                    kind="rock",
                )
            )

    def draw(self, surface):
        blit = surface.blit
        for flake in self.flakes:
            fade = flake["life"] / flake["max"]
            rock_flake = flake["kind"] == "rock"
            if rock_flake:
                bright = fade > 0.45
            else:
                bright = flake["size"] > 1 and fade >= 0.55
            sprite, anchor = _flake_sprite(flake["size"], rock_flake, bright, fade < 0.55 and not rock_flake)
            blit(sprite, (int(flake["x"]) - anchor, int(flake["y"]) - anchor))

    def _step(self, dt):
        flakes = self.flakes
        write = 0
        drift = AMBIENT_DRIFT
        height_limit = SCREEN_HEIGHT + 6
        width = SCREEN_WIDTH
        for flake in flakes:
            flake["phase"] += dt * flake["sway"]
            flake["x"] += (flake["vx"] + math.sin(flake["phase"]) * drift) * dt
            flake["y"] += flake["vy"] * dt
            flake["life"] -= dt
            if flake["life"] <= 0 or flake["y"] > height_limit:
                if flake["kind"] == "ambient":
                    self.ambient_count -= 1
                continue
            if flake["x"] < -8:
                flake["x"] += width + 16
            elif flake["x"] > width + 8:
                flake["x"] -= width + 16
            flakes[write] = flake
            write += 1
        del flakes[write:]

    def _keep_ambient(self):
        # Rock trails should not eat the ambient snowfall budget.
        while self.ambient_count < AMBIENT_SNOW_COUNT and len(self.flakes) < self.cap:
            spawn_top = self.ambient_count > 0
            self.flakes.append(self._ambient_flake(spawn_top=spawn_top))
            self.ambient_count += 1

    def _ambient_flake(self, spawn_top=True):
        y = self.rng.uniform(-8.0, 4.0) if spawn_top else self.rng.uniform(0.0, SCREEN_HEIGHT)
        return _flake(
            self.rng.uniform(0.0, SCREEN_WIDTH),
            y,
            self.rng.uniform(-8.0, 8.0),
            self.rng.uniform(*AMBIENT_FALL_SPEED),
            self.rng.uniform(6.0, 14.0),
            1 if self.rng.random() < 0.78 else 2,
            self.rng,
            kind="ambient",
        )

    def _shed_from_rock(self, rock, dt):
        if len(self.flakes) >= self.cap:
            return
        speed = rock.velocity.length()
        # Even a slow drift sheds. Faster rocks drop a second flake more often.
        chance = min(0.92, ROCK_FLAKE_CHANCE + speed / ROCK_FLAKE_SPEED_SCALE) * dt * 60.0
        drops = 1
        if self.rng.random() < chance * 0.45:
            drops = 2
        if self.rng.random() > chance and drops == 1:
            return
        for _ in range(drops):
            if len(self.flakes) >= self.cap:
                return
            # Prefer the underside and the trailing rim so snow reads as falling off.
            angle = self.rng.uniform(0.15, math.pi - 0.15)
            if rock.velocity.x > 8:
                angle = self.rng.uniform(0.4, math.pi + 0.4)
            elif rock.velocity.x < -8:
                angle = self.rng.uniform(-0.4, math.pi - 0.4)
            rim = pygame.Vector2(math.cos(angle), math.sin(angle)) * rock.radius
            drift = rock.velocity * 0.22
            self.flakes.append(
                _flake(
                    rock.position.x + rim.x,
                    rock.position.y + rim.y,
                    drift.x + self.rng.uniform(-14.0, 14.0),
                    drift.y * 0.35 + self.rng.uniform(22.0, 46.0),
                    self.rng.uniform(*ROCK_FLAKE_LIFE),
                    self.rng.choice(ROCK_FLAKE_SIZES),
                    self.rng,
                    kind="rock",
                )
            )

    def _shed_from_rect(self, rect, dt):
        if rect is None or len(self.flakes) >= self.cap:
            return
        if self.rng.random() > UI_FLAKE_CHANCE * dt * 60.0:
            return
        x = self.rng.uniform(rect.left + 6, rect.right - 6)
        y = rect.top + self.rng.uniform(0.0, 4.0)
        self.flakes.append(
            _flake(
                x,
                y,
                self.rng.uniform(-6.0, 6.0),
                self.rng.uniform(14.0, 28.0),
                self.rng.uniform(*UI_FLAKE_LIFE),
                1,
                self.rng,
                kind="ui",
            )
        )


def _flake(x, y, vx, vy, life, size, rng, kind="ambient"):
    return {
        "x": float(x),
        "y": float(y),
        "vx": float(vx),
        "vy": float(vy),
        "life": float(life),
        "max": float(life),
        "size": int(size),
        "sway": rng.uniform(1.4, 3.2),
        "phase": rng.uniform(0.0, math.tau),
        "kind": kind,
    }


def _flake_sprite(size, crystalline, bright, dim=False):
    """A small cached snowflake. Rock flakes keep the crystal arms."""
    size = max(1, int(size))
    key = (size, bool(crystalline), bool(bright), bool(dim))
    cached = _flake_cache.get(key)
    if cached is not None:
        return cached
    if crystalline:
        color = COLOR_ICE_HIGHLIGHT if bright else COLOR_SNOW
    elif dim:
        color = COLOR_FROST_DIM
    elif bright:
        color = COLOR_SNOW
    else:
        color = COLOR_SNOW_SOFT
    arm = size + 1 if crystalline and size >= 2 else 0
    extent = size + arm + 1
    sprite = pygame.Surface((extent * 2 + 1, extent * 2 + 1), pygame.SRCALPHA)
    center = extent
    pygame.draw.circle(sprite, color, (center, center), size)
    if arm:
        pygame.draw.line(sprite, COLOR_ICE_HIGHLIGHT, (center - arm, center), (center + arm, center), 1)
        pygame.draw.line(sprite, COLOR_ICE_HIGHLIGHT, (center, center - arm), (center, center + arm), 1)
    packed = (_prepare_sprite(sprite), center)
    return _remember(_flake_cache, _flake_cache_order, key, packed, MAX_FLAKE_SPRITES)


def update_play(dt, rocks=()):
    if not is_enabled():
        return
    play_snow().update(dt, rocks=rocks)


def draw_play(surface):
    if not is_enabled():
        return
    play_snow().draw(surface)


def burst_from_rock(position, radius):
    if not is_enabled():
        return
    play_snow().burst(position, radius)


def update_ui(dt, rects=()):
    if not is_enabled():
        return
    ui_snow().update(dt, ui_rects=rects)


def draw_ui(surface):
    if not is_enabled():
        return
    ui_snow().draw(surface)


def asteroid_icicles(asteroid):
    """Icicle layout for one rock. Seeded from spawn, so the spikes do not flicker.

    Each icicle hangs below the hit circle. Collision still uses asteroid.radius.
    """
    rng = random.Random(getattr(asteroid, "ice_seed", 1))
    radius = float(asteroid.radius)
    cx = float(asteroid.position.x)
    cy = float(asteroid.position.y)
    if radius <= 22:
        count = 3
    elif radius <= 42:
        count = 4
    else:
        count = 5
    icicles = []
    # Lower rim only. Screen y grows downward, so sin is positive on the underside.
    start = math.radians(28)
    span = math.radians(124)
    for index in range(count):
        t = (index + 0.5) / count
        angle = start + span * t + rng.uniform(-0.06, 0.06)
        attach = pygame.Vector2(cx + math.cos(angle) * (radius - 1), cy + math.sin(angle) * (radius - 1))
        length = radius * rng.uniform(0.28, 0.46)
        width = max(2.0, radius * rng.uniform(0.07, 0.11))
        lean = rng.uniform(-0.18, 0.18)
        tip = pygame.Vector2(attach.x + lean * length, attach.y + length)
        icicles.append(
            {
                "attach": attach,
                "tip": tip,
                "width": width,
                "length": length,
            }
        )
    return icicles


def asteroid_frost_marks(asteroid):
    """Organic frost patches for one rock. Seeded from spawn, so they do not flicker."""
    rng = random.Random(getattr(asteroid, "ice_seed", 1) ^ 0x9E3779B9)
    radius = float(asteroid.radius)
    sheen_side = -1 if rng.random() < 0.5 else 1
    marks = {
        "sheen_side": sheen_side,
        "sheen_shift": rng.uniform(0.18, 0.32),
        "blobs": [],
        "glints": [],
    }
    blob_count = 5 if radius < 30 else 8
    for _ in range(blob_count):
        # Cluster toward the sheen side so the frost hugs one face of the rock.
        angle = rng.uniform(-0.9, 0.9) if sheen_side > 0 else rng.uniform(math.pi - 0.9, math.pi + 0.9)
        dist = radius * rng.uniform(0.10, 0.48)
        marks["blobs"].append(
            {
                "dx": math.cos(angle) * dist + sheen_side * radius * 0.08,
                "dy": math.sin(angle) * dist * 0.85,
                "rx": radius * rng.uniform(0.10, 0.22),
                "ry": radius * rng.uniform(0.08, 0.18),
                "tilt": rng.uniform(0.0, 180.0),
            }
        )
    glint_count = 2 if radius < 30 else 3
    for _ in range(glint_count):
        marks["glints"].append(
            {
                "dx": rng.uniform(-0.28, 0.18) * radius,
                "dy": rng.uniform(-0.42, -0.08) * radius,
                "span": radius * rng.uniform(0.22, 0.38),
                "start": rng.uniform(0.6, 1.4),
                "sweep": rng.uniform(0.7, 1.2),
            }
        )
    return marks


def ice_variant(asteroid) -> int:
    """Pick one of a few cached ice looks from the rock's stable seed.

    The spawn seed is built from round coordinates, so mix the bits before
    taking the variant. A plain modulo left every rock on variant 0.
    """
    seed = int(getattr(asteroid, "ice_seed", 1)) & 0xFFFFFFFF
    mixed = seed ^ (seed >> 11) ^ (seed >> 19)
    return mixed % ICE_VARIANTS


class _IceStamp:
    """Stand-in rock used only while a holiday sprite is being painted."""

    def __init__(self, x, y, radius, color, seed):
        self.position = pygame.Vector2(x, y)
        self.radius = radius
        self.ice_seed = seed
        self._color = color

    def color(self):
        return self._color


def asteroid_sprite(radius, color, variant):
    """Cached holiday rock. One blit per asteroid after the first paint."""
    radius_key = int(round(radius))
    color_key = tuple(color)
    variant_key = int(variant) % ICE_VARIANTS
    key = (radius_key, color_key, variant_key)
    cached = _asteroid_cache.get(key)
    if cached is not None:
        return cached
    hang = int(radius_key * 0.50) + 8
    pad = 6
    width = radius_key * 2 + pad * 2
    height = radius_key * 2 + pad + hang
    sprite = pygame.Surface((width, height), pygame.SRCALPHA)
    stamp = _IceStamp(radius_key + pad, radius_key + pad, radius_key, color_key, variant_key + 17)
    _paint_frosted_asteroid(sprite, stamp)
    packed = (_prepare_sprite(sprite), (radius_key + pad, radius_key + pad))
    return _remember(_asteroid_cache, _asteroid_cache_order, key, packed, MAX_ASTEROID_SPRITES)


def draw_frosted_asteroid(surface, asteroid) -> None:
    """Blit the cached ice sprite. Radius and hit circle stay the same."""
    sprite, anchor = asteroid_sprite(asteroid.radius, asteroid.color(), ice_variant(asteroid))
    surface.blit(
        sprite,
        (int(asteroid.position.x) - anchor[0], int(asteroid.position.y) - anchor[1]),
    )


def _paint_frosted_asteroid(surface, asteroid) -> None:
    """Ice crust, organic frost, and hanging icicles. Used to build the cache."""
    color = asteroid.color()
    cx = float(asteroid.position.x)
    cy = float(asteroid.position.y)
    radius = float(asteroid.radius)

    # Faint ice wash inside the original circle. The starfield still shows through.
    wash_r = max(4, int(radius) - 1)
    wash = pygame.Surface((wash_r * 2 + 2, wash_r * 2 + 2), pygame.SRCALPHA)
    pygame.draw.circle(wash, COLOR_ICE_WASH, (wash_r + 1, wash_r + 1), wash_r)
    surface.blit(wash, (int(cx) - wash_r - 1, int(cy) - wash_r - 1))

    _draw_organic_ice(surface, asteroid)

    # Original outline keeps the rock's size color. Ice crust sits just inside it.
    pygame.draw.circle(surface, color, asteroid.position, radius, LINE_WIDTH)
    inner = max(3, int(radius) - 3)
    pygame.draw.circle(surface, COLOR_FROST, asteroid.position, inner, 2)
    crust = max(3, int(radius) - 6)
    pygame.draw.circle(surface, COLOR_ICE_CORE, asteroid.position, crust, 1)

    # Snow cap and a bright highlight on the upper-left, as if lit from above.
    cap = pygame.Rect(int(cx - radius + 2), int(cy - radius + 2), int((radius - 2) * 2), int((radius - 2) * 2))
    if cap.w > 4 and cap.h > 4:
        pygame.draw.arc(surface, COLOR_ICE_HIGHLIGHT, cap, math.radians(30), math.radians(150), 3)
    highlight = (
        int(cx - radius * 0.35),
        int(cy - radius * 0.55),
    )
    pygame.draw.circle(surface, COLOR_ICE_HIGHLIGHT, highlight, 2 if radius >= 30 else 1)

    caps = 3 if radius < 30 else 5
    for index in range(caps):
        t = (index + 1) / (caps + 1)
        angle = math.radians(40 + t * 100)
        px = cx + math.cos(angle) * (radius - 4)
        py = cy - math.sin(angle) * (radius - 4)
        pygame.draw.circle(surface, COLOR_SNOW, (int(px), int(py)), 2 if radius >= 40 else 1)

    for icicle in asteroid_icicles(asteroid):
        _draw_icicle(surface, icicle)


def _draw_organic_ice(surface, asteroid) -> None:
    """Soft frost sheen, mottled glaze, and curved glints. No straight interior lines."""
    radius = float(asteroid.radius)
    if radius < 6:
        return
    marks = asteroid_frost_marks(asteroid)
    size = int(radius * 2) + 6
    ice = pygame.Surface((size, size), pygame.SRCALPHA)
    center = size // 2

    # Soft frost hugging one side. Overlapping circles read as ice, not a cut oval.
    side = marks["sheen_side"]
    for step, scale in ((0.22, 0.42), (0.34, 0.30), (0.18, 0.24)):
        puff = max(3, int(radius * scale))
        pygame.draw.circle(
            ice,
            COLOR_ICE_SHEEN,
            (center + int(side * radius * (marks["sheen_shift"] + step * 0.15)), center + int((step - 0.22) * radius)),
            puff,
        )

    for blob in marks["blobs"]:
        rx = max(2, int(blob["rx"]))
        ry = max(2, int(blob["ry"]))
        patch = pygame.Surface((rx * 2 + 2, ry * 2 + 2), pygame.SRCALPHA)
        pygame.draw.ellipse(patch, COLOR_ICE_MOTTLE, patch.get_rect())
        # A second smaller puff keeps the edge from looking like a perfect stamp.
        pygame.draw.circle(
            patch,
            COLOR_ICE_GLAZE,
            (rx + 1 + rx // 4, ry + 1 - ry // 5),
            max(1, min(rx, ry) // 2),
        )
        if abs(blob["tilt"]) > 1:
            patch = pygame.transform.rotate(patch, blob["tilt"])
        ice.blit(
            patch,
            (
                int(center + blob["dx"] - patch.get_width() / 2),
                int(center + blob["dy"] - patch.get_height() / 2),
            ),
        )

    for glint in marks["glints"]:
        span = max(4, int(glint["span"]))
        box = pygame.Rect(
            int(center + glint["dx"] - span / 2),
            int(center + glint["dy"] - span / 3),
            span,
            max(3, span // 2),
        )
        pygame.draw.arc(ice, COLOR_ICE_GLAZE, box, glint["start"], glint["start"] + glint["sweep"], 2)

    # Soft snow-crust along the inner rim, thicker toward the top.
    rim = pygame.Rect(3, 3, size - 6, size - 6)
    pygame.draw.arc(ice, (236, 246, 255, 80), rim, math.radians(20), math.radians(160), 3)

    mask = pygame.Surface((size, size), pygame.SRCALPHA)
    pygame.draw.circle(mask, (255, 255, 255, 255), (center, center), max(3, int(radius) - 2))
    ice.blit(mask, (0, 0), special_flags=pygame.BLEND_RGBA_MULT)
    surface.blit(ice, (int(asteroid.position.x) - center, int(asteroid.position.y) - center))


def _draw_icicle(surface, icicle) -> None:
    """A tapered pale spike with a white ridge so it reads on dark space."""
    attach = icicle["attach"]
    tip = icicle["tip"]
    width = icicle["width"]
    direction = tip - attach
    if direction.length_squared() < 1:
        return
    normal = pygame.Vector2(-direction.y, direction.x)
    if normal.length_squared() > 0:
        normal = normal.normalize() * (width * 0.5)
    left = attach + normal
    right = attach - normal
    points = [(left.x, left.y), (right.x, right.y), (tip.x, tip.y)]
    pygame.draw.polygon(surface, COLOR_FROST, points)
    pygame.draw.polygon(surface, COLOR_ICE_EDGE, points, 1)
    ridge_end = attach + direction * 0.82
    pygame.draw.line(surface, COLOR_ICE_HIGHLIGHT, (attach.x, attach.y), (ridge_end.x, ridge_end.y), 1)
    pygame.draw.circle(surface, COLOR_ICE_HIGHLIGHT, (int(tip.x), int(tip.y)), 1)


def decorate_button(surface, rect, selected=False, night=False) -> None:
    """Frost along the top of a button. Labels and hit targets stay untouched."""
    if not is_enabled() or rect.w < 12 or rect.h < 12:
        return
    cap = pygame.Rect(rect.x + 8, rect.y + 2, rect.w - 16, 4)
    pygame.draw.rect(surface, COLOR_FROST if selected else COLOR_ICE_EDGE, cap, border_radius=2)
    # Short icicles. They hang from the cap and stop well above the label.
    hang = 6 if rect.h >= 40 else 3
    step = max(18, rect.w // 8)
    x = rect.x + 16
    icicle = COLOR_FROST if night else COLOR_FROST_DIM
    while x < rect.right - 16:
        pygame.draw.line(
            surface,
            icicle,
            (x, rect.y + 4),
            (x, rect.y + 4 + hang),
            1,
        )
        pygame.draw.circle(surface, COLOR_SNOW, (x, rect.y + 4 + hang), 1)
        x += step
    # Tiny holly-and-berry dots in the top corners, clear of the words.
    pygame.draw.circle(surface, COLOR_HOLLY, (rect.x + 8, rect.y + 8), 2)
    pygame.draw.circle(surface, COLOR_BERRY, (rect.right - 9, rect.y + 8), 2)


def decorate_pause_chip(surface, rect) -> None:
    """Snow cap on the HUD Pause chip. The bars and the word stay readable."""
    if not is_enabled():
        return
    key = (rect.w, rect.h)
    sprite = _pause_chip_cache.get(key)
    if sprite is None:
        sprite = pygame.Surface((rect.w, rect.h), pygame.SRCALPHA)
        pygame.draw.rect(
            sprite,
            COLOR_FROST,
            pygame.Rect(6, 2, rect.w - 12, 3),
            border_radius=2,
        )
        pygame.draw.circle(sprite, COLOR_SNOW, (10, 6), 1)
        pygame.draw.circle(sprite, COLOR_SNOW, (rect.w - 11, 6), 1)
        sprite = _prepare_sprite(sprite)
        _pause_chip_cache[key] = sprite
    surface.blit(sprite, rect.topleft)


def decorate_pause_panel(surface, button_rects) -> None:
    """A quiet frosted plate behind the pause stack. Buttons keep their own rects."""
    if not is_enabled() or not button_rects:
        return
    rects = list(button_rects.values()) if isinstance(button_rects, dict) else list(button_rects)
    left = min(rect.left for rect in rects) - 28
    right = max(rect.right for rect in rects) + 28
    top = 96
    bottom = max(rect.bottom for rect in rects) + 28
    panel = pygame.Rect(left, top, right - left, bottom - top)
    key = (panel.w, panel.h)
    plate = _pause_panel_cache.get(key)
    if plate is None:
        plate = pygame.Surface((panel.w, panel.h), pygame.SRCALPHA)
        pygame.draw.rect(plate, (12, 22, 40, 92), plate.get_rect(), border_radius=18)
        pygame.draw.rect(plate, (*COLOR_ICE_EDGE, 140), plate.get_rect(), 2, border_radius=18)
        # Frost along the top lip of the plate.
        pygame.draw.rect(plate, (*COLOR_FROST, 170), pygame.Rect(16, 4, panel.w - 32, 4), border_radius=2)
        # Warm pin lights at the panel corners. Small, so the pause words stay first.
        for pos in (
            (14, 14),
            (panel.w - 14, 14),
            (14, panel.h - 14),
            (panel.w - 14, panel.h - 14),
        ):
            pygame.draw.circle(plate, COLOR_WARM_LIGHT, pos, 2)
        plate = _prepare_sprite(plate)
        _pause_panel_cache[key] = plate
    surface.blit(plate, panel.topleft)


def decorate_heading(surface, center, width=220) -> None:
    """A thin frost underline under a title. The letters themselves stay as they were."""
    if not is_enabled():
        return
    x, y = center
    left = int(x - width / 2)
    pygame.draw.line(surface, COLOR_ICE_EDGE, (left, y), (left + width, y), 1)
    for offset in range(0, width, 28):
        pygame.draw.circle(surface, COLOR_SNOW, (left + offset, y + 3), 1)


def menu_button_rects(menu):
    return (menu.play_rect, menu.scores_rect, menu.options_rect)


def options_button_rects(options):
    rects = [hit[2] for hit in options.hits]
    rects.append(options.back_rect)
    return rects


def game_over_button_rects(screen):
    rects = [screen.again_rect, screen.menu_rect]
    rects.extend(rect for _slot, _delta, rect in screen.arrows)
    return rects


def pause_ui_rects(pause_menu):
    rects = list(pause_menu.rects.values())
    return rects


# Angular ice shards. Painted once, then blitted as they fly and tumble.
_SHARD_POINTS = (
    ((0, -10), (7, -3), (4, 8), (-6, 5), (-8, -2)),
    ((-2, -9), (8, -4), (6, 6), (-3, 9), (-9, 1)),
    ((1, -8), (9, 0), (2, 9), (-7, 6), (-6, -5)),
    ((-4, -8), (5, -7), (8, 3), (0, 9), (-8, 2)),
    ((0, -11), (6, -1), (3, 7), (-5, 8), (-7, -4)),
    ((-1, -7), (8, -5), (7, 5), (-2, 8), (-9, 0)),
    ((2, -9), (7, 2), (1, 10), (-8, 4), (-5, -6)),
)


def _shard_sprite(shape, angle_index, size):
    key = (int(shape) % SHARD_SHAPES, int(angle_index) % SHARD_ANGLES, int(size))
    cached = _shard_cache.get(key)
    if cached is not None:
        return cached
    extent = int(size) + 4
    sprite = pygame.Surface((extent * 2, extent * 2), pygame.SRCALPHA)
    scale = size / 10.0
    points = []
    for x, y in _SHARD_POINTS[key[0]]:
        points.append((extent + x * scale, extent + y * scale))
    pygame.draw.polygon(sprite, (186, 224, 240, 230), points)
    pygame.draw.polygon(sprite, COLOR_ICE_HIGHLIGHT, points, 2)
    # A bright facet nick so the shard reads as ice, not a flat chip.
    pygame.draw.line(sprite, COLOR_SNOW, points[0], points[2], 1)
    turned = pygame.transform.rotate(sprite, key[1] * (360.0 / SHARD_ANGLES))
    packed = (_prepare_sprite(turned), (turned.get_width() // 2, turned.get_height() // 2))
    return _remember(_shard_cache, _shard_cache_order, key, packed, MAX_SHARD_SPRITES)


def spawn_ice_shatter(position, radius=20) -> None:
    """Break an ice boulder into flying shards and a puff of frost."""
    if not is_enabled():
        return
    radius = max(12.0, float(radius))
    count = 8 if radius < 30 else 11 if radius < 50 else 14
    for _ in range(count):
        if len(_shards) >= MAX_SHARDS:
            break
        angle = _shatter_rng.uniform(0.0, math.tau)
        speed = _shatter_rng.uniform(70.0, 160.0) * (0.85 + radius / 90.0)
        size = _shatter_rng.choice(SHARD_SIZES)
        if radius < 28:
            size = 12
        elif radius < 48 and size == 22:
            size = 17
        _shards.append(
            {
                "x": float(position.x) + math.cos(angle) * radius * 0.25,
                "y": float(position.y) + math.sin(angle) * radius * 0.25,
                "vx": math.cos(angle) * speed,
                "vy": math.sin(angle) * speed,
                "shape": _shatter_rng.randrange(SHARD_SHAPES),
                "angle": _shatter_rng.randrange(SHARD_ANGLES),
                "spin": _shatter_rng.choice((-1, 1)),
                "spin_timer": 0.0,
                "size": size,
                "life": SHATTER_LIFE,
                "max": SHATTER_LIFE,
            }
        )
    burst_from_rock(position, radius)


def update_ice_shatter(dt) -> None:
    if dt <= 0 or not _shards:
        return
    alive = []
    for shard in _shards:
        shard["x"] += shard["vx"] * dt
        shard["y"] += shard["vy"] * dt
        shard["vy"] += 28.0 * dt
        shard["life"] -= dt
        shard["spin_timer"] += dt
        if shard["spin_timer"] >= 0.045:
            shard["spin_timer"] = 0.0
            shard["angle"] = (shard["angle"] + shard["spin"]) % SHARD_ANGLES
        if shard["life"] > 0:
            alive.append(shard)
    _shards[:] = alive


def draw_ice_shatter(surface) -> None:
    if not is_enabled():
        return
    blit = surface.blit
    for shard in _shards:
        sprite, anchor = _shard_sprite(shard["shape"], shard["angle"], shard["size"])
        blit(sprite, (int(shard["x"]) - anchor[0], int(shard["y"]) - anchor[1]))
