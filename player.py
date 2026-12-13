import math
import random

import pygame
import constants
from analog_stick import shortest_turn, stick_in_rear_cone
from audio import play, start_beam, stop_beam
from circleshape import CircleShape
from shot import Shot


def segment_hits_circle(origin, direction, length, center, radius):
    """True when a circle crosses the beam segment. direction must be a unit vector."""
    offset = center - origin
    along = offset.dot(direction)
    along = max(0.0, min(length, along))
    closest = origin + direction * along
    return closest.distance_to(center) <= radius


def axis_shifts(min_v, max_v, limit):
    """How many screens to slide a span so the part past an edge is drawn on the other side."""
    if limit <= 0:
        return (0,)
    k_min = math.floor(-max_v / limit) + 1
    k_max = math.ceil((limit - min_v) / limit) - 1
    if k_min > k_max:
        return (0,)
    return tuple(range(k_min, k_max + 1))


def span_offsets(points):
    """Copies of a shape that straddles an edge. (0, 0) is the real position."""
    if not points:
        return (pygame.Vector2(),)
    min_x = min(point.x for point in points)
    max_x = max(point.x for point in points)
    min_y = min(point.y for point in points)
    max_y = max(point.y for point in points)
    xs = axis_shifts(min_x, max_x, constants.SCREEN_WIDTH)
    ys = axis_shifts(min_y, max_y, constants.SCREEN_HEIGHT)
    return tuple(
        pygame.Vector2(kx * constants.SCREEN_WIDTH, ky * constants.SCREEN_HEIGHT)
        for kx in xs
        for ky in ys
    )


class Player(CircleShape):
    INVINCIBILITY_DURATION = constants.RESPAWN_SHIELD_SECONDS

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
        self.fire_mode = "tap"
        self.stick_mode = "flight"
        # Next score that arms the beam. Doubles after each shot. A new ship starts at 2000.
        self.beam_mark = constants.BEAM_UNLOCK_SCORE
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
            "stick_x": 0.0,
            "stick_y": 0.0,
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

    def beam_is_ready(self, score=None):
        # One charge at a time. The beam has to finish before the next one can start.
        if self.beam_timer > 0:
            return False
        if score is None:
            score = self.score
        return score >= self.beam_mark

    def beam_progress(self, score=None):
        """How far the score is from the previous mark to the next one, 0..1."""
        if score is None:
            score = self.score
        previous = self.beam_mark // 2
        if previous < constants.BEAM_UNLOCK_SCORE:
            previous = 0
        span = self.beam_mark - previous
        if span <= 0:
            return 1.0
        return max(0.0, min(1.0, (score - previous) / span))

    def beam_segment(self):
        origin = self.position + self.facing() * self.radius
        return origin, self.facing(), constants.BEAM_LENGTH

    def overlaps(self, other):
        """Hit the real ship, and the copy drawn on the far side while it straddles an edge."""
        reach = self.radius + other.radius
        xs = axis_shifts(
            self.position.x - self.radius,
            self.position.x + self.radius,
            constants.SCREEN_WIDTH,
        )
        ys = axis_shifts(
            self.position.y - self.radius,
            self.position.y + self.radius,
            constants.SCREEN_HEIGHT,
        )
        for kx in xs:
            for ky in ys:
                center = pygame.Vector2(
                    self.position.x + kx * constants.SCREEN_WIDTH,
                    self.position.y + ky * constants.SCREEN_HEIGHT,
                )
                if center.distance_to(other.position) <= reach:
                    return True
        return False

    def beam_hits(self, other):
        """The beam uses the wrapped nose, including the copy that continues past an edge."""
        origin, direction, length = self.beam_segment()
        end = origin + direction * length
        for offset in span_offsets((origin, end)):
            if segment_hits_circle(origin + offset, direction, length, other.position, other.radius):
                return True
        return False

    def draw(self, screen: pygame.Surface) -> None:
        if self.invincible and int(self.invincible_timer * 10) % 2 == 0:
            return
        parts = None
        nozzle = None
        if self.flame_level > 0.04:
            parts, nozzle = self._flame_parts()
        points = list(self.triangle())
        if parts is not None:
            for _color, shape in parts:
                points.extend(shape)
            points.extend(ember["pos"] for ember in self.embers)
        # One plume, then the same pixels shifted. A second random pass would not match.
        for offset in span_offsets(points):
            if parts is not None:
                self._draw_flame(screen, offset, parts, nozzle)
            pygame.draw.polygon(screen, constants.COLOR_SHIP, self.triangle(offset), constants.LINE_WIDTH)
        if self.beam_timer > 0:
            origin, direction, length = self.beam_segment()
            end = origin + direction * length
            for offset in span_offsets((origin, end)):
                self._draw_beam(screen, offset)

    def _flame_parts(self):
        forward = self.facing()
        right = pygame.Vector2(-forward.y, forward.x)
        nozzle = self.position - forward * (self.radius + 4)
        reach = 16 + 52 * self.flame_level
        layers = (
            ((190, 30, 20), 1.00, 7.0),
            (constants.COLOR_FLAME, 0.72, 4.2),
            ((255, 244, 210), 0.42, 2.0),
        )
        parts = []
        for color, length_scale, half_width in layers:
            length = reach * length_scale * random.uniform(0.82, 1.12)
            wide = half_width * self.flame_level * random.uniform(0.75, 1.2)
            tip = nozzle - forward * length + right * random.uniform(-wide, wide) * 0.4
            left = nozzle + right * wide - forward * length * 0.15
            right_pt = nozzle - right * wide - forward * length * 0.2
            parts.append((color, (left, tip, right_pt)))
        return parts, nozzle

    def _draw_flame(self, screen, offset, parts, nozzle):
        # Plume first, then the original tiny orange dot on top of the nozzle.
        for color, shape in parts:
            pygame.draw.polygon(screen, color, [point + offset for point in shape])
        for ember in self.embers:
            pygame.draw.circle(
                screen, constants.COLOR_FLAME, ember["pos"] + offset, max(1, int(ember["life"] * 3))
            )
        pygame.draw.circle(screen, constants.COLOR_FLAME, nozzle + offset, 5)

    def _draw_beam(self, screen, offset=None):
        if offset is None:
            offset = pygame.Vector2()
        from text_effects import rainbow_rgb

        origin, direction, length = self.beam_segment()
        origin = origin + offset
        # Same moving hue as the title. A handful of strips, not a pixel shader.
        shift = (pygame.time.get_ticks() / 1000.0 * 0.4) % 1.0
        strips = 24
        for index in range(strips):
            start = index / strips
            stop = (index + 1) / strips
            color = rainbow_rgb(start + shift)
            pygame.draw.line(
                screen,
                color,
                origin + direction * (length * start),
                origin + direction * (length * stop),
                constants.BEAM_WIDTH,
            )
        end = origin + direction * length
        pygame.draw.line(screen, (255, 255, 255), origin, end, constants.BEAM_CORE_WIDTH)

    def rotate(self, dt: float) -> None:
        self.rotation += constants.PLAYER_TURN_SPEED * dt

    def shoot(self):
        # Classic mode. Tap mode does not use this timer.
        if self.shoot_timer > 0:
            return
        self.shoot_timer = constants.PLAYER_SHOOT_COOLDOWN_SECONDS
        self._emit_shot()

    def _emit_shot(self):
        shot = Shot(self.position.x, self.position.y)
        shot.velocity = self.facing() * constants.PLAYER_SHOOT_SPEED
        play("laser")

    def _fire_beam(self):
        # One press. It stays on for the full visible time, and a second press does nothing.
        self.beam_timer = constants.BEAM_VISIBLE_SECONDS
        self.beam_fired = True
        # Step the next charge past the score so extra points are not saved up as charges.
        self.beam_mark *= 2
        while self.beam_mark <= self.score:
            self.beam_mark *= 2
        play("laser")
        start_beam()

    def update(self, dt: float) -> None:
        keys = pygame.key.get_pressed()
        touch = self.touch
        self.shoot_timer -= dt
        self.beam_fired = False
        if self.beam_timer > 0:
            self.beam_timer = max(0.0, self.beam_timer - dt)
            if self.beam_timer <= 0:
                stop_beam()

        if self.invincible:
            self.invincible_timer -= dt
            if self.invincible_timer <= 0:
                self.invincible = False

        # The stick is its own path. It never uses the d-pad's on/off flags.
        if touch.get("stick_active") and self.stick_mode == "heading":
            heading = touch.get("stick_heading")
            amount = float(touch.get("stick_thrust") or 0.0)
            # Pulling the stick straight behind the nose brakes. It does not spin the ship.
            if heading is not None and amount > 0 and stick_in_rear_cone(self.rotation, heading):
                self.thrusting = False
                self.thrust_amount = 0.0
                self._brake(dt, amount)
            else:
                if heading is not None:
                    self._steer_to_heading(heading, dt)
                self.thrusting = amount > 0
                self.thrust_amount = amount
                if self.thrusting:
                    self._accelerate(dt, amount)
                else:
                    self._coast(dt)
        elif touch.get("stick_active"):
            # Flight stick: up the screen is always forward, whatever the nose is doing.
            self._flight_stick(touch, dt)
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
        # The old ship flew off and stayed off. Wrapping keeps the same velocity.
        self._wrap_to_screen()

        self._handle_weapons(keys, touch)

    def _wrap_to_screen(self):
        """Center comes back on the opposite edge. x and y wrap on their own.

        A jump of several screens still lands in the right place. Velocity,
        heading, and drift are not touched. Embers take the same jump so the
        plume stays on the nozzle instead of stretching across the frame.
        """
        width = constants.SCREEN_WIDTH
        height = constants.SCREEN_HEIGHT
        raw_x = self.position.x
        raw_y = self.position.y
        self.position.x = raw_x % width
        self.position.y = raw_y % height
        dx = self.position.x - raw_x
        dy = self.position.y - raw_y
        if dx == 0.0 and dy == 0.0:
            return
        for ember in self.embers:
            ember["pos"].x += dx
            ember["pos"].y += dy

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

    def _flight_stick(self, touch, dt):
        # +x turns clockwise. +y is away from the player and thrusts forward.
        x_axis = float(touch.get("stick_x") or 0.0)
        y_axis = float(touch.get("stick_y") or 0.0)
        self.rotation += x_axis * constants.PLAYER_TURN_SPEED * dt
        if y_axis > 0:
            self.thrusting = True
            self.thrust_amount = y_axis
            self._accelerate(dt, y_axis)
        elif y_axis < 0:
            self.thrusting = False
            self.thrust_amount = 0.0
            self._brake(dt, -y_axis)
        else:
            self.thrusting = False
            self.thrust_amount = 0.0
            self._coast(dt)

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

    def _brake(self, dt, amount=1.0):
        # amount 1 matches the d-pad. A lighter stick pull is the same brake, scaled down.
        amount = max(0.0, min(1.0, float(amount)))
        if amount <= 0 or dt <= 0:
            return
        speed = self.velocity.length()
        if speed > constants.PLAYER_BRAKE_STANDSTILL:
            # Take speed off along the current drift. Capping the drop at `speed`
            # means the brake cannot flip the ship onto the opposite heading.
            drop = min(speed, constants.PLAYER_BRAKE_STRENGTH * amount * dt)
            self.velocity -= self.velocity.normalize() * drop
            return
        forward = self.facing()
        self.velocity -= forward * constants.PLAYER_REVERSE_ACCEL * amount * dt
        backward = self.velocity.dot(forward)
        limit = constants.PLAYER_REVERSE_MAX * amount
        if backward < -limit:
            self.velocity -= forward * (backward + limit)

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
        # B is the keyboard beam key. Space and the FIRE button also fire it
        # once the meter is full, so the phone does not need a second control.
        if self.fire_mode == "classic":
            want_shot = keys[pygame.K_SPACE] or touch.get("shoot")
            want_beam = keys[pygame.K_b] or touch.get("beam") or want_shot
            if self.beam_is_ready() and want_beam:
                self._fire_beam()
                return
            if want_shot:
                self.shoot()
            return
        # Tap mode: each press counted this frame is one shot. Holding adds none.
        taps = int(touch.get("shoot_taps") or 0)
        want_beam = keys[pygame.K_b] or touch.get("beam") or taps > 0
        if self.beam_is_ready() and want_beam:
            self._fire_beam()
            return
        for _press in range(taps):
            self._emit_shot()

    def triangle(self, offset=None) -> list[pygame.Vector2]:
        forward = self.facing()
        right = pygame.Vector2(0, 1).rotate(self.rotation + 90) * self.radius / 1.5
        base = self.position if offset is None else self.position + offset
        a = base + forward * self.radius
        b = base - forward * self.radius - right
        c = base - forward * self.radius + right
        return [a, b, c]
