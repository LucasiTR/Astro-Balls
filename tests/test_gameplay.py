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
    SCREEN_HEIGHT,
    SCREEN_WIDTH,
)
from controls import TouchController
from main import begin_round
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
        player.beam_energy = 1.0
        self.assertFalse(player.beam_is_ready())
        player.score = 2000
        self.assertTrue(player.beam_is_ready())
        ahead = Asteroid(200, 400, ASTEROID_MIN_RADIUS * 2)
        aside = Asteroid(520, 400, ASTEROID_MIN_RADIUS)
        origin, direction, length = player.beam_segment()
        self.assertTrue(segment_hits_circle(origin, direction, length, ahead.position, ahead.radius))
        self.assertFalse(segment_hits_circle(origin, direction, length, aside.position, aside.radius))
        # The FIRE flag is what the touch fire button sets.
        player.touch["shoot"] = True
        player.update(1 / 60)
        self.assertTrue(player.beam_fired)
        self.assertFalse(player.beam_is_ready())
        self.assertLess(player.beam_energy, 1.0)


class BackgroundUnlockTests(unittest.TestCase):
    def test_milestones_unlock_backgrounds(self):
        self.assertEqual([bg["id"] for bg in unlocked_backgrounds(0)], ["starfield", "nebula"])
        self.assertEqual(
            [bg["id"] for bg in unlocked_backgrounds(999)],
            ["starfield", "nebula"],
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


if __name__ == "__main__":
    unittest.main()
