import pygame
import constants
from audio import play
from circleshape import CircleShape
from shot import Shot


class Player(CircleShape):
    INVINCIBILITY_DURATION = 2.0

    def __init__(self, x: int, y: int):
        super().__init__(x, y, constants.PLAYER_RADIUS)
        self.rotation = 0
        self.shoot_timer = 0
        self.invincible = False
        self.invincible_timer = 0.0
        # Filled each frame from the keyboard and the on-screen controls.
        self.touch = {
            "thrust": False,
            "reverse": False,
            "shoot": False,
            "rotate_left": False,
            "rotate_right": False,
        }

    def respawn(self, x, y):
        self.position = pygame.Vector2(x, y)
        self.velocity = pygame.Vector2(0, 0)
        self.rotation = 0
        self.invincible = True
        self.invincible_timer = Player.INVINCIBILITY_DURATION

    def draw(self, screen: pygame.Surface) -> None:
        if self.invincible and int(self.invincible_timer * 10) % 2 == 0:
            return
        pygame.draw.polygon(screen, "white", self.triangle(), constants.LINE_WIDTH)

    def rotate(self, dt: float) -> None:
        self.rotation += constants.PLAYER_TURN_SPEED * dt

    def move(self, dt: float) -> None:
        unit_vector = pygame.Vector2(0, 1)
        rotated_vector = unit_vector.rotate(self.rotation)
        rotated_with_speed_vector = rotated_vector * constants.PLAYER_SPEED * dt
        self.position += rotated_with_speed_vector

    def shoot(self):
        if self.shoot_timer > 0:
            return
        self.shoot_timer = constants.PLAYER_SHOOT_COOLDOWN_SECONDS
        shot = Shot(self.position.x, self.position.y)
        direction = pygame.Vector2(0, 1).rotate(self.rotation)
        shot.velocity = direction * constants.PLAYER_SHOOT_SPEED
        play("laser")

    def update(self, dt: float) -> None:
        keys = pygame.key.get_pressed()
        touch = self.touch
        self.shoot_timer -= dt

        if self.invincible:
            self.invincible_timer -= dt
            if self.invincible_timer <= 0:
                self.invincible = False

        if keys[pygame.K_a] or keys[pygame.K_LEFT] or touch.get("rotate_left"):
            self.rotate(-dt)
        if keys[pygame.K_d] or keys[pygame.K_RIGHT] or touch.get("rotate_right"):
            self.rotate(dt)
        if keys[pygame.K_w] or keys[pygame.K_UP] or touch.get("thrust"):
            self.move(dt)
        if keys[pygame.K_s] or keys[pygame.K_DOWN] or touch.get("reverse"):
            self.move(-dt)
        if keys[pygame.K_SPACE] or touch.get("shoot"):
            self.shoot()

    def triangle(self) -> list[pygame.Vector2]:
        forward = pygame.Vector2(0, 1).rotate(self.rotation)
        right = pygame.Vector2(0, 1).rotate(self.rotation + 90) * self.radius / 1.5
        a = self.position + forward * self.radius
        b = self.position - forward * self.radius - right
        c = self.position - forward * self.radius + right
        return [a, b, c]
