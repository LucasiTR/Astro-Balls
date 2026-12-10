import os

import pygame
from backgrounds import BACKGROUNDS, background_by_id, is_unlocked
from leaderboard import LeaderboardManager
from text_effects import create_rainbow_title
from viewport import event_logical_pos

import constants

_FONT_PATH = os.path.join(
    os.path.dirname(os.path.abspath(__file__)),
    "assets",
    "fonts",
    "Orbitron-VariableFont_wght.ttf",
)


def load_font(size: int) -> pygame.font.Font:
    """Prefer the bundled Orbitron file. The default font is inside pygame, so Android has it too."""
    try:
        return pygame.font.Font(_FONT_PATH, size)
    except (pygame.error, FileNotFoundError, OSError):
        return pygame.font.Font(None, size)


class MainMenu:
    def __init__(self):
        self.font_title = load_font(72)
        self.font_options = load_font(28)
        self.font_small = load_font(22)
        self.leaderboard = LeaderboardManager()
        self.play_center = (constants.SCREEN_WIDTH // 2 - 160, constants.SCREEN_HEIGHT // 2 + 40)
        self.leader_center = (constants.SCREEN_WIDTH // 2 + 160, constants.SCREEN_HEIGHT // 2 + 40)
        self.radius = 64
        self.control_style = self.leaderboard.get_setting("control", "joystick")
        if self.control_style not in ("joystick", "dpad"):
            self.control_style = "joystick"
        self.background_id = self.leaderboard.get_setting("background", "starfield")
        self._layout()
        if not is_unlocked(background_by_id(self.background_id), self.best_score()):
            self.background_id = "starfield"

    def best_score(self):
        return self.leaderboard.best_score()

    def _layout(self):
        # Settings sit under PLAY / SCORES so those two circles stay where they were.
        self.joystick_rect = pygame.Rect(constants.SCREEN_WIDTH // 2 - 230, 508, 210, 46)
        self.dpad_rect = pygame.Rect(constants.SCREEN_WIDTH // 2 + 20, 508, 210, 46)
        self.bg_rects = []
        chip_w = 180
        gap = 8
        total = len(BACKGROUNDS) * chip_w + (len(BACKGROUNDS) - 1) * gap
        x = (constants.SCREEN_WIDTH - total) // 2
        for bg in BACKGROUNDS:
            rect = pygame.Rect(x, 568, chip_w, 52)
            self.bg_rects.append((bg, rect))
            x += chip_w + gap

    def process_events(self, events, window_size, dest):
        """Return PLAYING, SCORES, or None when the player is still on the menu."""
        for event in events:
            if event.type == pygame.KEYDOWN:
                if event.key in (pygame.K_RETURN, pygame.K_SPACE):
                    return "PLAYING"
                if event.key == pygame.K_l:
                    return "SCORES"
            if event.type == pygame.MOUSEBUTTONDOWN and getattr(event, "button", 1) != 1:
                continue
            if event.type not in (pygame.MOUSEBUTTONDOWN, pygame.FINGERDOWN):
                continue
            pos = event_logical_pos(event, window_size, dest)
            if pos is None:
                continue
            if self._hit_settings(pos):
                return None
            if self._hit(pos, self.play_center):
                return "PLAYING"
            if self._hit(pos, self.leader_center):
                return "SCORES"
        return None

    def _hit_settings(self, pos) -> bool:
        point = (int(pos[0]), int(pos[1]))
        if self.joystick_rect.collidepoint(point):
            self._choose_control("joystick")
            return True
        if self.dpad_rect.collidepoint(point):
            self._choose_control("dpad")
            return True
        best = self.best_score()
        for bg, rect in self.bg_rects:
            if rect.collidepoint(point) and is_unlocked(bg, best):
                self.background_id = bg["id"]
                self.leaderboard.set_setting("background", bg["id"])
                return True
            if rect.collidepoint(point):
                return True
        return False

    def _choose_control(self, style):
        self.control_style = style
        self.leaderboard.set_setting("control", style)

    def draw(self, screen):
        title = self._title_surface()
        title_rect = title.get_rect(center=(constants.SCREEN_WIDTH // 2, constants.SCREEN_HEIGHT // 3))
        screen.blit(title, title_rect)

        self._button(screen, self.play_center, "PLAY", (80, 220, 120))
        self._button(screen, self.leader_center, "SCORES", (80, 220, 220))
        self._draw_settings(screen)

        hint = self.font_small.render(
            "Enter starts    L scores    B beam at 2000    Esc back",
            True,
            constants.COLOR_TEXT_DIM,
        )
        hint_rect = hint.get_rect(center=(constants.SCREEN_WIDTH // 2, constants.SCREEN_HEIGHT - 48))
        screen.blit(hint, hint_rect)

    def draw_scores(self, screen):
        title = self.font_title.render("HIGH SCORES", True, "white")
        screen.blit(title, title.get_rect(center=(constants.SCREEN_WIDTH // 2, 120)))
        scores = self.leaderboard.get_scores()
        if not scores:
            empty = self.font_options.render("No scores yet", True, (180, 180, 180))
            screen.blit(empty, empty.get_rect(center=(constants.SCREEN_WIDTH // 2, 280)))
        for index, entry in enumerate(scores):
            line = self.font_options.render(
                f"{index + 1}.  {entry.get('name', '---'):<3}   {entry.get('score', 0)}",
                True,
                "white",
            )
            screen.blit(line, line.get_rect(center=(constants.SCREEN_WIDTH // 2, 230 + index * 48)))
        back = self.font_small.render("Esc, Enter, or tap to go back", True, (180, 180, 180))
        screen.blit(back, back.get_rect(center=(constants.SCREEN_WIDTH // 2, constants.SCREEN_HEIGHT - 48)))

    def _draw_settings(self, screen):
        self._choice(screen, self.joystick_rect, "JOYSTICK", self.control_style == "joystick")
        self._choice(screen, self.dpad_rect, "D-PAD", self.control_style == "dpad")
        best = self.best_score()
        for bg, rect in self.bg_rects:
            unlocked = is_unlocked(bg, best)
            selected = unlocked and bg["id"] == self.background_id
            if not unlocked:
                label = f"{bg['name']} {bg['unlock_score']}"
                color = (110, 110, 130)
            else:
                label = bg["name"]
                color = constants.COLOR_SHIP if selected else constants.COLOR_HUD
            self._choice(screen, rect, label, selected, color)

    def _choice(self, screen, rect, label, selected, color=None):
        if color is None:
            color = constants.COLOR_SHIP if selected else constants.COLOR_TEXT_DIM
        pygame.draw.rect(screen, color, rect, 0 if selected else 2, border_radius=8)
        text_color = (8, 12, 24) if selected else color
        text = self.font_small.render(label, True, text_color)
        screen.blit(text, text.get_rect(center=rect.center))

    def _title_surface(self):
        try:
            return create_rainbow_title("ASTRO-BALLS", self.font_title, pygame.time.get_ticks() / 1000.0, alpha=255)
        except pygame.error:
            return self.font_title.render("ASTRO-BALLS", True, "white")

    def _button(self, screen, center, label, color):
        pygame.draw.circle(screen, color, center, self.radius, 3)
        text = self.font_options.render(label, True, color)
        screen.blit(text, text.get_rect(center=center))

    def _hit(self, pos, center) -> bool:
        return (pos[0] - center[0]) ** 2 + (pos[1] - center[1]) ** 2 <= self.radius ** 2
