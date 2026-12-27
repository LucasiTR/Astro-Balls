import os

import pygame
from leaderboard import LeaderboardManager
from text_effects import create_rainbow_title
from viewport import event_logical_pos
from widgets import draw_glow_button

import constants

_FONT_PATH = os.path.join(
    os.path.dirname(os.path.abspath(__file__)),
    "assets",
    "fonts",
    "Orbitron-VariableFont_wght.ttf",
)


def load_font(size: int, bold: bool = False) -> pygame.font.Font:
    """Prefer the bundled Orbitron file. The default font is inside pygame, so Android has it too."""
    try:
        font = pygame.font.Font(_FONT_PATH, size)
    except (pygame.error, FileNotFoundError, OSError):
        font = pygame.font.Font(None, size)
    if bold:
        font.set_bold(True)
    return font


def main_menu_rects():
    """Three stacked rectangles. Big enough for a thumb."""
    width, height, gap = 520, 78, 18
    x = (constants.SCREEN_WIDTH - width) // 2
    top = 250
    return {
        "play": pygame.Rect(x, top, width, height),
        "scores": pygame.Rect(x, top + height + gap, width, height),
        "options": pygame.Rect(x, top + 2 * (height + gap), width, height),
    }


class MainMenu:
    def __init__(self, leaderboard=None):
        self.font_title = load_font(72)
        self.font_options = load_font(32, bold=True)
        self.font_small = load_font(22, bold=True)
        self.font_button = load_font(40, bold=True)
        self.leaderboard = leaderboard or LeaderboardManager()
        rects = main_menu_rects()
        self.play_rect = rects["play"]
        self.scores_rect = rects["scores"]
        self.options_rect = rects["options"]
        # Older tests still look at these centers.
        self.play_center = self.play_rect.center
        self.leader_center = self.scores_rect.center
        self._load_settings()

    def _load_settings(self):
        from backgrounds import background_by_id, is_unlocked
        from difficulty import normalize_difficulty

        self.control_style = self.leaderboard.get_setting("control", "joystick")
        if self.control_style not in ("joystick", "dpad"):
            self.control_style = "joystick"
        self.joy_size = self.leaderboard.get_setting("joy_size", "large")
        if self.joy_size not in ("small", "medium", "large"):
            self.joy_size = "large"
        self.difficulty = normalize_difficulty(self.leaderboard.get_setting("difficulty", "medium"))
        self.background_id = self.leaderboard.get_setting("background", "starfield")
        if not is_unlocked(background_by_id(self.background_id), self.best_score()):
            self.background_id = "starfield"
        self.screen_shake = bool(self.leaderboard.get_setting("screen_shake", False))
        self.show_fps = bool(self.leaderboard.get_setting("show_fps", False))
        self.twinkle = bool(self.leaderboard.get_setting("twinkle", True))
        self.fire_mode = self.leaderboard.get_setting("fire_mode", "tap")
        if self.fire_mode not in ("tap", "classic"):
            self.fire_mode = "tap"
        self.stick_mode = self.leaderboard.get_setting("stick_mode", "flight")
        if self.stick_mode not in ("flight", "heading"):
            self.stick_mode = "flight"
        self.haptics = bool(self.leaderboard.get_setting("haptics", False))
        self.muted = bool(self.leaderboard.get_setting("muted", False))
        try:
            self.sfx_volume = float(self.leaderboard.get_setting("sfx_volume", 1.0))
        except (TypeError, ValueError):
            self.sfx_volume = 1.0
        self.sfx_volume = max(0.0, min(1.0, self.sfx_volume))

    def best_score(self):
        return self.leaderboard.best_score()

    def process_events(self, events, window_size, dest):
        """Return PLAYING, SCORES, OPTIONS, or None."""
        for event in events:
            if event.type == pygame.KEYDOWN:
                if event.key in (pygame.K_RETURN, pygame.K_SPACE):
                    return "PLAYING"
                if event.key == pygame.K_l:
                    return "SCORES"
                if event.key == pygame.K_o:
                    return "OPTIONS"
            if event.type == pygame.MOUSEBUTTONDOWN and getattr(event, "button", 1) != 1:
                continue
            if event.type not in (pygame.MOUSEBUTTONDOWN, pygame.FINGERDOWN):
                continue
            pos = event_logical_pos(event, window_size, dest)
            if pos is None:
                continue
            point = (int(pos[0]), int(pos[1]))
            if self.play_rect.collidepoint(point):
                return "PLAYING"
            if self.scores_rect.collidepoint(point):
                return "SCORES"
            if self.options_rect.collidepoint(point):
                return "OPTIONS"
        return None

    def draw(self, screen):
        title = self._title_surface()
        screen.blit(title, title.get_rect(center=(constants.SCREEN_WIDTH // 2, 140)))
        from holiday_event import decorate_heading, is_enabled

        if is_enabled():
            decorate_heading(screen, (constants.SCREEN_WIDTH // 2, 188), width=260)
            caption = self.font_small.render("Winter skies", True, (186, 220, 236))
            screen.blit(caption, caption.get_rect(center=(constants.SCREEN_WIDTH // 2, 210)))
        draw_glow_button(screen, self.play_rect, "PLAY", self.font_button)
        draw_glow_button(screen, self.scores_rect, "SCORES", self.font_button)
        draw_glow_button(screen, self.options_rect, "OPTIONS", self.font_button)
        hint = self.font_small.render(
            "Enter starts    O options    Esc back",
            True,
            constants.COLOR_TEXT_DIM,
        )
        screen.blit(hint, hint.get_rect(center=(constants.SCREEN_WIDTH // 2, constants.SCREEN_HEIGHT - 28)))

    def draw_scores(self, screen):
        from difficulty import difficulty_rules

        title = self.font_title.render("HIGH SCORES", True, constants.COLOR_HUD)
        screen.blit(title, title.get_rect(center=(constants.SCREEN_WIDTH // 2, 90)))
        scores = self.leaderboard.get_scores()
        if not scores:
            empty = self.font_options.render("No scores yet", True, (180, 180, 180))
            screen.blit(empty, empty.get_rect(center=(constants.SCREEN_WIDTH // 2, 240)))
        for index, entry in enumerate(scores):
            tag = difficulty_rules(entry.get("difficulty", "medium"))["label"]
            if "difficulty" not in entry:
                tag = ""
            line = self.font_options.render(
                f"{index + 1}.  {entry.get('name', '---'):<3}   {entry.get('score', 0)}   {tag}",
                True,
                constants.COLOR_HUD,
            )
            screen.blit(line, line.get_rect(center=(constants.SCREEN_WIDTH // 2, 180 + index * 52)))
        back = self.font_small.render("Esc, Enter, or tap to go back", True, constants.COLOR_TEXT_DIM)
        screen.blit(back, back.get_rect(center=(constants.SCREEN_WIDTH // 2, constants.SCREEN_HEIGHT - 48)))

    def _title_surface(self):
        try:
            return create_rainbow_title("ASTRO-BALLS", self.font_title, pygame.time.get_ticks() / 1000.0, alpha=255)
        except pygame.error:
            return self.font_title.render("ASTRO-BALLS", True, "white")
