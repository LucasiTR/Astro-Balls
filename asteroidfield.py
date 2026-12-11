import random
from collections.abc import Callable

import pygame
from asteroid import Asteroid
from constants import *

Edge = tuple[pygame.Vector2, Callable[[float], pygame.Vector2]]


class AsteroidField(pygame.sprite.Sprite):
    containers: pygame.sprite.Group

    edges: list[Edge] = [
        (
            pygame.Vector2(1, 0),
            lambda y: pygame.Vector2(-ASTEROID_MAX_RADIUS, y * SCREEN_HEIGHT),
        ),
        (
            pygame.Vector2(-1, 0),
            lambda y: pygame.Vector2(
                SCREEN_WIDTH + ASTEROID_MAX_RADIUS, y * SCREEN_HEIGHT
            ),
        ),
        (
            pygame.Vector2(0, 1),
            lambda x: pygame.Vector2(x * SCREEN_WIDTH, -ASTEROID_MAX_RADIUS),
        ),
        (
            pygame.Vector2(0, -1),
            lambda x: pygame.Vector2(
                x * SCREEN_WIDTH, SCREEN_HEIGHT + ASTEROID_MAX_RADIUS
            ),
        ),
    ]

    def __init__(self) -> None:
        pygame.sprite.Sprite.__init__(self, self.containers)
        self.spawn_timer = 0.0
        # Medium defaults. Options can replace these before the round starts.
        self.spawn_rate = ASTEROID_SPAWN_RATE_SECONDS
        self.speed_min = 40
        self.speed_max = 100
        self.max_rocks = 12
        # For a second after respawn, don't throw a rock at the ship.
        self.guard_timer = 0.0
        self.guard_position = None

    def spawn(
        self, radius: float, position: pygame.Vector2, velocity: pygame.Vector2
    ) -> None:
        asteroid = Asteroid(position.x, position.y, radius)
        asteroid.velocity = velocity

    def rock_count(self) -> int:
        groups = getattr(Asteroid, "containers", None)
        if groups is None:
            return 0
        if not isinstance(groups, tuple):
            groups = (groups,)
        return sum(1 for sprite in groups[0] if isinstance(sprite, Asteroid))

    def update(self, dt: float) -> None:
        if self.guard_timer > 0:
            self.guard_timer = max(0.0, self.guard_timer - dt)
        self.spawn_timer += dt
        if self.spawn_timer > self.spawn_rate:
            self.spawn_timer = 0
            if self.rock_count() >= self.max_rocks:
                return
            kind = random.randint(1, ASTEROID_KINDS)
            radius = ASTEROID_MIN_RADIUS * kind
            for _try in range(6):
                edge = random.choice(self.edges)
                speed = random.randint(self.speed_min, self.speed_max)
                velocity = edge[0] * speed
                velocity = velocity.rotate(random.randint(-30, 30))
                position = edge[1](random.uniform(0, 1))
                if self.guard_timer > 0 and self.guard_position is not None:
                    if spawn_threatens_ship(position, velocity, self.guard_position):
                        continue
                self.spawn(radius, position, velocity)
                return


def nearest_edges(ship_pos):
    """Edges closest to the ship. A centered ship is nearest the top and bottom."""
    dists = {
        "left": ship_pos.x,
        "right": SCREEN_WIDTH - ship_pos.x,
        "top": ship_pos.y,
        "bottom": SCREEN_HEIGHT - ship_pos.y,
    }
    nearest = min(dists.values())
    return {name for name, dist in dists.items() if dist <= nearest + 1.0}


def spawn_edge_name(position):
    if position.x < 0:
        return "left"
    if position.x > SCREEN_WIDTH:
        return "right"
    if position.y < 0:
        return "top"
    return "bottom"


def spawn_threatens_ship(position, velocity, ship_pos):
    """True if this spawn is on the nearest edge, or flying straight at the ship."""
    if spawn_edge_name(position) in nearest_edges(ship_pos):
        return True
    to_ship = ship_pos - position
    if velocity.length_squared() < 1 or to_ship.length_squared() < 1:
        return False
    return abs(velocity.angle_to(to_ship)) <= RESPAWN_AIM_DEGREES


def spawn_blocked(rocks, center, radius):
    for rock in rocks:
        if rock.position.distance_to(center) < radius + rock.radius:
            return True
    return False


def nudge_spawn_rocks(rocks, center, dt):
    """Ease rocks out of the landing circle. A shove, not a teleport."""
    for rock in rocks:
        offset = rock.position - center
        dist = offset.length()
        need = RESPAWN_SAFE_RADIUS + rock.radius
        if dist >= need:
            continue
        if dist < 1:
            offset = pygame.Vector2(1, 0)
            dist = 1
        direction = offset / dist
        rock.position += direction * min(need - dist, 120.0 * dt)
        rock.velocity += direction * 40.0 * dt
