import os

import pygame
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
            if self._hit(pos, self.play_center):
                return "PLAYING"
            if self._hit(pos, self.leader_center):
                return "SCORES"
        return None

    def draw(self, screen):
        title = self._title_surface()
        title_rect = title.get_rect(center=(constants.SCREEN_WIDTH // 2, constants.SCREEN_HEIGHT // 3))
        screen.blit(title, title_rect)

        self._button(screen, self.play_center, "PLAY", (80, 220, 120))
        self._button(screen, self.leader_center, "SCORES", (80, 220, 220))

        hint = self.font_small.render(
            "Enter or PLAY starts    L or SCORES opens the board    Esc goes back",
            True,
            (180, 180, 180),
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
