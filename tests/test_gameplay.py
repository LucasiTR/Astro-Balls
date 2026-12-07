import json
import os
import tempfile
import unittest

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

import pygame
from asteroid import Asteroid
from asteroidfield import AsteroidField
from constants import ASTEROID_MIN_RADIUS, PLAYER_SPEED, SCREEN_HEIGHT, SCREEN_WIDTH
from controls import TouchController
from main import begin_round
from main_menu import MainMenu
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

    def test_thrust_follows_the_nose(self):
        player = Player(100, 100)
        nose = player.triangle()[0] - player.position
        player.move(1)
        delta = player.position - pygame.Vector2(100, 100)
        self.assertGreater(delta.dot(nose), 0)
        # Rotation 0 points down the screen, the same vector the triangle uses.
        self.assertAlmostEqual(player.position.y, 100 + PLAYER_SPEED)
        self.assertAlmostEqual(player.position.x, 100)

    def test_touch_thrust_uses_the_same_direction(self):
        player = Player(100, 100)
        player.touch["thrust"] = True
        player.update(1)
        self.assertAlmostEqual(player.position.y, 100 + PLAYER_SPEED)

    def test_keyboard_thrust_uses_the_same_direction(self):
        player = Player(100, 100)
        original = pygame.key.get_pressed

        class Held:
            def __getitem__(self, key):
                return 1 if key == pygame.K_w else 0

        pygame.key.get_pressed = lambda: Held()
        try:
            player.update(1)
        finally:
            pygame.key.get_pressed = original
        self.assertAlmostEqual(player.position.y, 100 + PLAYER_SPEED)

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
        left = (self.touch.joy_center[0] - 50, self.touch.joy_center[1])
        signals = self.touch.process_events(
            [pygame.event.Event(pygame.MOUSEBUTTONDOWN, pos=left, button=1)],
            self.window,
            self.dest,
        )
        self.assertTrue(signals["rotate_left"])
        self.assertFalse(signals["shoot"])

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


if __name__ == "__main__":
    unittest.main()
