import math
import random

import pygame
import constants
from analog_stick import shortest_turn
from audio import play
from circleshape import CircleShape
from shot import Shot


def segment_hits_circle(origin, direction, length, center, radius):
    """True when a circle crosses the beam segment. direction must be a unit vector."""
    offset = center - origin
    along = offset.dot(direction)
    along = max(0.0, min(length, along))
    closest = origin + direction * along
    return closest.distance_to(center) <= radius


class Player(CircleShape):
    INVINCIBILITY_DURATION = 2.0

    def __init__(self, x: int, y: int):
        super().__init__(x, y, constants.PLAYER_RADIUS)
        self.rotation = 0
        self.shoot_timer = 0
        self.invincible = False
        self.invincible_timer = 0.0
        self.thrusting = False
        self.thrust_amount = 0.0
        self.flame_level = 0.0
        self.embers = []
        self.score = 0
        self.beam_energy = 1.0
        self.beam_timer = 0.0
        self.beam_fired = False
        # Filled each frame from the keyboard and the on-screen controls.
        self.touch = {
            "thrust": False,
            "reverse": False,
            "shoot": False,
            "beam": False,
            "rotate_left": False,
            "rotate_right": False,
            "stick_active": False,
            "stick_heading": None,
            "stick_thrust": 0.0,
        }

    def facing(self):
        # Same nose vector the original course used: rotation 0 points down the screen.
        return pygame.Vector2(0, 1).rotate(self.rotation)

    def respawn(self, x, y):
        self.position = pygame.Vector2(x, y)
        self.velocity = pygame.Vector2(0, 0)
        self.rotation = 0
        self.thrusting = False
        self.thrust_amount = 0.0
        self.flame_level = 0.0
        self.embers = []
        self.invincible = True
        self.invincible_timer = Player.INVINCIBILITY_DURATION

    def beam_is_ready(self):
        return self.score >= constants.BEAM_UNLOCK_SCORE and self.beam_energy >= 1.0

    def beam_segment(self):
        origin = self.position + self.facing() * self.radius
        return origin, self.facing(), constants.BEAM_LENGTH

    def draw(self, screen: pygame.Surface) -> None:
        if self.invincible and int(self.invincible_timer * 10) % 2 == 0:
            return
        if self.beam_timer > 0:
            self._draw_beam(screen)
        if self.flame_level > 0.04:
            self._draw_flame(screen)
        pygame.draw.polygon(screen, constants.COLOR_SHIP, self.triangle(), constants.LINE_WIDTH)

    def _draw_flame(self, screen):
        # Plume first, then the original tiny orange dot on top of the nozzle.
        forward = self.facing()
        right = pygame.Vector2(-forward.y, forward.x)
        nozzle = self.position - forward * (self.radius + 4)
        reach = 16 + 52 * self.flame_level
        layers = (
            ((190, 30, 20), 1.00, 7.0),
            (constants.COLOR_FLAME, 0.72, 4.2),
            ((255, 244, 210), 0.42, 2.0),
        )
        for color, length_scale, half_width in layers:
            length = reach * length_scale * random.uniform(0.82, 1.12)
            wide = half_width * self.flame_level * random.uniform(0.75, 1.2)
            tip = nozzle - forward * length + right * random.uniform(-wide, wide) * 0.4
            left = nozzle + right * wide - forward * length * 0.15
            right_pt = nozzle - right * wide - forward * length * 0.2
            pygame.draw.polygon(screen, color, (left, tip, right_pt))
        for ember in self.embers:
            pygame.draw.circle(screen, constants.COLOR_FLAME, ember["pos"], max(1, int(ember["life"] * 3)))
        pygame.draw.circle(screen, constants.COLOR_FLAME, nozzle, 5)

    def _draw_beam(self, screen):
        origin, direction, length = self.beam_segment()
        end = origin + direction * length
        pygame.draw.line(screen, constants.COLOR_BEAM, origin, end, 6)
        pygame.draw.line(screen, constants.COLOR_BEAM_CORE, origin, end, 2)

    def rotate(self, dt: float) -> None:
        self.rotation += constants.PLAYER_TURN_SPEED * dt

    def shoot(self):
        if self.shoot_timer > 0:
            return
        self.shoot_timer = constants.PLAYER_SHOOT_COOLDOWN_SECONDS
        shot = Shot(self.position.x, self.position.y)
        shot.velocity = self.facing() * constants.PLAYER_SHOOT_SPEED
        play("laser")

    def _fire_beam(self):
        # Spend the whole meter so the beam cannot be held down for free.
        self.beam_energy = 0.0
        self.beam_timer = constants.BEAM_VISIBLE_SECONDS
        self.beam_fired = True
        play("laser")

    def update(self, dt: float) -> None:
        keys = pygame.key.get_pressed()
        touch = self.touch
        self.shoot_timer -= dt
        self.beam_fired = False
        if self.beam_timer > 0:
            self.beam_timer = max(0.0, self.beam_timer - dt)

        if self.invincible:
            self.invincible_timer -= dt
            if self.invincible_timer <= 0:
                self.invincible = False

        # The stick is its own path. It never uses the d-pad's on/off flags.
        if touch.get("stick_active"):
            heading = touch.get("stick_heading")
            if heading is not None:
                self._steer_to_heading(heading, dt)
            amount = float(touch.get("stick_thrust") or 0.0)
            self.thrusting = amount > 0
            self.thrust_amount = amount
            if self.thrusting:
                self._accelerate(dt, amount)
            else:
                self._coast(dt)
        else:
            if keys[pygame.K_a] or keys[pygame.K_LEFT] or touch.get("rotate_left"):
                self.rotate(-dt)
            if keys[pygame.K_d] or keys[pygame.K_RIGHT] or touch.get("rotate_right"):
                self.rotate(dt)
            thrusting = keys[pygame.K_w] or keys[pygame.K_UP] or touch.get("thrust")
            reversing = keys[pygame.K_s] or keys[pygame.K_DOWN] or touch.get("reverse")
            # Thrust wins if both are held, so a stuck reverse button cannot cancel the engine.
            self.thrusting = bool(thrusting and not reversing)
            self.thrust_amount = 1.0 if self.thrusting else 0.0
            if self.thrusting:
                self._accelerate(dt, 1.0)
            elif reversing:
                self._brake(dt)
            else:
                self._coast(dt)
        self._update_flame(dt)
        self._clamp_speed()
        self.position += self.velocity * dt

        if self.beam_energy < 1.0:
            self.beam_energy = min(1.0, self.beam_energy + dt / constants.BEAM_RECHARGE_SECONDS)
        self._handle_weapons(keys, touch)

    def _update_flame(self, dt):
        # Rises with the throttle and dies in a fraction of a second after release.
        target = self.thrust_amount if self.thrusting else 0.0
        self.flame_level += (target - self.flame_level) * min(1.0, dt * 14.0)
        if self.flame_level < 0.02:
            self.flame_level = 0.0
            self.embers.clear()
            return
        forward = self.facing()
        alive = []
        for ember in self.embers:
            ember["life"] -= dt
            if ember["life"] <= 0:
                continue
            ember["pos"] -= forward * ember["speed"] * dt
            alive.append(ember)
        # A few specks only. More than this is wasted on a phone.
        if self.thrusting and len(alive) < 4 and random.random() < 0.45:
            right = pygame.Vector2(-forward.y, forward.x)
            alive.append({
                "pos": self.position - forward * (self.radius + 8) + right * random.uniform(-3, 3),
                "speed": random.uniform(40, 90),
                "life": random.uniform(0.08, 0.18),
            })
        self.embers = alive

    def _steer_to_heading(self, target, dt):
        # Shortest way around the circle, faster when the error is larger,
        # never past the target so it cannot oscillate.
        error = shortest_turn(self.rotation, target)
        rate = error * (constants.PLAYER_TURN_SPEED / 180.0)
        if rate > constants.PLAYER_TURN_SPEED:
            rate = constants.PLAYER_TURN_SPEED
        elif rate < -constants.PLAYER_TURN_SPEED:
            rate = -constants.PLAYER_TURN_SPEED
        step = rate * dt
        if abs(step) > abs(error):
            step = error
        self.rotation += step

    def _accelerate(self, dt, amount=1.0):
        forward = self.facing()
        self.velocity += forward * constants.PLAYER_ACCEL * amount * dt
        self._align_to_nose(forward, dt)
        self._damp(constants.PLAYER_THRUST_DAMPING, dt)

    def _align_to_nose(self, forward, dt):
        # Pull the drift toward the direction you are now pointing.
        speed = self.velocity.length()
        if speed <= 1:
            return
        desired = forward * speed
        blend = 1.0 - math.exp(-constants.PLAYER_ALIGN_STRENGTH * dt)
        self.velocity += (desired - self.velocity) * blend

    def _brake(self, dt):
        speed = self.velocity.length()
        if speed > constants.PLAYER_BRAKE_STANDSTILL:
            # Take speed off along the current drift. Capping the drop at `speed`
            # means the brake cannot flip the ship onto the opposite heading.
            drop = min(speed, constants.PLAYER_BRAKE_STRENGTH * dt)
            self.velocity -= self.velocity.normalize() * drop
            return
        forward = self.facing()
        self.velocity -= forward * constants.PLAYER_REVERSE_ACCEL * dt
        backward = self.velocity.dot(forward)
        if backward < -constants.PLAYER_REVERSE_MAX:
            self.velocity -= forward * (backward + constants.PLAYER_REVERSE_MAX)

    def _coast(self, dt):
        # Damping stays off while thrusting so the glide only starts on release.
        self._damp(constants.PLAYER_COAST_DAMPING, dt)

    def _damp(self, damping, dt):
        if damping <= 0 or dt <= 0:
            return
        self.velocity *= math.exp(-damping * dt)

    def _clamp_speed(self):
        if self.velocity.length() > constants.PLAYER_MAX_SPEED:
            self.velocity.scale_to_length(constants.PLAYER_MAX_SPEED)

    def _handle_weapons(self, keys, touch):
        want_shot = keys[pygame.K_SPACE] or touch.get("shoot")
        # B is the keyboard beam key. Space and the FIRE button also fire it
        # once the meter is full, so the phone does not need a second control.
        want_beam = keys[pygame.K_b] or touch.get("beam") or want_shot
        if self.beam_is_ready() and want_beam:
            self._fire_beam()
            return
        if want_shot:
            self.shoot()

    def triangle(self) -> list[pygame.Vector2]:
        forward = self.facing()
        right = pygame.Vector2(0, 1).rotate(self.rotation + 90) * self.radius / 1.5
        a = self.position + forward * self.radius
        b = self.position - forward * self.radius - right
        c = self.position - forward * self.radius + right
        return [a, b, c]
