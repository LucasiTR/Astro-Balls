import os
import unittest

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

import pygame
from asteroid import Asteroid
from constants import (
    ASTEROID_MIN_RADIUS,
    COLOR_ASTEROID_LARGE,
    SCREEN_HEIGHT,
    SCREEN_WIDTH,
)
from controls import TouchController
from holiday_event import (
    COLOR_ICE_HIGHLIGHT,
    COLOR_SNOW,
    HOLIDAY_EVENT_ENABLED,
    ICE_VARIANTS,
    MAX_ASTEROID_SPRITES,
    MAX_FLAKE_SPRITES,
    MAX_PLAY_FLAKES,
    asteroid_cache_size,
    asteroid_frost_marks,
    draw_ice_shatter,
    shard_cache_size,
    shatter_shard_count,
    spawn_ice_shatter,
    update_ice_shatter,
    asteroid_icicles,
    asteroid_sprite,
    burst_from_rock,
    clear_sprite_caches,
    flake_cache_size,
    is_enabled,
    play_flake_count,
    play_snow,
    reset,
    set_enabled,
    ui_flake_count,
    update_play,
    update_ui,
)
from main_menu import MainMenu, main_menu_rects
from pause_menu import PauseMenu, pause_button_rect, pause_menu_rects
from viewport import fit_rect
from widgets import draw_glow_button

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def setUpModule():
    pygame.init()
    pygame.display.set_mode((SCREEN_WIDTH, SCREEN_HEIGHT))


def _has_color_near_rim(surface, rock, color):
    """Circle strokes land on nearby pixels. Search a small band around the rim."""
    cx, cy, radius = int(rock.position.x), int(rock.position.y), int(rock.radius)
    for dx in range(-radius - 2, radius + 3):
        for dy in range(-radius - 2, radius + 3):
            dist = (dx * dx + dy * dy) ** 0.5
            if abs(dist - radius) > 2.5:
                continue
            x, y = cx + dx, cy + dy
            if 0 <= x < SCREEN_WIDTH and 0 <= y < SCREEN_HEIGHT:
                if surface.get_at((x, y))[:3] == color:
                    return True
    return False


def _has_icicles_below(surface, rock):
    """Icicles hang past the hit circle. Look for ice pixels under the rock."""
    cx, cy, radius = int(rock.position.x), int(rock.position.y), int(rock.radius)
    ice = {
        COLOR_SNOW,
        COLOR_ICE_HIGHLIGHT,
        (214, 236, 248),
        (170, 214, 236),
        (168, 214, 236),
    }
    for y in range(cy + radius + 2, min(SCREEN_HEIGHT, cy + radius + int(radius * 0.55) + 4)):
        for x in range(max(0, cx - radius), min(SCREEN_WIDTH, cx + radius + 1)):
            if surface.get_at((x, y))[:3] in ice:
                return True
    return False


def _has_frost_inside(surface, rock):
    from holiday_event import COLOR_FROST, COLOR_FROST_DIM, COLOR_ICE_CORE, COLOR_ICE_HIGHLIGHT, COLOR_SNOW

    cx, cy, radius = int(rock.position.x), int(rock.position.y), int(rock.radius)
    frost = {COLOR_FROST_DIM, COLOR_SNOW, COLOR_FROST, COLOR_ICE_CORE, COLOR_ICE_HIGHLIGHT}
    for dx in range(-radius + 2, radius - 1):
        for dy in range(-radius + 2, 1):
            x, y = cx + dx, cy + dy
            if 0 <= x < SCREEN_WIDTH and 0 <= y < SCREEN_HEIGHT:
                if surface.get_at((x, y))[:3] in frost:
                    return True
    return False


class HolidayToggleTests(unittest.TestCase):
    def tearDown(self):
        set_enabled(None)
        os.environ.pop("ASTRO_HOLIDAY", None)
        reset()

    def test_holiday_event_is_on_by_default(self):
        set_enabled(None)
        os.environ.pop("ASTRO_HOLIDAY", None)
        self.assertTrue(HOLIDAY_EVENT_ENABLED)
        self.assertTrue(is_enabled())

    def test_flag_and_env_can_turn_the_theme_off(self):
        set_enabled(False)
        self.assertFalse(is_enabled())
        set_enabled(True)
        self.assertTrue(is_enabled())
        set_enabled(None)
        os.environ["ASTRO_HOLIDAY"] = "0"
        self.assertFalse(is_enabled())
        os.environ["ASTRO_HOLIDAY"] = "1"
        self.assertTrue(is_enabled())


class HolidaySnowTests(unittest.TestCase):
    def setUp(self):
        set_enabled(True)
        reset()
        Asteroid.containers = (pygame.sprite.Group(),)

    def tearDown(self):
        set_enabled(None)
        reset()

    def test_ambient_snow_appears_and_falls(self):
        update_play(1 / 60)
        self.assertGreater(play_flake_count(), 8)
        first = play_flake_count()
        update_play(0.25)
        self.assertGreaterEqual(play_flake_count(), first)

    def test_rocks_shed_frost_as_they_move(self):
        rock = Asteroid(400, 300, ASTEROID_MIN_RADIUS * 3)
        rock.velocity = pygame.Vector2(80, 10)
        reset()
        before = play_flake_count()
        for _ in range(45):
            rock.update(1 / 60)
            update_play(1 / 60, (rock,))
        self.assertGreater(play_flake_count(), before)
        rock_flakes = [flake for flake in play_snow().flakes if flake.get("kind") == "rock"]
        self.assertGreater(len(rock_flakes), 4)
        self.assertTrue(all(flake["size"] >= 2 for flake in rock_flakes))

    def test_rock_snow_draws_bright_enough_to_see(self):
        rock = Asteroid(400, 300, ASTEROID_MIN_RADIUS * 3)
        rock.velocity = pygame.Vector2(70, 8)
        reset()
        for _ in range(36):
            rock.update(1 / 60)
            update_play(1 / 60, (rock,))
        surface = pygame.Surface((SCREEN_WIDTH, SCREEN_HEIGHT))
        surface.fill((4, 6, 16))
        play_snow().draw(surface)
        bright = 0
        for flake in play_snow().flakes:
            if flake.get("kind") != "rock":
                continue
            pixel = surface.get_at((int(flake["x"]) % SCREEN_WIDTH, int(flake["y"]) % SCREEN_HEIGHT))[:3]
            if sum(pixel) >= sum(COLOR_SNOW) - 30:
                bright += 1
        self.assertGreater(bright, 3)

    def test_split_bursts_frost_without_changing_the_split(self):
        rock = Asteroid(200, 200, ASTEROID_MIN_RADIUS * 3)
        rock.velocity = pygame.Vector2(40, 0)
        radius_before = rock.radius
        reset()
        rock.split()
        children = [
            sprite
            for sprite in Asteroid.containers[0]
            if sprite.radius == ASTEROID_MIN_RADIUS * 2
        ]
        self.assertEqual(len(children), 2)
        self.assertEqual(radius_before, ASTEROID_MIN_RADIUS * 3)
        self.assertGreater(play_flake_count(), 0)

    def test_flake_count_stays_capped(self):
        rock = Asteroid(100, 100, ASTEROID_MIN_RADIUS * 3)
        rock.velocity = pygame.Vector2(120, 0)
        for _ in range(40):
            burst_from_rock(rock.position, rock.radius)
            update_play(1 / 60, (rock,))
        self.assertLessEqual(play_flake_count(), MAX_PLAY_FLAKES)

    def test_paused_dt_does_not_move_play_snow(self):
        update_play(1 / 60)
        field = __import__("holiday_event").play_snow()
        snapshot = [(flake["x"], flake["y"], flake["life"]) for flake in field.flakes]
        update_play(0.0)
        after = [(flake["x"], flake["y"], flake["life"]) for flake in field.flakes]
        self.assertEqual(snapshot, after)

    def test_ui_snow_drifts_off_pause_buttons(self):
        rects = list(pause_menu_rects().values())
        reset()
        for _ in range(30):
            update_ui(1 / 60, rects)
        self.assertGreater(ui_flake_count(), 0)

    def test_turning_the_theme_off_stops_new_snow(self):
        update_play(1 / 60)
        self.assertGreater(play_flake_count(), 0)
        set_enabled(False)
        self.assertEqual(play_flake_count(), 0)
        update_play(1 / 60)
        self.assertEqual(play_flake_count(), 0)


class HolidayAudioTests(unittest.TestCase):
    def setUp(self):
        import audio

        self.audio = audio
        audio.init()
        set_enabled(True)
        audio.set_output(1.0, False)

    def tearDown(self):
        set_enabled(None)
        self.audio.set_output(1.0, False)

    def test_holiday_pause_cues_use_sleigh_bells(self):
        audio = self.audio
        for name in ("sleigh_bells", "sleigh_bells_2", "sleigh_bells_3"):
            self.assertIn(name, audio._sounds)
        heard = [audio.cue_name(cue) for cue in ("pause_open", "pause_move", "pause_select", "pause_close")]
        self.assertTrue(all(name.startswith("sleigh_bells") for name in heard))
        self.assertGreaterEqual(len(set(heard)), 2)
        length = audio._sounds["sleigh_bells"].get_length()
        self.assertGreaterEqual(length, 0.25)
        self.assertLessEqual(length, 0.45)
        self.assertTrue(os.path.exists(os.path.join(ROOT, "assets", "sounds", "SleighBells.wav")))

    def test_sleigh_bells_follow_volume_and_mute(self):
        audio = self.audio
        audio.set_output(0.35, False)
        self.assertAlmostEqual(audio._sounds["sleigh_bells"].get_volume(), 0.35, delta=0.02)
        audio.set_output(1.0, True)
        self.assertEqual(audio._sounds["sleigh_bells"].get_volume(), 0.0)
        self.assertEqual(audio._sounds["sleigh_bells_2"].get_volume(), 0.0)
        audio.play("pause_select")

    def test_holiday_off_keeps_the_original_pause_cues(self):
        set_enabled(False)
        audio = self.audio
        self.assertEqual(audio.cue_name("pause_open"), "pause_open")
        self.assertEqual(audio.cue_name("pause_close"), "pause_close")
        self.assertEqual(audio.cue_name("pause_move"), "pause_move")
        self.assertEqual(audio.cue_name("pause_select"), "pause_select")
        self.assertEqual(audio.cue_name("ui_tap"), "ui_tap")
        self.assertEqual(audio.cue_name("asteroid"), "asteroid")
        self.assertEqual(audio.cue_name("explosion"), "explosion")

    def test_holiday_rock_break_uses_ice_shatter_sound(self):
        audio = self.audio
        self.assertIn("ice_shatter", audio._sounds)
        self.assertEqual(audio.cue_name("asteroid"), "ice_shatter")
        self.assertEqual(audio.cue_name("explosion"), "explosion")
        length = audio._sounds["ice_shatter"].get_length()
        self.assertGreaterEqual(length, 0.35)
        self.assertLessEqual(length, 0.55)
        self.assertTrue(os.path.exists(os.path.join(ROOT, "assets", "sounds", "IceShatter.wav")))
        audio.set_output(0.4, False)
        self.assertAlmostEqual(audio._sounds["ice_shatter"].get_volume(), 0.4, delta=0.02)
        audio.set_output(1.0, True)
        self.assertEqual(audio._sounds["ice_shatter"].get_volume(), 0.0)
        # Ship explosion stays the original cue even in holiday mode.
        self.assertEqual(audio.cue_name("explosion"), "explosion")


class HolidayLookTests(unittest.TestCase):
    def setUp(self):
        set_enabled(True)
        reset()
        Asteroid.containers = (pygame.sprite.Group(),)

    def tearDown(self):
        set_enabled(None)
        reset()

    def test_frosted_rock_keeps_its_radius_and_outline_color(self):
        rock = Asteroid(80, 80, ASTEROID_MIN_RADIUS * 3)
        surface = pygame.Surface((SCREEN_WIDTH, SCREEN_HEIGHT))
        surface.fill((4, 6, 16))
        rock.draw(surface)
        self.assertEqual(rock.radius, ASTEROID_MIN_RADIUS * 3)
        self.assertEqual(rock.color(), COLOR_ASTEROID_LARGE)
        self.assertTrue(_has_color_near_rim(surface, rock, COLOR_ASTEROID_LARGE))
        self.assertTrue(_has_frost_inside(surface, rock))
        self.assertTrue(_has_icicles_below(surface, rock))

    def test_icicles_are_stable_and_scale_with_radius(self):
        large = Asteroid(200, 180, ASTEROID_MIN_RADIUS * 3)
        small = Asteroid(200, 180, ASTEROID_MIN_RADIUS)
        first = asteroid_icicles(large)
        large.position += pygame.Vector2(40, 12)
        moved = asteroid_icicles(large)
        self.assertEqual(len(first), len(moved))
        self.assertGreaterEqual(len(first), 4)
        self.assertGreater(len(first), len(asteroid_icicles(small)))
        for before, after in zip(first, moved):
            self.assertAlmostEqual(before["length"], after["length"])
            self.assertGreater(before["tip"].y, large.position.y - 40)
        for icicle in first:
            self.assertGreater(icicle["tip"].y, 180 + large.radius - 2)
        again = asteroid_icicles(Asteroid(200, 180, ASTEROID_MIN_RADIUS * 3))
        self.assertEqual(
            [(round(item["length"], 4), round(item["width"], 4)) for item in first],
            [(round(item["length"], 4), round(item["width"], 4)) for item in again],
        )

    def test_organic_frost_marks_are_stable_and_stay_inside_the_rock(self):
        rock = Asteroid(220, 190, ASTEROID_MIN_RADIUS * 3)
        first = asteroid_frost_marks(rock)
        rock.position += pygame.Vector2(36, 14)
        moved = asteroid_frost_marks(rock)
        self.assertEqual(first["sheen_side"], moved["sheen_side"])
        self.assertEqual(len(first["blobs"]), len(moved["blobs"]))
        self.assertGreaterEqual(len(first["blobs"]), 5)
        self.assertGreaterEqual(len(first["glints"]), 2)
        for before, after in zip(first["blobs"], moved["blobs"]):
            self.assertAlmostEqual(before["dx"], after["dx"])
            self.assertAlmostEqual(before["rx"], after["rx"])
            reach = (before["dx"] ** 2 + before["dy"] ** 2) ** 0.5 + max(before["rx"], before["ry"])
            self.assertLess(reach, rock.radius + 1)
        again = asteroid_frost_marks(Asteroid(220, 190, ASTEROID_MIN_RADIUS * 3))
        self.assertEqual(first["sheen_side"], again["sheen_side"])
        self.assertEqual(
            [round(blob["rx"], 4) for blob in first["blobs"]],
            [round(blob["rx"], 4) for blob in again["blobs"]],
        )

    def test_frosted_rock_interior_has_soft_frost_without_facet_lines(self):
        rock = Asteroid(120, 120, ASTEROID_MIN_RADIUS * 3)
        surface = pygame.Surface((SCREEN_WIDTH, SCREEN_HEIGHT))
        surface.fill((4, 6, 16))
        rock.draw(surface)
        self.assertTrue(_has_frost_inside(surface, rock))
        # The old ice cracks were hard COLOR_ICE_EDGE strokes. Organic frost stays softer.
        hard_edge = 0
        cx, cy, radius = 120, 120, int(rock.radius)
        for dx in range(-radius + 8, radius - 7):
            for dy in range(-radius + 8, radius - 7):
                if dx * dx + dy * dy > (radius - 8) ** 2:
                    continue
                if surface.get_at((cx + dx, cy + dy))[:3] == (170, 214, 236):
                    hard_edge += 1
        self.assertLess(hard_edge, 8)

    def test_icicles_do_not_change_collision_radius(self):
        left = Asteroid(0, 0, 20)
        right = Asteroid(41, 0, 20)
        self.assertEqual(left.radius, 20)
        self.assertFalse(left.collides_with(right))
        right.position.x = 40
        self.assertTrue(left.collides_with(right))

    def test_plain_rock_draw_returns_when_the_theme_is_off(self):
        set_enabled(False)
        rock = Asteroid(90, 90, ASTEROID_MIN_RADIUS * 2)
        surface = pygame.Surface((SCREEN_WIDTH, SCREEN_HEIGHT))
        surface.fill((0, 0, 0))
        rock.draw(surface)
        self.assertTrue(_has_color_near_rim(surface, rock, rock.color()))
        self.assertFalse(_has_frost_inside(surface, rock))
        self.assertFalse(_has_icicles_below(surface, rock))

    def test_holiday_buttons_keep_their_hit_targets(self):
        menu = MainMenu()
        rects = main_menu_rects()
        self.assertEqual(menu.play_rect, rects["play"])
        pause = pause_button_rect()
        self.assertEqual(pause.size, (128, 52))
        window = (SCREEN_WIDTH, SCREEN_HEIGHT)
        dest = fit_rect(window)
        choice = menu.process_events(
            [pygame.event.Event(pygame.MOUSEBUTTONDOWN, pos=menu.play_rect.center, button=1)],
            window,
            dest,
        )
        self.assertEqual(choice, "PLAYING")
        pause_menu = PauseMenu()
        chosen = pause_menu.handle(
            [pygame.event.Event(pygame.MOUSEBUTTONDOWN, pos=pause_menu.rects["resume"].center, button=1)],
            window,
            dest,
        )
        self.assertEqual(chosen, "resume")

    def test_holiday_draw_does_not_cover_button_labels(self):
        surface = pygame.Surface((SCREEN_WIDTH, SCREEN_HEIGHT))
        surface.fill((4, 6, 16))
        font = pygame.font.Font(None, 36)
        rect = pygame.Rect(380, 300, 520, 70)
        draw_glow_button(surface, rect, "RESUME", font, selected=True)
        # Center of the label stays dark ink on the white button, not snow-white.
        center = surface.get_at(rect.center)[:3]
        self.assertLess(sum(center), 200)

    def test_pause_chip_and_flight_controls_stay_apart(self):
        touch = TouchController()
        touch.set_joy_size("large")
        button = pause_button_rect()
        self.assertFalse(button.collidepoint(touch.joy_center))
        self.assertFalse(button.collidepoint(touch.fire_center))
        self.assertFalse(button.collidepoint(touch.thrust_center))

    def test_pause_menu_and_game_over_still_draw_with_frost(self):
        from game_over import GameOverScreen
        from main_menu import load_font

        surface = pygame.Surface((SCREEN_WIDTH, SCREEN_HEIGHT))
        surface.fill((4, 6, 16))
        PauseMenu().draw(surface)
        self.assertNotEqual(pygame.transform.average_color(surface)[:3], (4, 6, 16))
        over = GameOverScreen(load_font(28, bold=True), load_font(64, bold=True), load_font(40, bold=True))
        over.begin(120, False)
        over.draw(surface)
        self.assertEqual(over.menu_rect.width, 520)

    def test_asteroid_and_snowflake_sprites_are_cached_and_bounded(self):
        clear_sprite_caches()
        rock = Asteroid(160, 160, ASTEROID_MIN_RADIUS * 3)
        surface = pygame.Surface((SCREEN_WIDTH, SCREEN_HEIGHT))
        surface.fill((4, 6, 16))
        rock.draw(surface)
        first = asteroid_cache_size()
        self.assertGreaterEqual(first, 1)
        rock.draw(surface)
        self.assertEqual(asteroid_cache_size(), first)
        sprite_a, anchor_a = asteroid_sprite(rock.radius, rock.color(), 0)
        sprite_b, anchor_b = asteroid_sprite(rock.radius, rock.color(), 0)
        self.assertIs(sprite_a, sprite_b)
        self.assertEqual(anchor_a, anchor_b)

        update_play(1 / 60)
        play_snow().draw(surface)
        flakes_cached = flake_cache_size()
        self.assertGreaterEqual(flakes_cached, 1)
        play_snow().draw(surface)
        self.assertEqual(flake_cache_size(), flakes_cached)

        # Many seeds still share the small variant set. The cache cannot grow forever.
        for index in range(40):
            extra = Asteroid(40 + index, 80, ASTEROID_MIN_RADIUS * (1 + index % 3))
            extra.ice_seed = 1000 + index
            extra.draw(surface)
        self.assertLessEqual(asteroid_cache_size(), MAX_ASTEROID_SPRITES)
        self.assertLessEqual(asteroid_cache_size(), 3 * ICE_VARIANTS)
        self.assertGreater(asteroid_cache_size(), 3)
        self.assertLessEqual(flake_cache_size(), MAX_FLAKE_SPRITES)

    def test_ice_shatter_spawns_shards_and_keeps_the_cache_bounded(self):
        from holiday_event import MAX_SHARD_SPRITES, reset

        clear_sprite_caches()
        reset()
        set_enabled(True)
        spawn_ice_shatter(pygame.Vector2(400, 300), 60)
        self.assertGreaterEqual(shatter_shard_count(), 8)
        surface = pygame.Surface((SCREEN_WIDTH, SCREEN_HEIGHT))
        surface.fill((4, 6, 16))
        draw_ice_shatter(surface)
        first = shard_cache_size()
        self.assertGreaterEqual(first, 1)
        update_ice_shatter(1 / 60)
        draw_ice_shatter(surface)
        self.assertLessEqual(shard_cache_size(), MAX_SHARD_SPRITES)
        # A second draw reuses the cached shard sprites.
        before = shard_cache_size()
        draw_ice_shatter(surface)
        self.assertEqual(shard_cache_size(), before)
        for _ in range(12):
            spawn_ice_shatter(pygame.Vector2(200, 200), 40)
            draw_ice_shatter(surface)
        self.assertLessEqual(shard_cache_size(), MAX_SHARD_SPRITES)
        update_ice_shatter(1.0)
        self.assertEqual(shatter_shard_count(), 0)

    def test_holiday_off_keeps_the_original_break_visual(self):
        from holiday_event import reset

        reset()
        set_enabled(False)
        spawn_ice_shatter(pygame.Vector2(300, 300), 40)
        self.assertEqual(shatter_shard_count(), 0)


if __name__ == "__main__":
    unittest.main()
