import os
import unittest

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

import pygame
from constants import SCREEN_HEIGHT, SCREEN_WIDTH
from controls import TouchController
from game_over import GameOverScreen
from main_menu import MainMenu, load_font, main_menu_rects
from viewport import (
    LOGICAL_SIZE,
    ScreenScaler,
    event_logical_pos,
    fit_playfield,
    fit_rect,
    logical_to_screen,
    present,
    resize_event_size,
    screen_to_logical,
)

# Desktop, laptop, ultrawide, tablet, and tall-phone landscape sizes.
# Nothing Phone (2) is 2412x1080 in landscape (about 20:9).
DISPLAYS = (
    ("logical", (SCREEN_WIDTH, SCREEN_HEIGHT)),
    ("1080p", (1920, 1080)),
    ("laptop", (1366, 768)),
    ("small laptop", (1280, 800)),
    ("720p window", (1024, 576)),
    ("ultrawide 21:9", (3440, 1440)),
    ("ultrawide 2560", (2560, 1080)),
    ("square", (1000, 1000)),
    ("tablet 4:3", (2048, 1536)),
    ("tablet 16:10", (2560, 1600)),
    ("nothing phone 2", (2412, 1080)),
    ("android 20:9", (2400, 1080)),
    ("android 19.5:9", (2340, 1080)),
    ("phone portrait", (1080, 2412)),
)


def setUpModule():
    pygame.init()
    pygame.display.set_mode((SCREEN_WIDTH, SCREEN_HEIGHT))


def _mouse(pos):
    return pygame.event.Event(pygame.MOUSEBUTTONDOWN, pos=(int(round(pos[0])), int(round(pos[1]))), button=1)


def _finger(pos, window_size, finger_id=1):
    return pygame.event.Event(
        pygame.FINGERDOWN,
        finger_id=finger_id,
        x=pos[0] / window_size[0],
        y=pos[1] / window_size[1],
        dx=0,
        dy=0,
    )


class FitPlayfieldTests(unittest.TestCase):
    def test_same_size_window_is_unscaled(self):
        dest, scale = fit_playfield((SCREEN_WIDTH, SCREEN_HEIGHT))
        self.assertEqual(dest, pygame.Rect(0, 0, SCREEN_WIDTH, SCREEN_HEIGHT))
        self.assertAlmostEqual(scale, 1.0)

    def test_each_display_keeps_aspect_and_stays_inside_the_window(self):
        logical_aspect = SCREEN_WIDTH / SCREEN_HEIGHT
        for name, window in DISPLAYS:
            with self.subTest(name=name, window=window):
                dest, scale = fit_playfield(window)
                self.assertGreater(scale, 0)
                self.assertGreaterEqual(dest.w, 1)
                self.assertGreaterEqual(dest.h, 1)
                self.assertGreaterEqual(dest.x, 0)
                self.assertGreaterEqual(dest.y, 0)
                self.assertLessEqual(dest.right, window[0])
                self.assertLessEqual(dest.bottom, window[1])
                # One axis fills the window. The other is letterboxed, never stretched.
                self.assertTrue(dest.w == window[0] or dest.h == window[1])
                self.assertAlmostEqual(dest.w / dest.h, logical_aspect, delta=0.01)
                self.assertEqual(fit_rect(window), dest)
                leftover_x = window[0] - dest.w
                leftover_y = window[1] - dest.h
                if window[0] / window[1] > logical_aspect + 1e-6:
                    # A 1px leftover can vanish into integer centering, as on 1366x768.
                    self.assertGreaterEqual(leftover_x, 0)
                    self.assertEqual(dest.h, window[1])
                    if leftover_x >= 2:
                        self.assertGreater(dest.x, 0)
                elif window[0] / window[1] < logical_aspect - 1e-6:
                    self.assertGreaterEqual(leftover_y, 0)
                    self.assertEqual(dest.w, window[0])
                    if leftover_y >= 2:
                        self.assertGreater(dest.y, 0)

    def test_invalid_size_falls_back_to_the_logical_playfield(self):
        dest, scale = fit_playfield((0, 0))
        self.assertEqual(dest.size, LOGICAL_SIZE)
        self.assertEqual(scale, 1.0)


class CoordinateRoundTripTests(unittest.TestCase):
    SAMPLE_POINTS = (
        (0, 0),
        (SCREEN_WIDTH - 1, 0),
        (0, SCREEN_HEIGHT - 1),
        (SCREEN_WIDTH - 1, SCREEN_HEIGHT - 1),
        (SCREEN_WIDTH / 2, SCREEN_HEIGHT / 2),
        (16, 12),
        (SCREEN_WIDTH - 16, 12),
        (140, SCREEN_HEIGHT - 150),
        (SCREEN_WIDTH - 120, SCREEN_HEIGHT - 250),
        (SCREEN_WIDTH - 250, SCREEN_HEIGHT - 120),
    )

    def test_logical_to_screen_to_logical_round_trip(self):
        for name, window in DISPLAYS:
            dest = fit_rect(window)
            for point in self.SAMPLE_POINTS:
                with self.subTest(name=name, point=point):
                    screen = logical_to_screen(point, dest)
                    back = screen_to_logical(screen, dest)
                    self.assertIsNotNone(back)
                    self.assertAlmostEqual(back[0], point[0], delta=0.51)
                    self.assertAlmostEqual(back[1], point[1], delta=0.51)
                    again = logical_to_screen(back, dest)
                    self.assertAlmostEqual(again[0], screen[0], delta=0.51)
                    self.assertAlmostEqual(again[1], screen[1], delta=0.51)

    def test_mouse_and_finger_events_land_on_the_same_logical_pixel(self):
        for name, window in DISPLAYS:
            dest = fit_rect(window)
            logical = (SCREEN_WIDTH / 2, SCREEN_HEIGHT / 2)
            screen = logical_to_screen(logical, dest)
            mouse = event_logical_pos(_mouse(screen), window, dest)
            finger = event_logical_pos(_finger(screen, window), window, dest)
            with self.subTest(name=name):
                self.assertIsNotNone(mouse)
                self.assertIsNotNone(finger)
                self.assertAlmostEqual(mouse[0], logical[0], delta=1.5)
                self.assertAlmostEqual(mouse[1], logical[1], delta=1.5)
                self.assertAlmostEqual(finger[0], mouse[0], delta=1.5)
                self.assertAlmostEqual(finger[1], mouse[1], delta=1.5)

    def test_letterbox_taps_are_ignored(self):
        dest = fit_rect((2412, 1080))
        self.assertGreater(dest.x, 0)
        self.assertIsNone(event_logical_pos(_mouse((8, 540)), (2412, 1080), dest))
        dest = fit_rect((1000, 1000))
        self.assertGreater(dest.y, 0)
        self.assertIsNone(event_logical_pos(_mouse((500, 8)), (1000, 1000), dest))

    def test_pixel_finger_coordinates_are_not_scaled_twice(self):
        window = (1920, 1080)
        dest = fit_rect(window)
        event = pygame.event.Event(pygame.FINGERDOWN, finger_id=1, x=960, y=540, dx=0, dy=0)
        pos = event_logical_pos(event, window, dest)
        self.assertAlmostEqual(pos[0], SCREEN_WIDTH / 2, delta=1.5)
        self.assertAlmostEqual(pos[1], SCREEN_HEIGHT / 2, delta=1.5)


class ResizeEventTests(unittest.TestCase):
    def test_scaler_tracks_a_chain_of_desktop_and_mobile_resizes(self):
        scaler = ScreenScaler((SCREEN_WIDTH, SCREEN_HEIGHT))
        sequence = (
            (1920, 1080),
            (1366, 768),
            (3440, 1440),
            (2412, 1080),
            (1024, 768),
            (SCREEN_WIDTH, SCREEN_HEIGHT),
        )
        logical = main_menu_rects()["play"].center
        for window in sequence:
            dest = scaler.update(window)
            self.assertEqual(scaler.window_size, window)
            self.assertEqual(dest, fit_rect(window))
            screen = scaler.logical_to_screen(logical)
            back = scaler.screen_to_logical(screen)
            self.assertAlmostEqual(back[0], logical[0], delta=0.51)
            self.assertAlmostEqual(back[1], logical[1], delta=0.51)

    def test_resize_events_from_pygame_1_and_2_update_the_scaler(self):
        scaler = ScreenScaler((SCREEN_WIDTH, SCREEN_HEIGHT))
        events = (
            pygame.event.Event(pygame.VIDEORESIZE, w=1920, h=1080, size=(1920, 1080)),
            pygame.event.Event(pygame.WINDOWRESIZED, x=1366, y=768),
            pygame.event.Event(pygame.WINDOWSIZECHANGED, x=2412, y=1080),
        )
        expected = ((1920, 1080), (1366, 768), (2412, 1080))
        for event, window in zip(events, expected):
            self.assertEqual(resize_event_size(event), window)
            self.assertTrue(scaler.note_resize(event))
            self.assertEqual(scaler.window_size, window)
            self.assertEqual(scaler.dest, fit_rect(window))
        self.assertFalse(scaler.note_resize(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_a)))


class ScaledControlHitTests(unittest.TestCase):
    def _assert_menu_hits(self, window):
        scaler = ScreenScaler(window)
        menu = MainMenu()
        for name, rect, expected in (
            ("play", menu.play_rect, "PLAYING"),
            ("scores", menu.scores_rect, "SCORES"),
            ("options", menu.options_rect, "OPTIONS"),
        ):
            screen = scaler.logical_to_screen(rect.center)
            choice = menu.process_events([_mouse(screen)], scaler.window_size, scaler.dest)
            self.assertEqual(choice, expected, msg=f"{name} missed on {window}")
            finger_choice = menu.process_events(
                [_finger(screen, scaler.window_size)],
                scaler.window_size,
                scaler.dest,
            )
            self.assertEqual(finger_choice, expected, msg=f"{name} finger missed on {window}")

    def test_menu_buttons_stay_aligned_on_every_display(self):
        for name, window in DISPLAYS:
            with self.subTest(name=name, window=window):
                self._assert_menu_hits(window)

    def test_go_fire_and_stick_hitboxes_follow_the_scaled_window(self):
        for name, window in DISPLAYS:
            with self.subTest(name=name, window=window):
                scaler = ScreenScaler(window)
                touch = TouchController()
                fire = scaler.logical_to_screen(touch.fire_center)
                signals = touch.process_events([_mouse(fire)], scaler.window_size, scaler.dest)
                self.assertTrue(signals["shoot"])
                touch.process_events(
                    [pygame.event.Event(pygame.MOUSEBUTTONUP, pos=(int(fire[0]), int(fire[1])), button=1)],
                    scaler.window_size,
                    scaler.dest,
                )
                go = scaler.logical_to_screen(touch.thrust_center)
                signals = touch.process_events(
                    [_finger(go, scaler.window_size, finger_id=2)],
                    scaler.window_size,
                    scaler.dest,
                )
                self.assertTrue(signals["thrust"])
                touch.clear()
                stick = scaler.logical_to_screen(touch.joy_center)
                signals = touch.process_events([_mouse(stick)], scaler.window_size, scaler.dest)
                self.assertTrue(signals["stick_active"])

    def test_game_over_buttons_stay_aligned_after_resize(self):
        screen = GameOverScreen(load_font(28, bold=True), load_font(48, bold=True), load_font(32, bold=True))
        scaler = ScreenScaler((1920, 1080))
        screen.begin(20, False)
        scaler.update((2412, 1080))
        tap = scaler.logical_to_screen(screen.menu_rect.center)
        action = screen.handle([_mouse(tap)], scaler.window_size, scaler.dest)
        self.assertEqual(action, "menu")
        scaler.update((1366, 768))
        tap = scaler.logical_to_screen(screen.again_rect.center)
        action = screen.handle([_mouse(tap)], scaler.window_size, scaler.dest)
        self.assertEqual(action, "again")


class PresentTests(unittest.TestCase):
    def test_present_letterboxes_without_stretching_the_playfield(self):
        game = pygame.Surface((SCREEN_WIDTH, SCREEN_HEIGHT))
        game.fill((80, 240, 255))
        window = pygame.Surface((2412, 1080))
        dest = fit_rect(window.get_size())
        present(window, game, dest)
        self.assertEqual(window.get_at((10, 540))[:3], (4, 6, 16))
        self.assertEqual(window.get_at(dest.center)[:3], (80, 240, 255))
        self.assertEqual(window.get_at((dest.left + 2, dest.centery))[:3], (80, 240, 255))
        self.assertNotEqual(window.get_size(), game.get_size())
        self.assertAlmostEqual(dest.w / dest.h, SCREEN_WIDTH / SCREEN_HEIGHT, delta=0.01)


if __name__ == "__main__":
    unittest.main()
