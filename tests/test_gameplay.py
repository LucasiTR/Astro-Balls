import json
import os
import tempfile
import unittest

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

import pygame
from asteroid import Asteroid
from asteroidfield import AsteroidField
from backgrounds import unlocked_backgrounds
from constants import (
    ASTEROID_MIN_RADIUS,
    PLAYER_BRAKE_STRENGTH,
    PLAYER_MAX_SPEED,
    PLAYER_TURN_SPEED,
    SCREEN_HEIGHT,
    SCREEN_WIDTH,
)
from controls import TouchController
from main import begin_round, format_fps
from main_menu import MainMenu, load_font
from player import Player
from shot import Shot
from viewport import event_logical_pos, fit_rect

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def setUpModule():
    pygame.init()
    pygame.display.set_mode((SCREEN_WIDTH, SCREEN_HEIGHT))


class CircleShapeTests(unittest.TestCase):
    def test_overlap_and_miss(self):
        Asteroid.containers = pygame.sprite.Group()
        left = Asteroid(0, 0, 10)
        right = Asteroid(15, 0, 10)
        far = Asteroid(100, 0, 10)
        self.assertTrue(left.collides_with(right))
        self.assertFalse(left.collides_with(far))

    def test_import_does_not_dump_the_zen_of_python(self):
        import contextlib
        import importlib
        import io

        import circleshape

        buffer = io.StringIO()
        with contextlib.redirect_stdout(buffer):
            importlib.reload(circleshape)
        self.assertNotIn("Zen of Python", buffer.getvalue())


class AsteroidTests(unittest.TestCase):
    def setUp(self):
        self.group = pygame.sprite.Group()
        Asteroid.containers = (self.group,)

    def test_score_by_size(self):
        small = Asteroid(0, 0, ASTEROID_MIN_RADIUS)
        medium = Asteroid(0, 0, ASTEROID_MIN_RADIUS * 2)
        large = Asteroid(0, 0, ASTEROID_MIN_RADIUS * 3)
        self.assertEqual(small.score(ASTEROID_MIN_RADIUS), 100)
        self.assertEqual(medium.score(ASTEROID_MIN_RADIUS), 40)
        self.assertEqual(large.score(ASTEROID_MIN_RADIUS), 20)

    def test_split_replaces_a_large_rock_with_two_smaller_ones(self):
        rock = Asteroid(50, 50, ASTEROID_MIN_RADIUS * 3)
        rock.velocity = pygame.Vector2(40, 0)
        rock.split()
        self.assertNotIn(rock, self.group)
        children = [sprite for sprite in self.group if sprite.radius == ASTEROID_MIN_RADIUS * 2]
        self.assertEqual(len(children), 2)

    def test_smallest_rock_is_only_removed(self):
        rock = Asteroid(50, 50, ASTEROID_MIN_RADIUS)
        rock.split()
        self.assertEqual(len(self.group), 0)


class PlayerTests(unittest.TestCase):
    def setUp(self):
        self.updatable = pygame.sprite.Group()
        self.drawable = pygame.sprite.Group()
        self.shots = pygame.sprite.Group()
        Player.containers = (self.updatable, self.drawable)
        Shot.containers = (self.shots,)

    def _thrust(self, player, seconds):
        player.touch["thrust"] = True
        steps = max(1, int(seconds / (1 / 60)))
        for _ in range(steps):
            player.update(1 / 60)
        player.touch["thrust"] = False

    def test_thrust_follows_the_nose(self):
        player = Player(400, 200)
        nose = player.triangle()[0] - player.position
        self._thrust(player, 1.0)
        delta = player.position - pygame.Vector2(400, 200)
        self.assertGreater(delta.dot(nose), 0)
        self.assertGreater(player.velocity.dot(nose), 0)
        self.assertLessEqual(player.velocity.length(), PLAYER_MAX_SPEED + 1e-4)

    def test_touch_thrust_uses_the_same_direction(self):
        player = Player(400, 200)
        self._thrust(player, 0.5)
        self.assertGreater(player.velocity.y, 0)
        self.assertAlmostEqual(player.velocity.x, 0, delta=1)

    def test_keyboard_thrust_uses_the_same_direction(self):
        player = Player(400, 200)
        original = pygame.key.get_pressed

        class Held:
            def __getitem__(self, key):
                return 1 if key == pygame.K_w else 0

        pygame.key.get_pressed = lambda: Held()
        try:
            for _ in range(30):
                player.update(1 / 60)
        finally:
            pygame.key.get_pressed = original
        self.assertGreater(player.velocity.y, 0)

    def test_coast_slows_without_stopping_instantly(self):
        player = Player(400, 200)
        self._thrust(player, 2.0)
        speed = player.velocity.length()
        self.assertGreater(speed, 50)
        player.update(1 / 60)
        after_one_frame = player.velocity.length()
        self.assertLess(after_one_frame, speed)
        self.assertGreater(after_one_frame, speed * 0.9)
        for _ in range(18):
            player.update(1 / 60)
        self.assertGreater(player.velocity.length(), speed * 0.5)

    def test_brake_reduces_speed_without_reversing(self):
        player = Player(400, 200)
        player.velocity = pygame.Vector2(0, 200)
        player.touch["reverse"] = True
        player.update(0.2)
        self.assertLess(player.velocity.y, 200)
        self.assertGreater(player.velocity.y, 0)
        # A long brake still must not flip the drift backward.
        player.velocity = pygame.Vector2(0, 80)
        player.update(2.0)
        self.assertGreaterEqual(player.velocity.y, 0)
        self.assertLess(player.velocity.length(), 80)

    def test_top_speed_is_respected(self):
        player = Player(400, 200)
        self._thrust(player, 8.0)
        self.assertAlmostEqual(player.velocity.length(), PLAYER_MAX_SPEED, delta=1.0)
        self.assertLessEqual(player.velocity.length(), PLAYER_MAX_SPEED + 1e-4)
        # Brake strength is a real deceleration, not zero.
        self.assertGreater(PLAYER_BRAKE_STRENGTH, 0)

    def test_shoot_cooldown_and_direction(self):
        player = Player(200, 200)
        player.shoot()
        player.shoot()
        self.assertEqual(len(self.shots), 1)
        shot = next(iter(self.shots))
        self.assertGreater(shot.velocity.y, 0)
        self.assertAlmostEqual(shot.velocity.x, 0)
        player.shoot_timer = 0
        player.shoot()
        self.assertEqual(len(self.shots), 2)

    def test_tap_fire_is_one_shot_per_press_and_classic_holds(self):
        player = Player(200, 200)
        self.assertEqual(player.fire_mode, "tap")
        player.touch["shoot_taps"] = 2
        player.touch["shoot"] = True
        player.update(1 / 60)
        self.assertEqual(len(self.shots), 2)
        player.touch["shoot_taps"] = 0
        player.update(0.5)
        self.assertEqual(len(self.shots), 2)

        classic = Player(200, 200)
        classic.fire_mode = "classic"
        classic.touch["shoot"] = True
        classic.touch["shoot_taps"] = 5
        classic.update(0.05)
        self.assertEqual(len(self.shots), 3)
        classic.update(0.05)
        self.assertEqual(len(self.shots), 3)
        classic.shoot_timer = 0
        classic.update(0.05)
        self.assertEqual(len(self.shots), 4)


class RoundSetupTests(unittest.TestCase):
    def test_player_joins_the_draw_and_update_groups(self):
        updatable = pygame.sprite.Group()
        drawable = pygame.sprite.Group()
        shots = pygame.sprite.Group()
        asteroids = pygame.sprite.Group()
        player = begin_round(updatable, drawable, shots, asteroids)
        self.assertIn(player, drawable)
        self.assertIn(player, updatable)
        self.assertTrue(any(isinstance(sprite, AsteroidField) for sprite in updatable))


class ViewportTests(unittest.TestCase):
    def test_same_size_window_is_unscaled(self):
        dest = fit_rect((SCREEN_WIDTH, SCREEN_HEIGHT))
        self.assertEqual(dest, pygame.Rect(0, 0, SCREEN_WIDTH, SCREEN_HEIGHT))

    def test_square_window_letterboxes(self):
        dest = fit_rect((1000, 1000))
        self.assertEqual(dest.w, 1000)
        self.assertLess(dest.h, 1000)
        self.assertGreater(dest.y, 0)
        center = event_logical_pos(
            pygame.event.Event(pygame.MOUSEBUTTONDOWN, pos=dest.center, button=1),
            (1000, 1000),
            dest,
        )
        self.assertAlmostEqual(center[0], SCREEN_WIDTH / 2, delta=2)
        self.assertAlmostEqual(center[1], SCREEN_HEIGHT / 2, delta=2)
        self.assertIsNone(
            event_logical_pos(
                pygame.event.Event(pygame.MOUSEBUTTONDOWN, pos=(10, 10), button=1),
                (1000, 1000),
                dest,
            )
        )


class TouchTests(unittest.TestCase):
    def setUp(self):
        self.touch = TouchController()
        self.window = (SCREEN_WIDTH, SCREEN_HEIGHT)
        self.dest = fit_rect(self.window)
        self.assertIn("process_events", TouchController.__dict__)
        self.assertIn("draw", TouchController.__dict__)

    def test_fire_button_and_stick(self):
        fire = self.touch.fire_center
        signals = self.touch.process_events(
            [pygame.event.Event(pygame.MOUSEBUTTONDOWN, pos=fire, button=1)],
            self.window,
            self.dest,
        )
        self.assertTrue(signals["shoot"])
        self.touch.process_events(
            [pygame.event.Event(pygame.MOUSEBUTTONUP, pos=fire, button=1)],
            self.window,
            self.dest,
        )
        from analog_stick import shortest_turn, stick_offset

        # A modest push to the left is a heading, not a full "turn left" switch.
        left_dx, left_dy = stick_offset(90, self.touch.joy_radius * 0.35)
        left = (self.touch.joy_center[0] + left_dx, self.touch.joy_center[1] + left_dy)
        signals = self.touch.process_events(
            [pygame.event.Event(pygame.MOUSEBUTTONDOWN, pos=left, button=1)],
            self.window,
            self.dest,
        )
        self.assertTrue(signals["stick_active"])
        self.assertFalse(signals["rotate_left"])
        self.assertFalse(signals["rotate_right"])
        self.assertFalse(signals["shoot"])
        self.assertAlmostEqual(shortest_turn(signals["stick_heading"], 90), 0, places=3)
        self.assertGreater(signals["stick_thrust"], 0)
        self.assertLess(signals["stick_thrust"], 0.4)
        self.assertEqual(signals["shoot_taps"], 0)

    def test_fire_taps_count_while_the_stick_is_held(self):
        from analog_stick import stick_offset

        stick_dx, stick_dy = stick_offset(40, self.touch.joy_radius * 0.7)
        stick = (
            self.touch.joy_center[0] + stick_dx,
            self.touch.joy_center[1] + stick_dy,
        )
        fire = self.touch.fire_center

        def finger(kind, finger_id, pos):
            return pygame.event.Event(
                kind,
                finger_id=finger_id,
                x=pos[0] / SCREEN_WIDTH,
                y=pos[1] / SCREEN_HEIGHT,
                dx=0,
                dy=0,
            )

        signals = self.touch.process_events(
            [
                finger(pygame.FINGERDOWN, 1, stick),
                finger(pygame.FINGERDOWN, 2, fire),
                finger(pygame.FINGERUP, 2, fire),
                finger(pygame.FINGERDOWN, 2, fire),
            ],
            self.window,
            self.dest,
        )
        self.assertTrue(signals["stick_active"])
        self.assertEqual(signals["shoot_taps"], 2)
        held = self.touch.process_events([], self.window, self.dest)
        self.assertTrue(held["stick_active"])
        self.assertEqual(held["shoot_taps"], 0)
        self.assertTrue(held["shoot"])

    def test_finger_thrust_button(self):
        center = self.touch.thrust_center
        event = pygame.event.Event(
            pygame.FINGERDOWN,
            finger_id=3,
            x=center[0] / SCREEN_WIDTH,
            y=center[1] / SCREEN_HEIGHT,
            dx=0,
            dy=0,
        )
        signals = self.touch.process_events([event], self.window, self.dest)
        self.assertTrue(signals["thrust"])

    def test_dpad_sets_the_same_flags(self):
        self.touch.set_style("dpad")
        signals = self.touch.process_events(
            [pygame.event.Event(pygame.MOUSEBUTTONDOWN, pos=self.touch.dpad["left"], button=1)],
            self.window,
            self.dest,
        )
        self.assertTrue(signals["rotate_left"])
        self.assertFalse(signals["rotate_right"])
        self.assertFalse(signals["thrust"])
        self.touch.process_events(
            [pygame.event.Event(pygame.MOUSEBUTTONUP, pos=self.touch.dpad["left"], button=1)],
            self.window,
            self.dest,
        )
        signals = self.touch.process_events(
            [pygame.event.Event(pygame.MOUSEBUTTONDOWN, pos=self.touch.dpad["thrust"], button=1)],
            self.window,
            self.dest,
        )
        self.assertTrue(signals["thrust"])
        signals = self.touch.process_events(
            [
                pygame.event.Event(pygame.MOUSEBUTTONUP, pos=self.touch.dpad["thrust"], button=1),
                pygame.event.Event(pygame.MOUSEBUTTONDOWN, pos=self.touch.dpad["reverse"], button=1),
            ],
            self.window,
            self.dest,
        )
        self.assertTrue(signals["reverse"])
        self.assertFalse(signals["thrust"])
        signals = self.touch.process_events(
            [
                pygame.event.Event(pygame.MOUSEBUTTONUP, pos=self.touch.dpad["reverse"], button=1),
                pygame.event.Event(pygame.MOUSEBUTTONDOWN, pos=self.touch.dpad["right"], button=1),
            ],
            self.window,
            self.dest,
        )
        self.assertTrue(signals["rotate_right"])


class BeamTests(unittest.TestCase):
    def setUp(self):
        self.group = pygame.sprite.Group()
        Asteroid.containers = (self.group,)
        Player.containers = pygame.sprite.Group()
        Shot.containers = pygame.sprite.Group()

    def test_beam_unlocks_at_2000_and_hits_along_its_line(self):
        from player import segment_hits_circle

        player = Player(200, 200)
        player.score = 1999
        self.assertFalse(player.beam_is_ready())
        player.score = 2000
        self.assertTrue(player.beam_is_ready())
        ahead = Asteroid(200, 400, ASTEROID_MIN_RADIUS * 2)
        aside = Asteroid(520, 400, ASTEROID_MIN_RADIUS)
        origin, direction, length = player.beam_segment()
        self.assertTrue(segment_hits_circle(origin, direction, length, ahead.position, ahead.radius))
        self.assertFalse(segment_hits_circle(origin, direction, length, aside.position, aside.radius))
        # A FIRE press this frame. Tap mode counts presses, not a held flag.
        player.touch["shoot_taps"] = 1
        player.update(1 / 60)
        self.assertTrue(player.beam_fired)
        self.assertGreater(player.beam_timer, 4.5)
        self.assertEqual(player.beam_mark, 4000)
        self.assertFalse(player.beam_is_ready())

    def test_beam_marks_double_and_do_not_bank(self):
        player = Player(100, 100)
        self.assertEqual(player.beam_mark, 2000)
        marks = []
        for score in (2000, 4000, 8000, 16000):
            player.score = score
            player.beam_timer = 0
            self.assertTrue(player.beam_is_ready())
            player.touch["shoot_taps"] = 1
            player.update(1 / 60)
            player.touch["shoot_taps"] = 0
            marks.append(player.beam_mark)
            self.assertFalse(player.beam_is_ready())
        self.assertEqual(marks, [4000, 8000, 16000, 32000])
        # Points saved up before the shot skip ahead instead of stacking charges.
        loaded = Player(100, 100)
        loaded.score = 9000
        self.assertTrue(loaded.beam_is_ready())
        loaded.touch["shoot_taps"] = 1
        loaded.update(1 / 60)
        self.assertEqual(loaded.beam_mark, 16000)
        loaded.beam_timer = 0
        loaded.score = 12000
        self.assertFalse(loaded.beam_is_ready())
        loaded.score = 16000
        self.assertTrue(loaded.beam_is_ready())
        # A new ship starts over. Respawn keeps the mark from this run.
        self.assertEqual(Player(0, 0).beam_mark, 2000)
        loaded.respawn(50, 50)
        self.assertEqual(loaded.beam_mark, 16000)

    def test_beam_hits_every_frame_and_deletes_the_rock(self):
        from main import apply_beam

        player = Player(400, 300)
        player.score = 2000
        player.touch["shoot_taps"] = 1
        player.update(1 / 60)
        player.touch["shoot_taps"] = 0
        # Beside the nose. Rotation 0 points down, so this rock is not in the beam yet.
        rock = Asteroid(560, 300, ASTEROID_MIN_RADIUS * 3)
        self.assertEqual(len(self.group), 1)
        explosions = []
        score = apply_beam(player, self.group, explosions, player.score)
        self.assertTrue(rock.alive())
        self.assertEqual(score, player.score)
        # Turn the ship onto the rock while the beam is still up.
        player.rotation = -90
        score = apply_beam(player, self.group, explosions, score)
        self.assertFalse(rock.alive())
        self.assertEqual(len(self.group), 0)
        self.assertEqual(score, player.score + rock.score(ASTEROID_MIN_RADIUS))
        self.assertEqual(len(explosions), 1)
        # A second press during the beam does not restart it or move the mark.
        mark = player.beam_mark
        timer = player.beam_timer
        player.touch["shoot_taps"] = 1
        player.update(0.2)
        self.assertEqual(player.beam_mark, mark)
        self.assertLess(player.beam_timer, timer)
        self.assertGreater(player.beam_timer, 4.0)

    def test_beam_sound_starts_once_and_stops_when_the_timer_ends(self):
        import player as player_mod

        started = []
        stopped = []
        original_start = player_mod.start_beam
        original_stop = player_mod.stop_beam

        def remember_start():
            started.append(1)

        def remember_stop(fade_ms=100):
            stopped.append(fade_ms)

        player_mod.start_beam = remember_start
        player_mod.stop_beam = remember_stop
        try:
            player = Player(200, 200)
            player.score = 2000
            for _press in range(3):
                player.touch["shoot_taps"] = 1
                player.update(1 / 60)
            self.assertEqual(started, [1])
            self.assertEqual(stopped, [])
            guard = 0
            while player.beam_timer > 0 and guard < 30:
                player.touch["shoot_taps"] = 0
                player.update(0.5)
                guard += 1
            self.assertEqual(player.beam_timer, 0)
            self.assertEqual(stopped, [100])
            self.assertEqual(started, [1])
        finally:
            player_mod.start_beam = original_start
            player_mod.stop_beam = original_stop


class BackgroundUnlockTests(unittest.TestCase):
    def test_milestones_unlock_backgrounds(self):
        self.assertEqual(
            [bg["id"] for bg in unlocked_backgrounds(0)],
            ["classic", "starfield", "nebula"],
        )
        self.assertEqual(
            [bg["id"] for bg in unlocked_backgrounds(999)],
            ["classic", "starfield", "nebula"],
        )
        ids = [bg["id"] for bg in unlocked_backgrounds(1000)]
        self.assertIn("aurora", ids)
        self.assertNotIn("ember", ids)
        ids = [bg["id"] for bg in unlocked_backgrounds(2500)]
        self.assertIn("ember", ids)
        self.assertNotIn("galaxy", ids)
        ids = [bg["id"] for bg in unlocked_backgrounds(5000)]
        self.assertIn("galaxy", ids)

    def test_settings_round_trip_keeps_scores(self):
        handle = tempfile.NamedTemporaryFile(suffix=".json", delete=False)
        handle.close()
        try:
            from leaderboard import LeaderboardManager

            board = LeaderboardManager(filename=handle.name)
            board.add_score("ace", 2500)
            board.set_setting("control", "dpad")
            board.set_setting("background", "ember")
            again = LeaderboardManager(filename=handle.name)
            self.assertEqual(again.best_score(), 2500)
            self.assertEqual(again.get_setting("control", "joystick"), "dpad")
            self.assertEqual(again.get_setting("background", "starfield"), "ember")
            self.assertEqual(again.get_scores()[0]["name"], "ACE")
        finally:
            os.remove(handle.name)


class TwinkleTests(unittest.TestCase):
    def test_fps_label_includes_milliseconds(self):
        self.assertEqual(format_fps(60, 7), "60 FPS  7 ms")
        self.assertEqual(format_fps(60, 0), "60 FPS  <1 ms")
    def test_only_some_stars_twinkle_and_they_ease(self):
        import math
        from backgrounds import BackgroundField, twinkle_brightness

        field = BackgroundField()
        self.assertEqual(field.twinkles("classic"), [])
        for bg_id in ("starfield", "nebula", "aurora", "ember", "galaxy"):
            stars = field.twinkles(bg_id)
            total = field.star_count(bg_id)
            self.assertGreater(total, 0)
            fraction = len(stars) / total
            self.assertGreaterEqual(fraction, 0.15)
            self.assertLessEqual(fraction, 0.25)
            periods = []
            for star in stars:
                period = math.tau / star["speed"]
                periods.append(period)
                self.assertGreaterEqual(period, 0.5 - 1e-9)
                self.assertLessEqual(period, 2.0 + 1e-9)
                self.assertIn(star["radius"], (1, 2))
                for step in range(8):
                    bright = twinkle_brightness(star["phase"], star["speed"], step / 60.0)
                    self.assertGreaterEqual(bright, 0.5 - 1e-9)
                    self.assertLessEqual(bright, 1.0 + 1e-9)
                first = twinkle_brightness(star["phase"], star["speed"], 0.0)
                nxt = twinkle_brightness(star["phase"], star["speed"], 1 / 60.0)
                self.assertLess(abs(nxt - first), 0.08)
            self.assertGreater(max(periods) - min(periods), 0.2)
            self.assertGreater(max(star["phase"] for star in stars) - min(star["phase"] for star in stars), 0.5)
        cached = field.surface("starfield")
        screen = pygame.Surface((SCREEN_WIDTH, SCREEN_HEIGHT))
        field.draw(screen, "starfield", True, 1 / 60)
        field.draw(screen, "starfield", False, 1 / 60)
        self.assertIs(field.surface("starfield"), cached)
        star = field.twinkles("starfield")[-1]
        self.assertEqual(screen.get_at(star["pos"])[:3], star["color"])

    def test_twinkle_defaults_on_and_persists(self):
        from leaderboard import LeaderboardManager
        from options_menu import OptionsMenu

        handle = tempfile.NamedTemporaryFile(suffix=".json", delete=False)
        handle.close()
        self.addCleanup(lambda: os.remove(handle.name) if os.path.exists(handle.name) else None)
        board = LeaderboardManager(filename=handle.name)
        menu = MainMenu(board)
        self.assertTrue(menu.twinkle)
        options = OptionsMenu(menu)
        options._activate("toggle", "twinkle")
        self.assertFalse(menu.twinkle)
        self.assertFalse(MainMenu(board).twinkle)
        self.assertEqual(menu.fire_mode, "tap")
        self.assertEqual(menu.stick_mode, "flight")
        options._activate("fire_mode", "classic")
        options._activate("stick_mode", "heading")
        self.assertEqual(menu.fire_mode, "classic")
        self.assertEqual(menu.stick_mode, "heading")
        again = MainMenu(board)
        self.assertEqual(again.fire_mode, "classic")
        self.assertEqual(again.stick_mode, "heading")


class ShipWrapTests(unittest.TestCase):
    def _ship(self, x, y, velocity):
        player = Player(x, y)
        player.invincible = False
        player.velocity = pygame.Vector2(velocity)
        player.rotation = 37
        return player

    def test_wraps_each_edge_each_corner_and_keeps_velocity(self):
        width, height = SCREEN_WIDTH, SCREEN_HEIGHT
        cases = (
            (-12, height / 2, (width - 12, height / 2)),
            (width + 12, height / 2, (12, height / 2)),
            (width / 2, -12, (width / 2, height - 12)),
            (width / 2, height + 12, (width / 2, 12)),
            (-4, -9, (width - 4, height - 9)),
            (width + 4, -9, (4, height - 9)),
            (-4, height + 9, (width - 4, 9)),
            (width + 4, height + 9, (4, 9)),
        )
        drift = pygame.Vector2(-180, 95)
        for x, y, expected in cases:
            player = self._ship(x, y, drift)
            player.embers = [{"pos": pygame.Vector2(x - 6, y + 3), "life": 0.12, "speed": 40}]
            player._wrap_to_screen()
            self.assertAlmostEqual(player.position.x, expected[0], places=5)
            self.assertAlmostEqual(player.position.y, expected[1], places=5)
            self.assertEqual(tuple(player.velocity), tuple(drift))
            self.assertEqual(player.rotation, 37)
            # The ember jumps with the ship, so the plume stays a few pixels long.
            ember = player.embers[0]["pos"]
            self.assertLess(abs(ember.x - player.position.x), 40)
            self.assertLess(abs(ember.y - player.position.y), 40)

    def test_high_speed_wraps_more_than_one_screen_and_update_crosses_an_edge(self):
        width, height = SCREEN_WIDTH, SCREEN_HEIGHT
        player = self._ship(-2.5 * width, -1.5 * height, (900, -700))
        player._wrap_to_screen()
        self.assertEqual(tuple(player.velocity), (900, -700))
        self.assertAlmostEqual(player.position.x, (-2.5 * width) % width)
        self.assertAlmostEqual(player.position.y, (-1.5 * height) % height)
        self.assertGreaterEqual(player.position.x, 0)
        self.assertLess(player.position.x, width)
        self.assertGreaterEqual(player.position.y, 0)
        self.assertLess(player.position.y, height)

        moving = self._ship(4, height / 2, (-280, 40))
        moving.embers = [{"pos": pygame.Vector2(1, height / 2), "life": 0.2, "speed": 20}]
        moving.flame_level = 1.0
        before = moving.velocity.x
        moving.update(0.05)
        self.assertGreater(moving.position.x, width - 80)
        self.assertLess(moving.velocity.x, 0)
        self.assertLess(abs(moving.velocity.x), abs(before) + 1)
        ember = moving.embers[0]["pos"]
        gap_x = min(abs(ember.x - moving.position.x), width - abs(ember.x - moving.position.x))
        self.assertLess(gap_x, 80)
        parts, nozzle = moving._flame_parts()
        for _color, shape in parts:
            for point in shape:
                self.assertLess(point.distance_to(nozzle), 120)

    def test_ghost_collision_and_beam_follow_the_wrap(self):
        from asteroid import Asteroid

        Asteroid.containers = pygame.sprite.Group()
        ship = self._ship(6, SCREEN_HEIGHT / 2, (0, 0))
        across = Asteroid(SCREEN_WIDTH - 6, SCREEN_HEIGHT / 2, 20)
        middle = Asteroid(SCREEN_WIDTH / 2, SCREEN_HEIGHT / 2, 20)
        self.assertTrue(ship.overlaps(across))
        self.assertFalse(ship.overlaps(middle))
        ship.position = pygame.Vector2(SCREEN_WIDTH - 10, 40)
        # Rotation -90 points the nose to the right, so the beam leaves that edge.
        ship.rotation = -90
        rock = Asteroid(30, 40, 18)
        self.assertTrue(ship.beam_hits(rock))
        origin, _direction, _length = ship.beam_segment()
        self.assertLess(origin.distance_to(ship.position), ship.radius + 1)


class FairPlayTests(unittest.TestCase):
    def test_rear_cone_brakes_inside_and_turns_outside_including_wrap(self):
        from analog_stick import stick_in_rear_cone

        self.assertTrue(stick_in_rear_cone(0, 180))
        self.assertTrue(stick_in_rear_cone(0, 215))
        self.assertFalse(stick_in_rear_cone(0, 216))
        # Behind 200° is 20°. 350° is 30° the other way, across 0.
        self.assertTrue(stick_in_rear_cone(200, 350))
        self.assertFalse(stick_in_rear_cone(200, 90))

        inside = Player(400, 300)
        inside.stick_mode = "heading"
        inside.rotation = 200
        inside.touch["stick_active"] = True
        inside.touch["stick_heading"] = 350
        inside.touch["stick_thrust"] = 1.0
        inside.update(0.15)
        self.assertEqual(inside.rotation, 200)
        self.assertLess(inside.velocity.dot(inside.facing()), 0)

        outside = Player(400, 300)
        outside.stick_mode = "heading"
        outside.touch["stick_active"] = True
        outside.touch["stick_heading"] = 90
        outside.touch["stick_thrust"] = 1.0
        outside.update(1 / 60)
        self.assertGreater(outside.rotation, 0)
        self.assertLess(outside.rotation, 90)

        full = Player(200, 200)
        light = Player(200, 200)
        full.velocity = pygame.Vector2(0, 200)
        light.velocity = pygame.Vector2(0, 200)
        for ship, amount in ((full, 1.0), (light, 0.25)):
            ship.stick_mode = "heading"
            ship.rotation = 0
            ship.touch["stick_active"] = True
            ship.touch["stick_heading"] = 180
            ship.touch["stick_thrust"] = amount
            ship.update(0.2)
        self.assertEqual(full.rotation, 0)
        self.assertEqual(light.rotation, 0)
        self.assertGreater(full.velocity.y, 0)
        self.assertGreater(light.velocity.y, full.velocity.y)

    def test_shield_lasts_the_full_time_while_firing(self):
        from constants import BEAM_VISIBLE_SECONDS, RESPAWN_SHIELD_SECONDS

        player = Player(200, 200)
        player.respawn(200, 200)
        self.assertEqual(player.invincible_timer, RESPAWN_SHIELD_SECONDS)
        self.assertGreaterEqual(RESPAWN_SHIELD_SECONDS, 2.5)
        player.touch["thrust"] = True
        player.touch["shoot_taps"] = 1
        player.score = 2500
        player.update(1.0)
        self.assertTrue(player.invincible)
        self.assertAlmostEqual(player.invincible_timer, RESPAWN_SHIELD_SECONDS - 1.0, delta=0.02)
        self.assertGreaterEqual(BEAM_VISIBLE_SECONDS, 5.0)
        self.assertGreater(player.beam_timer, 3.5)
        self.assertEqual(player.beam_mark, 4000)
        self.assertFalse(player.beam_is_ready())

    def test_rocks_leave_the_screen_and_respawn_stays_clear(self):
        from asteroidfield import nudge_spawn_rocks, spawn_blocked, spawn_threatens_ship

        group = pygame.sprite.Group()
        Asteroid.containers = (group,)
        leaving = Asteroid(-80, 200, 20)
        leaving.velocity = pygame.Vector2(-30, 0)
        leaving.update(0.016)
        self.assertFalse(leaving.alive())
        coming = Asteroid(-80, 200, 20)
        coming.velocity = pygame.Vector2(40, 0)
        coming.update(0.016)
        self.assertTrue(coming.alive())

        center = pygame.Vector2(SCREEN_WIDTH / 2, SCREEN_HEIGHT / 2)
        parked = Asteroid(center.x, center.y + 40, 30)
        parked.velocity = pygame.Vector2(0, 0)
        self.assertTrue(spawn_blocked([parked], center, 150))
        for _ in range(120):
            nudge_spawn_rocks([parked], center, 1 / 60)
        self.assertFalse(spawn_blocked([parked], center, 150))

        top = pygame.Vector2(400, -50)
        left = pygame.Vector2(-50, SCREEN_HEIGHT / 2)
        self.assertTrue(spawn_threatens_ship(top, pygame.Vector2(0, 80), center))
        self.assertTrue(spawn_threatens_ship(left, pygame.Vector2(100, 0), center))
        self.assertFalse(spawn_threatens_ship(left, pygame.Vector2(100, 80), center))


class OptionsStyleTests(unittest.TestCase):
    def test_options_buttons_are_dark_and_labels_are_cached(self):
        from widgets import _glow_label, draw_glow_button, draw_options_button

        font = load_font(28, bold=True)
        rect = pygame.Rect(10, 10, 360, 64)
        day = pygame.Surface((400, 90))
        day.fill((0, 0, 0))
        draw_glow_button(day, rect, "PLAY", font)
        self.assertGreater(day.get_at((24, 42)).r, 230)
        night = pygame.Surface((400, 90))
        night.fill((0, 0, 0))
        selected = pygame.Surface((400, 90))
        selected.fill((0, 0, 0))
        draw_options_button(night, rect, "PLAY", font, selected=False)
        draw_options_button(selected, rect, "PLAY", font, selected=True)
        # Inside the edge, away from the white word, the fill stays dark.
        idle = night.get_at((22, 42))
        hot = selected.get_at((22, 42))
        self.assertLess(idle.r, 40)
        self.assertLess(idle.b, 80)
        self.assertGreater(hot.r, idle.r)
        self.assertGreater(hot.b, idle.b)
        first = _glow_label(font, "TWINKLE ON", True)
        self.assertIs(_glow_label(font, "TWINKLE ON", True), first)

    def test_options_layout_is_three_quarters_and_centered(self):
        from constants import OPTIONS_UI_SCALE
        from main_menu import main_menu_rects
        from options_menu import OptionsMenu, ui_px

        self.assertEqual(OPTIONS_UI_SCALE, 0.75)
        self.assertEqual(main_menu_rects()["play"].height, 78)
        options = OptionsMenu(MainMenu(self._board()))
        heights = [rect.height for _group, _key, rect in options.hits]
        heights.append(options.back_rect.height)
        self.assertEqual(min(heights), ui_px(46))
        # On a 1080p screen the 720-tall playfield is scaled by 1.5.
        self.assertGreaterEqual(min(heights) * (1080 / 720), 44)
        title_top = options.title_y - options.button_font.get_height() // 2
        self.assertAlmostEqual(title_top, SCREEN_HEIGHT - options.back_rect.bottom, delta=2)
        rows = {}
        for _group, _key, rect in options.hits:
            rows.setdefault(rect.y, []).append(rect)
        for rects in rows.values():
            left = min(rect.left for rect in rects)
            right = max(rect.right for rect in rects)
            self.assertAlmostEqual((left + right) / 2, SCREEN_WIDTH / 2, delta=1)
        self.assertAlmostEqual(options.back_rect.centerx, SCREEN_WIDTH / 2, delta=1)

    def test_choice_plays_confirm_and_a_repeat_plays_the_click(self):
        import options_menu
        from options_menu import OptionsMenu

        board = self._board()
        menu = MainMenu(board)
        options = OptionsMenu(menu)
        heard = []
        original = options_menu.play
        options_menu.play = lambda name: heard.append(name)
        try:
            options._activate("difficulty", "hard")
            options._activate("difficulty", "hard")
            options._activate("toggle", "twinkle")
        finally:
            options_menu.play = original
        self.assertEqual(heard, ["ui_confirm", "ui_tap", "ui_confirm"])

    def _board(self):
        from leaderboard import LeaderboardManager

        handle = tempfile.NamedTemporaryFile(suffix=".json", delete=False)
        handle.close()
        self.addCleanup(lambda: os.remove(handle.name) if os.path.exists(handle.name) else None)
        return LeaderboardManager(filename=handle.name)


class UiSoundTests(unittest.TestCase):
    def test_blips_are_short_quiet_and_follow_the_slider(self):
        import array
        from audio import UI_CONFIRM, UI_TAP, _sounds, init, set_output, synthesize_blip

        self.assertGreater(UI_CONFIRM["freq"], UI_TAP["freq"])
        self.assertGreater(UI_CONFIRM["seconds"], UI_TAP["seconds"])
        for spec in (UI_TAP, UI_CONFIRM):
            raw, length = synthesize_blip(
                spec["freq"], spec["seconds"], spec["square"], spec["peak"], spec["overtone"]
            )
            self.assertGreaterEqual(length, 0.030)
            self.assertLessEqual(length, 0.060)
            samples = array.array("h")
            samples.frombytes(raw)
            peak = max(abs(sample) for sample in samples) / 32767
            self.assertLess(peak, spec["peak"] + 0.02)
            self.assertGreater(peak, 0.03)
        init()
        self.assertIn("ui_tap", _sounds)
        self.assertIn("ui_confirm", _sounds)
        set_output(0.35, False)
        # Mixer volume is stepped, so the stored level is close to the slider, not exact.
        self.assertAlmostEqual(_sounds["ui_tap"].get_volume(), 0.35, delta=0.02)
        self.assertAlmostEqual(_sounds["ui_confirm"].get_volume(), 0.35, delta=0.02)
        set_output(1.0, True)
        self.assertEqual(_sounds["ui_tap"].get_volume(), 0.0)
        self.assertEqual(_sounds["ui_confirm"].get_volume(), 0.0)


class AnalogStickTests(unittest.TestCase):
    def test_angles_are_preserved_and_wrap_short(self):
        from analog_stick import shortest_turn, stick_heading, stick_offset

        for angle in (13, 197, 359):
            dx, dy = stick_offset(angle, 80)
            got = stick_heading(dx, dy)
            self.assertAlmostEqual(shortest_turn(got, angle), 0, places=4)
        # 10° to 350° is a 20° clockwise step, not a 340° spin.
        self.assertAlmostEqual(shortest_turn(10, 350), -20, places=4)
        self.assertAlmostEqual(shortest_turn(350, 10), 20, places=4)
        self.assertLess(shortest_turn(0, 359), 0)
        self.assertGreater(shortest_turn(0, 359), -2)

    def test_small_deflection_is_small_and_continuous(self):
        from analog_stick import stick_offset, stick_thrust

        radius = 120
        self.assertEqual(stick_thrust(radius * 0.05, radius), 0.0)
        small = stick_thrust(radius * 0.25, radius)
        mid = stick_thrust(radius * 0.55, radius)
        full = stick_thrust(radius, radius)
        self.assertGreater(small, 0)
        self.assertLess(small, 0.25)
        self.assertLess(mid, 0.55)
        self.assertAlmostEqual(full, 1.0, places=3)
        previous = 0.0
        for step in range(1, 101):
            amount = stick_thrust(radius * step / 100.0, radius)
            self.assertGreaterEqual(amount, previous - 1e-9)
            self.assertLess(amount - previous, 0.08)
            previous = amount
        # Neighboring headings differ by about one degree, never a quadrant jump.
        from analog_stick import shortest_turn, stick_heading

        previous_heading = None
        for angle in range(360):
            dx, dy = stick_offset(angle, radius)
            heading = stick_heading(dx, dy)
            if previous_heading is not None:
                self.assertLess(abs(shortest_turn(previous_heading, heading)), 2.0)
            previous_heading = heading

    def test_flame_tracks_thrust_and_fades(self):
        player = Player(400, 200)
        player.touch["thrust"] = True
        player.update(0.1)
        self.assertGreater(player.flame_level, 0.5)
        player.touch["thrust"] = False
        player.update(0.25)
        self.assertLess(player.flame_level, 0.15)

    def test_ship_turns_toward_heading_without_overshoot(self):
        player = Player(400, 200)
        player.stick_mode = "heading"
        player.touch["stick_active"] = True
        player.touch["stick_heading"] = 12
        player.touch["stick_thrust"] = 0.15
        player.update(1 / 60)
        self.assertGreater(player.rotation, 0)
        self.assertLess(player.rotation, 12)
        slow = player.velocity.length()
        player.touch["stick_thrust"] = 1.0
        player.rotation = 12
        player.velocity = pygame.Vector2(0, 0)
        player.update(1 / 60)
        self.assertGreater(player.velocity.length(), slow)
        # A huge frame still must not spin past the target.
        player.rotation = 0
        player.touch["stick_heading"] = 8
        player.touch["stick_thrust"] = 0
        player.update(5)
        self.assertAlmostEqual(player.rotation, 8, places=3)

    def test_flight_stick_ignores_heading(self):
        from analog_stick import stick_axis

        radius = 120
        self.assertEqual(stick_axis(radius * 0.05, radius), 0.0)
        self.assertEqual(stick_axis(-radius * 0.08, radius), 0.0)
        self.assertAlmostEqual(stick_axis(radius, radius), 1.0, places=3)
        self.assertAlmostEqual(stick_axis(-radius, radius), -1.0, places=3)
        self.assertLess(abs(stick_axis(radius * 0.4, radius)), 0.4)

        for rotation in (0, 90, 200):
            forward = Player(400, 300)
            forward.rotation = rotation
            forward.touch["stick_active"] = True
            forward.touch["stick_y"] = 1.0
            forward.update(0.2)
            self.assertEqual(forward.rotation, rotation)
            self.assertGreater(forward.velocity.dot(forward.facing()), 0)

            backward = Player(400, 300)
            backward.rotation = rotation
            backward.touch["stick_active"] = True
            backward.touch["stick_y"] = -1.0
            backward.update(0.2)
            self.assertEqual(backward.rotation, rotation)
            self.assertLess(backward.velocity.dot(backward.facing()), 0)

        right = Player(400, 300)
        right.touch["stick_active"] = True
        right.touch["stick_x"] = 1.0
        right.update(1.0)
        self.assertAlmostEqual(right.rotation, PLAYER_TURN_SPEED, delta=0.5)
        left = Player(400, 300)
        left.touch["stick_active"] = True
        left.touch["stick_x"] = -1.0
        left.update(0.1)
        self.assertAlmostEqual(left.rotation, -PLAYER_TURN_SPEED * 0.1, delta=0.5)

    def test_finger_outside_the_base_keeps_the_angle(self):
        import math
        from analog_stick import shortest_turn, stick_offset

        touch = TouchController()
        touch.set_joy_size("large")
        dx, dy = stick_offset(197, touch.joy_radius * 3)
        pos = (touch.joy_center[0] + dx, touch.joy_center[1] + dy)
        # Start on the rim, then slide far outside. The grab must stick.
        rim_dx, rim_dy = stick_offset(197, touch.joy_radius * 0.5)
        start = (touch.joy_center[0] + rim_dx, touch.joy_center[1] + rim_dy)
        window = (SCREEN_WIDTH, SCREEN_HEIGHT)
        dest = fit_rect(window)
        touch.process_events(
            [pygame.event.Event(pygame.MOUSEBUTTONDOWN, pos=start, button=1)],
            window,
            dest,
        )
        motion = pygame.event.Event(pygame.MOUSEMOTION, pos=pos, rel=(0, 0), buttons=(1, 0, 0))
        for _ in range(40):
            signals = touch.process_events([motion], window, dest)
        self.assertTrue(signals["stick_active"])
        self.assertFalse(signals["rotate_left"])
        self.assertAlmostEqual(shortest_turn(signals["stick_heading"], 197), 0, delta=1.0)
        knob_dx = touch._knob_pos()[0] - touch.joy_center[0]
        knob_dy = touch._knob_pos()[1] - touch.joy_center[1]
        self.assertAlmostEqual(math.hypot(knob_dx, knob_dy), touch.joy_radius, delta=1.5)


class OptionsAndGameOverTests(unittest.TestCase):
    def _board(self):
        from leaderboard import LeaderboardManager

        handle = tempfile.NamedTemporaryFile(suffix=".json", delete=False)
        handle.close()
        self.addCleanup(lambda: os.remove(handle.name) if os.path.exists(handle.name) else None)
        return LeaderboardManager(filename=handle.name)

    def test_settings_persist_and_load(self):
        from options_menu import OptionsMenu

        board = self._board()
        menu = MainMenu(board)
        options = OptionsMenu(menu)
        window = (SCREEN_WIDTH, SCREEN_HEIGHT)
        dest = fit_rect(window)
        hard = next(rect for group, key, rect in options.hits if key == "hard")
        options.handle(
            [pygame.event.Event(pygame.MOUSEBUTTONDOWN, pos=hard.center, button=1)],
            window,
            dest,
        )
        self.assertEqual(menu.difficulty, "hard")
        again = MainMenu(board)
        self.assertEqual(again.difficulty, "hard")
        self.assertEqual(again.leaderboard.get_setting("difficulty", "medium"), "hard")

    def test_difficulty_changes_spawn_params(self):
        from difficulty import apply_to_field, difficulty_rules

        easy = difficulty_rules("easy")
        medium = difficulty_rules("medium")
        hard = difficulty_rules("hard")
        self.assertEqual(medium["spawn_rate"], 0.8)
        self.assertEqual(medium["speed_min"], 40)
        self.assertEqual(medium["speed_max"], 100)
        self.assertEqual(medium["lives"], 3)
        self.assertGreater(easy["spawn_rate"], medium["spawn_rate"])
        self.assertLess(hard["spawn_rate"], medium["spawn_rate"])
        self.assertGreater(hard["speed_min"], medium["speed_min"])
        field = AsteroidField.__new__(AsteroidField)
        apply_to_field(field, "hard")
        self.assertEqual(field.spawn_rate, hard["spawn_rate"])
        self.assertEqual(field.speed_max, hard["speed_max"])
        self.assertEqual(easy["max_rocks"], 9)
        self.assertEqual(medium["max_rocks"], 12)
        self.assertEqual(hard["max_rocks"], 16)
        self.assertEqual(field.max_rocks, 16)

    def test_reset_requires_confirmation(self):
        from options_menu import OptionsMenu

        board = self._board()
        board.add_score("ace", 40, "easy")
        board.set_setting("difficulty", "hard")
        menu = MainMenu(board)
        options = OptionsMenu(menu)
        options._activate("reset", "reset")
        self.assertTrue(options.confirm_reset)
        self.assertEqual(len(board.get_scores()), 1)
        options._activate("confirm", "reset_yes")
        self.assertEqual(board.get_scores(), [])
        self.assertEqual(board.get_setting("difficulty", "medium"), "hard")
        self.assertFalse(options.confirm_reset)

    def test_game_over_returns_to_the_menu(self):
        from game_over import GameOverScreen

        screen = GameOverScreen(load_font(28, bold=True), load_font(48, bold=True), load_font(32, bold=True))
        window = (SCREEN_WIDTH, SCREEN_HEIGHT)
        dest = fit_rect(window)
        for qualifies in (False, True):
            screen.begin(1800 if qualifies else 15, qualifies)
            action = screen.handle(
                [pygame.event.Event(pygame.MOUSEBUTTONDOWN, pos=screen.menu_rect.center, button=1)],
                window,
                dest,
            )
            self.assertEqual(action, "menu")
            self.assertEqual("MENU", "MENU" if action == "menu" else "GAME_OVER")
            if qualifies:
                self.assertEqual(screen.name_to_save(), "PLY")
        screen.begin(20, False)
        self.assertEqual(screen.handle([], window, dest, escaped=True), "menu")
        screen.begin(9000, True)
        entered = screen.handle(
            [pygame.event.Event(pygame.KEYDOWN, key=pygame.K_RETURN, mod=0, unicode="", scancode=0)],
            window,
            dest,
        )
        self.assertEqual(entered, "menu")


class MenuTests(unittest.TestCase):
    def test_menu_draws_and_starts(self):
        menu = MainMenu()
        self.assertTrue(hasattr(menu, "font_options"))
        surface = pygame.Surface((SCREEN_WIDTH, SCREEN_HEIGHT))
        surface.fill("black")
        menu.draw(surface)
        self.assertNotEqual(pygame.transform.average_color(surface)[:3], (0, 0, 0))
        window = (SCREEN_WIDTH, SCREEN_HEIGHT)
        dest = fit_rect(window)
        choice = menu.process_events(
            [pygame.event.Event(pygame.KEYDOWN, key=pygame.K_RETURN, mod=0, unicode="", scancode=0)],
            window,
            dest,
        )
        self.assertEqual(choice, "PLAYING")
        choice = menu.process_events(
            [pygame.event.Event(pygame.MOUSEBUTTONDOWN, pos=menu.leader_center, button=1)],
            window,
            dest,
        )
        self.assertEqual(choice, "SCORES")
        nothing = menu.process_events([], window, dest)
        self.assertIsNone(nothing)


class LeaderboardTests(unittest.TestCase):
    def test_sorts_and_keeps_the_top_scores(self):
        handle = tempfile.NamedTemporaryFile(suffix=".json", delete=False)
        handle.close()
        try:
            from leaderboard import LeaderboardManager

            board = LeaderboardManager(filename=handle.name, max_entries=2)
            board.add_score("amy", 10)
            board.add_score("bea", 50)
            board.add_score("cam", 30)
            scores = board.get_scores()
            self.assertEqual([entry["name"] for entry in scores], ["BEA", "CAM"])
            self.assertFalse(board.is_high_score(30))
            self.assertTrue(board.is_high_score(31))
            with open(handle.name, encoding="utf-8") as saved:
                self.assertEqual(json.load(saved)["scores"][0]["name"], "BEA")
        finally:
            os.remove(handle.name)


class DemoRunTests(unittest.TestCase):
    def test_headless_demo_plays_without_crashing(self):
        os.environ["ASTRO_DEMO"] = "1"
        os.environ["ASTRO_FAST"] = "1"
        os.environ["ASTRO_MAX_FRAMES"] = "600"
        os.environ["ASTRO_SCREENSHOT"] = os.path.join(ROOT, "astro-balls-gameplay.png")
        os.environ["ASTRO_MENU_SHOT"] = os.path.join(ROOT, "astro-balls-menu.png")
        log_path = os.path.join(ROOT, "game_state.jsonl")
        original = None
        if os.path.exists(log_path):
            with open(log_path, "rb") as handle:
                original = handle.read()
        import logger

        logger._frame_count = 0
        logger._state_log_initialized = False
        logger._event_log_initialized = False
        try:
            from main import main

            stats = main()
        finally:
            if original is None:
                if os.path.exists(log_path):
                    os.remove(log_path)
            else:
                with open(log_path, "wb") as handle:
                    handle.write(original)
            for name in ("ASTRO_DEMO", "ASTRO_FAST", "ASTRO_MAX_FRAMES", "ASTRO_SCREENSHOT", "ASTRO_MENU_SHOT"):
                os.environ.pop(name, None)
        self.assertGreaterEqual(stats["frames"], 600)
        self.assertGreater(stats["max_shots"], 0)
        self.assertGreater(stats["max_asteroids"], 0)
        self.assertGreater(stats["max_abs_rotation"], 30)
        self.assertTrue(stats["moved"])
        self.assertGreater(os.path.getsize(os.path.join(ROOT, "astro-balls-gameplay.png")), 1000)
        self.assertGreater(os.path.getsize(os.path.join(ROOT, "astro-balls-menu.png")), 1000)


class PauseMenuTests(unittest.TestCase):
    def setUp(self):
        from pause_menu import PauseMenu

        self.menu = PauseMenu()
        self.window = (SCREEN_WIDTH, SCREEN_HEIGHT)
        self.dest = fit_rect(self.window)

    def test_escape_and_p_are_pause_keys(self):
        from pause_menu import is_pause_key

        self.assertTrue(is_pause_key(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_ESCAPE, mod=0, unicode="", scancode=0)))
        self.assertTrue(is_pause_key(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_p, mod=0, unicode="p", scancode=0)))
        self.assertFalse(is_pause_key(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_SPACE, mod=0, unicode=" ", scancode=0)))
        self.assertFalse(
            is_pause_key(
                pygame.event.Event(pygame.KEYDOWN, key=pygame.K_p, mod=0, unicode="p", scancode=0, repeat=True)
            )
        )

    def test_pause_button_stays_clear_of_flight_controls(self):
        from pause_menu import pause_button_pressed, pause_button_rect

        button = pause_button_rect()
        touch = TouchController()
        touch.set_joy_size("large")
        self.assertGreaterEqual(button.width, 44)
        self.assertGreaterEqual(button.height, 44)
        self.assertFalse(button.collidepoint(touch.joy_center))
        self.assertFalse(button.collidepoint(touch.fire_center))
        self.assertFalse(button.collidepoint(touch.thrust_center))
        for center in touch.dpad.values():
            self.assertFalse(button.collidepoint(center))
        # Beam meter sits above the chip, not under it.
        beam_bar = pygame.Rect(SCREEN_WIDTH - 116, 48, 100, 8)
        self.assertFalse(button.colliderect(beam_bar))
        tap = pause_button_pressed(
            [pygame.event.Event(pygame.MOUSEBUTTONDOWN, pos=button.center, button=1)],
            self.window,
            self.dest,
        )
        self.assertTrue(tap)
        miss = pause_button_pressed(
            [pygame.event.Event(pygame.MOUSEBUTTONDOWN, pos=touch.fire_center, button=1)],
            self.window,
            self.dest,
        )
        self.assertFalse(miss)

    def test_pause_menu_resume_restart_options_and_main_menu(self):
        from pause_menu import MAIN_MENU, OPTIONS, RESTART, RESUME

        window, dest = self.window, self.dest
        self.assertEqual(
            self.menu.handle(
                [pygame.event.Event(pygame.KEYDOWN, key=pygame.K_ESCAPE, mod=0, unicode="", scancode=0)],
                window,
                dest,
            ),
            RESUME,
        )
        self.assertEqual(
            self.menu.handle(
                [pygame.event.Event(pygame.KEYDOWN, key=pygame.K_p, mod=0, unicode="p", scancode=0)],
                window,
                dest,
            ),
            RESUME,
        )
        self.menu.reset()
        self.menu.handle(
            [pygame.event.Event(pygame.KEYDOWN, key=pygame.K_DOWN, mod=0, unicode="", scancode=0)],
            window,
            dest,
        )
        self.assertEqual(
            self.menu.handle(
                [pygame.event.Event(pygame.KEYDOWN, key=pygame.K_RETURN, mod=0, unicode="", scancode=0)],
                window,
                dest,
            ),
            RESTART,
        )
        for action in (RESUME, RESTART, OPTIONS, MAIN_MENU):
            self.menu.reset()
            chosen = self.menu.handle(
                [pygame.event.Event(pygame.MOUSEBUTTONDOWN, pos=self.menu.rects[action].center, button=1)],
                window,
                dest,
            )
            self.assertEqual(chosen, action)
        finger = self.menu.handle(
            [
                pygame.event.Event(
                    pygame.FINGERDOWN,
                    finger_id=1,
                    x=self.menu.rects[OPTIONS].centerx / SCREEN_WIDTH,
                    y=self.menu.rects[OPTIONS].centery / SCREEN_HEIGHT,
                    dx=0,
                    dy=0,
                )
            ],
            window,
            dest,
        )
        self.assertEqual(finger, OPTIONS)

    def test_pause_menu_uses_letterboxed_coordinates(self):
        from pause_menu import RESUME

        window = (1000, 1000)
        dest = fit_rect(window)
        logical = self.menu.rects[RESUME].center
        raw = (
            dest.x + logical[0] / SCREEN_WIDTH * dest.w,
            dest.y + logical[1] / SCREEN_HEIGHT * dest.h,
        )
        chosen = self.menu.handle(
            [pygame.event.Event(pygame.MOUSEBUTTONDOWN, pos=raw, button=1)],
            window,
            dest,
        )
        self.assertEqual(chosen, RESUME)
        self.assertIsNone(
            self.menu.handle(
                [pygame.event.Event(pygame.MOUSEBUTTONDOWN, pos=(10, 10), button=1)],
                window,
                dest,
            )
        )

    def test_options_opened_from_pause_returns_to_pause(self):
        from options_menu import OptionsMenu

        handle = tempfile.NamedTemporaryFile(suffix=".json", delete=False)
        handle.close()
        self.addCleanup(lambda: os.remove(handle.name) if os.path.exists(handle.name) else None)
        from leaderboard import LeaderboardManager

        options = OptionsMenu(MainMenu(LeaderboardManager(filename=handle.name)))
        options.leave_to = "PAUSE"
        back = options.handle(
            [pygame.event.Event(pygame.KEYDOWN, key=pygame.K_ESCAPE, mod=0, unicode="", scancode=0)],
            self.window,
            self.dest,
        )
        self.assertEqual(back, "PAUSE")
        options.leave_to = "MENU"
        home = options.handle(
            [pygame.event.Event(pygame.MOUSEBUTTONDOWN, pos=options.back_rect.center, button=1)],
            self.window,
            self.dest,
        )
        self.assertEqual(home, "MENU")

    def test_simulation_dt_is_zero_while_paused_and_normal_after(self):
        from main import simulation_dt

        self.assertEqual(simulation_dt(True, 1 / 60), 0.0)
        self.assertEqual(simulation_dt(True, 0.8), 0.0)
        self.assertAlmostEqual(simulation_dt(False, 1 / 60), 1 / 60)

    def test_paused_updates_freeze_ship_rocks_shots_and_timers(self):
        from main import simulation_dt

        updatable = pygame.sprite.Group()
        drawable = pygame.sprite.Group()
        shots = pygame.sprite.Group()
        asteroids = pygame.sprite.Group()
        player = begin_round(updatable, drawable, shots, asteroids)
        player.velocity = pygame.Vector2(80, 0)
        player.invincible = True
        player.invincible_timer = 2.0
        player.beam_timer = 3.5
        rock = Asteroid(200, 200, ASTEROID_MIN_RADIUS)
        rock.velocity = pygame.Vector2(40, 10)
        shot = Shot(300, 300)
        shot.velocity = pygame.Vector2(0, -200)
        field = next(sprite for sprite in updatable if isinstance(sprite, AsteroidField))
        field.spawn_timer = 0.25
        field.guard_timer = 0.8
        respawn_timer = 4.0

        frozen = {
            "player": pygame.Vector2(player.position),
            "rock": pygame.Vector2(rock.position),
            "shot": pygame.Vector2(shot.position),
            "beam": player.beam_timer,
            "shield": player.invincible_timer,
            "spawn": field.spawn_timer,
            "guard": field.guard_timer,
            "respawn": respawn_timer,
        }
        paused_dt = simulation_dt(True, 0.5)
        for _ in range(12):
            updatable.update(paused_dt)
            respawn_timer -= paused_dt
        self.assertEqual(tuple(player.position), tuple(frozen["player"]))
        self.assertEqual(tuple(rock.position), tuple(frozen["rock"]))
        self.assertEqual(tuple(shot.position), tuple(frozen["shot"]))
        self.assertEqual(player.beam_timer, frozen["beam"])
        self.assertEqual(player.invincible_timer, frozen["shield"])
        self.assertEqual(field.spawn_timer, frozen["spawn"])
        self.assertEqual(field.guard_timer, frozen["guard"])
        self.assertEqual(respawn_timer, frozen["respawn"])

        live_dt = simulation_dt(False, 1 / 60)
        updatable.update(live_dt)
        self.assertNotEqual(tuple(player.position), tuple(frozen["player"]))
        self.assertLess(player.beam_timer, frozen["beam"])

    def test_beam_tone_pauses_and_stops_cleanly(self):
        import audio

        class FakeChannel:
            def __init__(self):
                self.busy = True
                self.paused = False
                self.fades = []

            def get_busy(self):
                return self.busy and not self.paused

            def pause(self):
                self.paused = True

            def unpause(self):
                self.paused = False

            def fadeout(self, fade_ms):
                self.fades.append(fade_ms)
                self.busy = False
                self.paused = False

        fake = FakeChannel()
        original = audio._beam_channel
        audio._beam_channel = fake
        audio._beam_paused = False
        try:
            audio.pause_beam()
            self.assertTrue(audio.beam_is_paused())
            self.assertTrue(fake.paused)
            audio.resume_beam()
            self.assertFalse(audio.beam_is_paused())
            self.assertFalse(fake.paused)
            audio.pause_beam()
            audio.stop_beam()
            self.assertFalse(audio.beam_is_paused())
            self.assertEqual(fake.fades, [audio.BEAM_FADE_MS])
            self.assertFalse(fake.busy)
        finally:
            audio._beam_channel = original
            audio._beam_paused = False

    def test_escape_pauses_the_loop_and_resume_has_no_dt_spike(self):
        from player import Player

        seen = []
        original = Player.update

        def remember(ship, dt):
            seen.append((dt, ship.position.x, ship.position.y, ship.beam_timer, ship.invincible_timer))
            return original(ship, dt)

        Player.update = remember
        os.environ["ASTRO_DEMO"] = "1"
        os.environ["ASTRO_MAX_FRAMES"] = "48"
        os.environ["ASTRO_PAUSE_FRAME"] = "18"
        os.environ["ASTRO_RESUME_FRAME"] = "36"
        pause_shot = os.path.join(ROOT, "astro-balls-pause.png")
        os.environ["ASTRO_PAUSE_SHOT"] = pause_shot
        log_path = os.path.join(ROOT, "game_state.jsonl")
        original_log = None
        if os.path.exists(log_path):
            with open(log_path, "rb") as handle:
                original_log = handle.read()
        import logger

        logger._frame_count = 0
        logger._state_log_initialized = False
        logger._event_log_initialized = False
        try:
            from main import main

            stats = main()
        finally:
            Player.update = original
            if original_log is None:
                if os.path.exists(log_path):
                    os.remove(log_path)
            else:
                with open(log_path, "wb") as handle:
                    handle.write(original_log)
            for name in (
                "ASTRO_DEMO",
                "ASTRO_MAX_FRAMES",
                "ASTRO_PAUSE_FRAME",
                "ASTRO_RESUME_FRAME",
                "ASTRO_PAUSE_SHOT",
            ):
                os.environ.pop(name, None)
        self.assertGreaterEqual(stats["frames"], 48)
        self.assertGreater(len(seen), 8)
        # Pause skips Player.update, so a long sit in the menu cannot feed a huge dt.
        self.assertTrue(all(dt < 0.15 for dt, *_rest in seen))
        # A skipped clock would bunch the paused time into the first resume frame.
        self.assertLess(max(dt for dt, *_rest in seen), 0.15)
        self.assertTrue(os.path.exists(pause_shot))
        self.assertGreater(os.path.getsize(pause_shot), 1000)
        if os.path.exists(pause_shot):
            os.remove(pause_shot)

    def test_pause_cues_are_distinct_and_follow_volume(self):
        import array
        from audio import (
            PAUSE_CLOSE,
            PAUSE_MOVE,
            PAUSE_OPEN,
            PAUSE_SELECT,
            _sounds,
            init,
            play,
            set_output,
            synthesize_blip,
            synthesize_steps,
        )

        init()
        for name in ("pause_open", "pause_close", "pause_move", "pause_select"):
            self.assertIn(name, _sounds)
        open_raw, open_len = synthesize_steps(
            PAUSE_OPEN["freqs"], PAUSE_OPEN["seconds"], PAUSE_OPEN["square"], PAUSE_OPEN["peak"]
        )
        close_raw, close_len = synthesize_steps(
            PAUSE_CLOSE["freqs"], PAUSE_CLOSE["seconds"], PAUSE_CLOSE["square"], PAUSE_CLOSE["peak"]
        )
        move_raw, move_len = synthesize_blip(
            PAUSE_MOVE["freq"], PAUSE_MOVE["seconds"], PAUSE_MOVE["square"], PAUSE_MOVE["peak"]
        )
        select_raw, select_len = synthesize_blip(
            PAUSE_SELECT["freq"],
            PAUSE_SELECT["seconds"],
            PAUSE_SELECT["square"],
            PAUSE_SELECT["peak"],
            PAUSE_SELECT["overtone"],
        )
        self.assertNotEqual(open_raw, close_raw)
        self.assertNotEqual(move_raw, select_raw)
        self.assertLess(move_len, select_len)
        self.assertGreater(open_len, 0.05)
        self.assertGreater(close_len, 0.05)
        for raw, peak in (
            (open_raw, PAUSE_OPEN["peak"]),
            (close_raw, PAUSE_CLOSE["peak"]),
            (move_raw, PAUSE_MOVE["peak"]),
            (select_raw, PAUSE_SELECT["peak"]),
        ):
            samples = array.array("h")
            samples.frombytes(raw)
            measured = max(abs(sample) for sample in samples) / 32767
            self.assertLess(measured, peak + 0.02)
            self.assertGreater(measured, 0.03)
        set_output(0.4, False)
        self.assertAlmostEqual(_sounds["pause_open"].get_volume(), 0.4, delta=0.02)
        self.assertAlmostEqual(_sounds["pause_move"].get_volume(), 0.4, delta=0.02)
        set_output(1.0, True)
        self.assertEqual(_sounds["pause_select"].get_volume(), 0.0)
        self.assertEqual(_sounds["pause_close"].get_volume(), 0.0)
        set_output(1.0, False)
        # Missing cues stay silent instead of raising, same as a headless mixer miss.
        missing = dict(_sounds)
        _sounds.clear()
        try:
            play("pause_open")
            play("pause_move")
        finally:
            _sounds.update(missing)

    def test_pause_menu_cues_for_move_hover_and_confirm(self):
        import pause_menu
        from pause_menu import OPTIONS, RESTART, RESUME

        heard = []
        original = pause_menu.play
        pause_menu.play = lambda name: heard.append(name)
        window, dest = self.window, self.dest
        try:
            self.menu.reset()
            self.menu.handle(
                [pygame.event.Event(pygame.KEYDOWN, key=pygame.K_DOWN, mod=0, unicode="", scancode=0)],
                window,
                dest,
            )
            self.assertEqual(self.menu.selected, 1)
            self.menu.handle(
                [pygame.event.Event(pygame.KEYDOWN, key=pygame.K_DOWN, mod=0, unicode="", scancode=0, repeat=True)],
                window,
                dest,
            )
            self.assertEqual(heard, ["pause_move"])

            self.menu.reset()
            heard.clear()
            hover_restart = pygame.event.Event(
                pygame.MOUSEMOTION,
                pos=self.menu.rects[RESTART].center,
                rel=(0, 0),
                buttons=(0, 0, 0),
            )
            hover_restart_again = pygame.event.Event(
                pygame.MOUSEMOTION,
                pos=self.menu.rects[RESTART].center,
                rel=(1, 0),
                buttons=(0, 0, 0),
            )
            hover_options = pygame.event.Event(
                pygame.MOUSEMOTION,
                pos=self.menu.rects[OPTIONS].center,
                rel=(0, 8),
                buttons=(0, 0, 0),
            )
            self.menu.handle([hover_restart, hover_restart_again, hover_options], window, dest)
            self.assertEqual(heard, ["pause_move", "pause_move"])
            self.assertEqual(self.menu.ACTIONS[self.menu.selected], OPTIONS)

            heard.clear()
            chosen = self.menu.handle(
                [pygame.event.Event(pygame.MOUSEBUTTONDOWN, pos=self.menu.rects[RESUME].center, button=1)],
                window,
                dest,
            )
            self.assertEqual(chosen, RESUME)
            self.assertEqual(heard, ["pause_select"])

            heard.clear()
            enter = self.menu.handle(
                [pygame.event.Event(pygame.KEYDOWN, key=pygame.K_RETURN, mod=0, unicode="", scancode=0)],
                window,
                dest,
            )
            self.assertEqual(enter, RESUME)
            self.assertEqual(heard, ["pause_select"])

            heard.clear()
            escaped = self.menu.handle(
                [pygame.event.Event(pygame.KEYDOWN, key=pygame.K_ESCAPE, mod=0, unicode="", scancode=0)],
                window,
                dest,
            )
            self.assertEqual(escaped, RESUME)
            self.assertEqual(heard, [])
        finally:
            pause_menu.play = original

    def test_pause_and_resume_play_state_cues(self):
        import main as main_mod

        heard = []
        original = main_mod.play

        def remember(name):
            heard.append(name)
            return original(name)

        main_mod.play = remember
        os.environ["ASTRO_DEMO"] = "1"
        os.environ["ASTRO_FAST"] = "1"
        os.environ["ASTRO_MAX_FRAMES"] = "40"
        os.environ["ASTRO_PAUSE_FRAME"] = "16"
        os.environ["ASTRO_RESUME_FRAME"] = "28"
        log_path = os.path.join(ROOT, "game_state.jsonl")
        original_log = None
        if os.path.exists(log_path):
            with open(log_path, "rb") as handle:
                original_log = handle.read()
        import logger

        logger._frame_count = 0
        logger._state_log_initialized = False
        logger._event_log_initialized = False
        try:
            main_mod.main()
        finally:
            main_mod.play = original
            if original_log is None:
                if os.path.exists(log_path):
                    os.remove(log_path)
            else:
                with open(log_path, "wb") as handle:
                    handle.write(original_log)
            for name in (
                "ASTRO_DEMO",
                "ASTRO_FAST",
                "ASTRO_MAX_FRAMES",
                "ASTRO_PAUSE_FRAME",
                "ASTRO_RESUME_FRAME",
            ):
                os.environ.pop(name, None)
        self.assertIn("pause_open", heard)
        self.assertIn("pause_close", heard)
        self.assertEqual(heard.count("pause_open"), 1)
        self.assertEqual(heard.count("pause_close"), 1)
        self.assertLess(heard.index("pause_open"), heard.index("pause_close"))


if __name__ == "__main__":
    unittest.main()
