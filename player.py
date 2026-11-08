
import pygame
import constants
from circleshape import CircleShape
from shot import Shot
from physics import PhysicsEntity


class Player(CircleShape):
    INVINCIBILITY_DURATION = 2.0

    def __init__(self, x: float, y: float):
        super().__init__(x, y, constants.PLAYER_RADIUS)
        self.rotation = 0.0
        self.shoot_timer = 0.0
        self.invincible = False
        self.invincible_timer = 0.0

        self.physics = PhysicsEntity(x, y, constants.PLAYER_RADIUS)

    def triangle(self) -> list[pygame.Vector2]:
        forward = pygame.Vector2(0, 1).rotate(self.rotation)
        right = pygame.Vector2(0, 1).rotate(self.rotation + 90) * (self.radius / 1.5)
        a = self.position + forward * self.radius
        b = self.position - forward * self.radius - right
        c = self.position - forward * self.radius + right
        return [a, b, c]

    def draw(self, screen: pygame.Surface) -> None:
        if self.invincible and int(self.invincible_timer * 10) % 2 == 0:
            return
        pygame.draw.polygon(screen, "white", self.triangle(), constants.LINE_WIDTH)

    def shoot(self) -> None:
        if self.shoot_timer > 0:
            return
        self.shoot_timer = constants.PLAYER_SHOOT_COOLDOWN_SECONDS
        shot = Shot(self.position.x, self.position.y)
        shot.velocity = pygame.Vector2(0, 1).rotate(self.rotation) * constants.PLAYER_SHOOT_SPEED

    def respawn(self, x: float, y: float) -> None:
        self.physics.position = pygame.Vector2(x, y)
        self.physics.velocity = pygame.Vector2(0, 0)
        self.position = self.physics.position
        self.velocity = self.physics.velocity
        self.rotation = 0.0
        self.invincible = True
        self.invincible_timer = self.INVINCIBILITY_DURATION

    def update(self, dt: float, signals: dict | None = None) -> None:
        self.shoot_timer = max(0.0, self.shoot_timer - dt)

        if self.invincible:
            self.invincible_timer -= dt
            if self.invincible_timer <= 0:
                self.invincible = False

        # Input
        thrust_input = 0.0
        rotate_input = 0.0

        if signals is None:
            keys = pygame.key.get_pressed()
            if keys[pygame.K_a] or keys[pygame.K_LEFT]:
                rotate_input = -1
            if keys[pygame.K_d] or keys[pygame.K_RIGHT]:
                rotate_input = 1
            if keys[pygame.K_w] or keys[pygame.K_UP]:
                thrust_input = 1.0
            if keys[pygame.K_s] or keys[pygame.K_DOWN]:
                thrust_input = -1.0
            if keys[pygame.K_SPACE]:
                self.shoot()
        else:
            if signals.get("rotate_left"):
                rotate_input = -1
            if signals.get("rotate_right"):
                rotate_input = 1
            if signals.get("thrust"):
                thrust_input = 1.0
            if signals.get("shoot"):
                self.shoot()

        # Apply input
        self.rotation += constants.PLAYER_TURN_SPEED * rotate_input * dt
        self.physics.angle = self.rotation
        self.physics.apply_thrust(thrust_input)

        # Step physics
        self.physics.update(dt)
        self.physics.screen_wrap(constants.SCREEN_WIDTH, constants.SCREEN_HEIGHT)

        # Sync
        self.position = self.physics.position
        self.velocity = self.physics.velocity
