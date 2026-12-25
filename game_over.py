import pygame
from constants import COLOR_HUD, COLOR_TEXT_DIM, SCREEN_HEIGHT, SCREEN_WIDTH
from viewport import event_logical_pos
from widgets import draw_glow_button

_LETTERS = "ABCDEFGHIJKLMNOPQRSTUVWXYZ"


class GameOverScreen:
    """The phone has no keyboard, so this screen must finish with a tap.

    The old screen waited for letter keys and Enter. A finger could not
    send those, so the game looked frozen after the last life.
    """

    def __init__(self, font, big_font, button_font):
        self.font = font
        self.big_font = big_font
        self.button_font = button_font
        self.score = 0
        self.qualifies = False
        self.letters = ["P", "L", "Y"]
        self.saved = False
        self.again_rect = pygame.Rect(0, 0, 0, 0)
        self.menu_rect = pygame.Rect(0, 0, 0, 0)
        self.arrows = []
        self._layout()

    def begin(self, score, qualifies):
        self.score = score
        self.qualifies = qualifies
        # A name is already filled in, so Main Menu never waits on typing.
        self.letters = ["P", "L", "Y"]
        self.saved = False
        self._layout()

    def name_to_save(self):
        name = "".join(self.letters).strip()
        return (name or "PLY")[:3]

    def _layout(self):
        width = 520
        height = 74
        x = (SCREEN_WIDTH - width) // 2
        # Play Again sits above Main Menu. Main Menu is always the last button.
        self.again_rect = pygame.Rect(x, 470, width, height)
        self.menu_rect = pygame.Rect(x, 560, width, height)
        self.arrows = []
        if not self.qualifies:
            return
        for slot in range(3):
            cx = SCREEN_WIDTH // 2 + (slot - 1) * 110
            self.arrows.append((slot, 1, pygame.Rect(cx - 32, 210, 64, 52)))
            self.arrows.append((slot, -1, pygame.Rect(cx - 32, 360, 64, 52)))

    def handle(self, events, window_size, dest, escaped=False):
        """Return 'menu', 'again', or None. Escape, Enter, and Android back go home."""
        if escaped:
            return "menu"
        for event in events:
            if event.type == pygame.KEYDOWN:
                if event.key in (pygame.K_RETURN, pygame.K_ESCAPE):
                    return "menu"
                if event.key == pygame.K_SPACE:
                    return "again"
                self._keyboard_letter(event)
                continue
            if event.type == pygame.MOUSEBUTTONDOWN and getattr(event, "button", 1) != 1:
                continue
            if event.type not in (pygame.MOUSEBUTTONDOWN, pygame.FINGERDOWN):
                continue
            pos = event_logical_pos(event, window_size, dest)
            if pos is None:
                continue
            point = (int(pos[0]), int(pos[1]))
            # Check Main Menu last in the list of actions, but a tap on it always wins.
            if self.menu_rect.collidepoint(point):
                return "menu"
            if self.again_rect.collidepoint(point):
                return "again"
            for slot, delta, rect in self.arrows:
                if rect.collidepoint(point):
                    self._bump(slot, delta)
        return None

    def _keyboard_letter(self, event):
        if not self.qualifies:
            return
        if event.key == pygame.K_BACKSPACE:
            return
        if event.unicode and event.unicode.isalpha():
            self.letters[0] = event.unicode.upper()

    def _bump(self, slot, delta):
        current = self.letters[slot]
        index = _LETTERS.index(current) if current in _LETTERS else 0
        self.letters[slot] = _LETTERS[(index + delta) % len(_LETTERS)]

    def draw(self, screen):
        title = self.big_font.render("GAME OVER", True, COLOR_HUD)
        screen.blit(title, title.get_rect(center=(SCREEN_WIDTH // 2, 78)))
        from holiday_event import decorate_heading

        decorate_heading(screen, (SCREEN_WIDTH // 2, 108), width=240)
        points = self.font.render(f"Score  {self.score}", True, COLOR_HUD)
        screen.blit(points, points.get_rect(center=(SCREEN_WIDTH // 2, 140)))
        if self.qualifies:
            hint = self.font.render("Name (optional)", True, COLOR_TEXT_DIM)
            screen.blit(hint, hint.get_rect(center=(SCREEN_WIDTH // 2, 176)))
            for slot in range(3):
                cx = SCREEN_WIDTH // 2 + (slot - 1) * 110
                letter = self.big_font.render(self.letters[slot], True, COLOR_HUD)
                screen.blit(letter, letter.get_rect(center=(cx, 316)))
            for _slot, delta, rect in self.arrows:
                # Plus moves toward Z, minus toward A. Short labels fit the small targets.
                label = "+" if delta > 0 else "-"
                draw_glow_button(screen, rect, label, self.font, selected=False)
        else:
            hint = self.font.render("Tap a button to continue", True, COLOR_TEXT_DIM)
            screen.blit(hint, hint.get_rect(center=(SCREEN_WIDTH // 2, 240)))
        draw_glow_button(screen, self.again_rect, "PLAY AGAIN", self.button_font, selected=False)
        # Last button on the screen. Always available, even during name entry.
        draw_glow_button(screen, self.menu_rect, "MAIN MENU", self.button_font, selected=True)
