import pygame
import random
from circleshape import CircleShape
from constants import (
    ASTEROID_MIN_RADIUS,
    COLOR_ASTEROID_LARGE,
    COLOR_ASTEROID_MED,
    COLOR_ASTEROID_SMALL,
    LINE_WIDTH,
    SCREEN_HEIGHT,
    SCREEN_WIDTH,
)
from logger import log_event

min_radius = ASTEROID_MIN_RADIUS

class Asteroid(CircleShape):
    def __init__(self, x: float, y: float, radius: float) -> None:
        super().__init__(x, y, radius)
        # Stable holiday ice pattern. Spawn pose is enough; the rock can drift later.
        self.ice_seed = (
            int(round(x * 100)) * 374761393
            + int(round(y * 100)) * 668265263
            + int(round(radius * 100)) * 1274126177
        ) & 0xFFFFFFFF

    def update(self, dt: float) -> None:
        self.position += self.velocity * dt
        # Off the screen and still heading out. Rocks do not wrap.
        if self._is_leaving():
            self.kill()

    def _is_leaving(self):
        x = self.position.x
        y = self.position.y
        radius = self.radius
        vx = self.velocity.x
        vy = self.velocity.y
        off_left = x + radius < 0
        off_right = x - radius > SCREEN_WIDTH
        off_top = y + radius < 0
        off_bottom = y - radius > SCREEN_HEIGHT
        if not (off_left or off_right or off_top or off_bottom):
            return False
        # A rock that has left but is moving back toward the screen stays.
        if off_left and vx > 0:
            return False
        if off_right and vx < 0:
            return False
        if off_top and vy > 0:
            return False
        if off_bottom and vy < 0:
            return False
        return True

    def color(self):
        if self.radius <= ASTEROID_MIN_RADIUS:
            return COLOR_ASTEROID_SMALL
        if self.radius <= ASTEROID_MIN_RADIUS * 2:
            return COLOR_ASTEROID_MED
        return COLOR_ASTEROID_LARGE

    def draw(self, screen) -> None:
        from holiday_event import draw_frosted_asteroid, is_enabled

        # Holiday frost is paint only. Radius and the hit circle stay the same.
        if is_enabled():
            draw_frosted_asteroid(screen, self)
            return
        pygame.draw.circle(screen, self.color(), self.position, self.radius, LINE_WIDTH)

    def split(self):
        self.kill()
        if self.radius <= ASTEROID_MIN_RADIUS:
            from holiday_event import burst_from_rock

            burst_from_rock(self.position, self.radius)
            return
        log_event("asteroid_split")
        from holiday_event import burst_from_rock

        burst_from_rock(self.position, self.radius)
        random_angle = random.uniform(20, 50)
        vector_one = self.velocity.rotate(random_angle)
        vector_two = self.velocity.rotate(-random_angle)
        new_radius = self.radius - ASTEROID_MIN_RADIUS
        asteroid1 = Asteroid(self.position.x, self.position.y, new_radius)
        asteroid1.velocity = vector_one * 1.2
        asteroid2 = Asteroid(self.position.x, self.position.y, new_radius)
        asteroid2.velocity = vector_two * 1.2

    def score(self, min_radius):
        if self.radius <= min_radius:
            return 100
        elif self.radius <= min_radius * 2:
            return 40
        else:
            return 20
