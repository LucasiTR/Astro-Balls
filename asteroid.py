import pygame
import random
from circleshape import CircleShape
from constants import (
    ASTEROID_MIN_RADIUS,
    COLOR_ASTEROID_LARGE,
    COLOR_ASTEROID_MED,
    COLOR_ASTEROID_SMALL,
    LINE_WIDTH,
)
from logger import log_event

min_radius = ASTEROID_MIN_RADIUS

class Asteroid(CircleShape):
    def __init__(self, x: float, y: float, radius: float) -> None:
        super().__init__(x, y, radius)

    def update(self, dt: float) -> None:
        self.position += self.velocity * dt

    def color(self):
        if self.radius <= ASTEROID_MIN_RADIUS:
            return COLOR_ASTEROID_SMALL
        if self.radius <= ASTEROID_MIN_RADIUS * 2:
            return COLOR_ASTEROID_MED
        return COLOR_ASTEROID_LARGE

    def draw(self, screen) -> None:
        pygame.draw.circle(screen, self.color(), self.position, self.radius, LINE_WIDTH)

    def split(self):
        self.kill()
        if self.radius <= ASTEROID_MIN_RADIUS:
            return
        log_event("asteroid_split")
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
