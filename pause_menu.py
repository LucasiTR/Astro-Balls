"""Pause overlay for an active round.

Esc or P opens it on a keyboard. The HUD Pause button does the same
for a mouse, a finger, or a phone. The round stays frozen underneath
until Resume, Restart, Options, or Main Menu.
"""

import pygame
from audio import play
from constants import COLOR_BG, COLOR_HUD, COLOR_SHIP, COLOR_TEXT_DIM, SCREEN_HEIGHT, SCREEN_WIDTH
from main_menu import load_font
from viewport import event_logical_pos
from widgets import draw_glow_button

# Actions the game loop understands. None means "stay on this menu".
RESUME = "resume"
RESTART = "restart"
OPTIONS = "options"
MAIN_MENU = "menu"

# Top-right, under the beam meter. The stick, GO, and FIRE live at the bottom.
PAUSE_BUTTON_WIDTH = 128
PAUSE_BUTTON_HEIGHT = 52
PAUSE_BUTTON_MARGIN = 16
PAUSE_BUTTON_TOP = 64


def pause_button_rect():
    """HUD Pause target. Big enough for a thumb, clear of the flight controls."""
    x = SCREEN_WIDTH - PAUSE_BUTTON_MARGIN - PAUSE_BUTTON_WIDTH
    return pygame.Rect(x, PAUSE_BUTTON_TOP, PAUSE_BUTTON_WIDTH, PAUSE_BUTTON_HEIGHT)


def pause_menu_rects():
    """Four stacked buttons. Same width as the main menu so the thumbs already know it."""
    width, height, gap = 520, 70, 16
    x = (SCREEN_WIDTH - width) // 2
    top = 208
    return {
        RESUME: pygame.Rect(x, top, width, height),
        RESTART: pygame.Rect(x, top + (height + gap), width, height),
        OPTIONS: pygame.Rect(x, top + 2 * (height + gap), width, height),
        MAIN_MENU: pygame.Rect(x, top + 3 * (height + gap), width, height),
    }


def is_pause_key(event) -> bool:
    """Esc, P, or the Android back key. Repeats are ignored so a held key does not flicker."""
    if event.type != pygame.KEYDOWN:
        return False
    if getattr(event, "repeat", False):
        return False
    keys = [pygame.K_ESCAPE, pygame.K_p]
    back = getattr(pygame, "K_AC_BACK", None)
    if back is not None:
        keys.append(back)
    return event.key in keys


def pause_button_pressed(events, window_size, dest) -> bool:
    """True when a mouse click or finger tap lands on the HUD Pause button."""
    button = pause_button_rect()
    for event in events:
        if event.type == pygame.MOUSEBUTTONDOWN and getattr(event, "button", 1) != 1:
            continue
        if event.type not in (pygame.MOUSEBUTTONDOWN, pygame.FINGERDOWN):
            continue
        pos = event_logical_pos(event, window_size, dest)
        if pos is None:
            continue
        if button.collidepoint(int(pos[0]), int(pos[1])):
            return True
    return False


def draw_pause_button(surface, font) -> None:
    """Small HUD chip. Two bars read as pause even when the word is hard to see."""
    rect = pause_button_rect()
    pygame.draw.rect(surface, (10, 16, 32), rect, border_radius=10)
    pygame.draw.rect(surface, COLOR_SHIP, rect, 2, border_radius=10)
    from holiday_event import decorate_pause_chip

    decorate_pause_chip(surface, rect)
    # Classic pause glyph, sitting left of the word.
    bar_h = 18
    bar_w = 5
    mid_y = rect.centery
    left = rect.x + 14
    pygame.draw.rect(surface, COLOR_HUD, (left, mid_y - bar_h // 2, bar_w, bar_h), border_radius=1)
    pygame.draw.rect(surface, COLOR_HUD, (left + 10, mid_y - bar_h // 2, bar_w, bar_h), border_radius=1)
    if font is not None:
        label = font.render("PAUSE", True, COLOR_HUD)
        # Orbitron is wide. Keep the word inside the chip, to the right of the bars.
        surface.blit(label, label.get_rect(midleft=(left + 24, mid_y)))


class PauseMenu:
    """Dimmed overlay with Resume, Restart, Options, and Main Menu.

    Mouse, touch, and the keyboard all work. Up and Down move the highlight.
    Enter or Space activates it. Esc or P resumes, same as the Resume button.
    """

    ACTIONS = (RESUME, RESTART, OPTIONS, MAIN_MENU)
    LABELS = {
        RESUME: "RESUME",
        RESTART: "RESTART",
        OPTIONS: "OPTIONS",
        MAIN_MENU: "MAIN MENU",
    }

    def __init__(self):
        self.font_title = load_font(56, bold=True)
        self.font_button = load_font(36, bold=True)
        self.font_small = load_font(22, bold=True)
        self.font_hud = load_font(18, bold=True)
        self.rects = pause_menu_rects()
        self.selected = 0
        # Last button the pointer sat on. Used so hover ticks once per change.
        self._hover = None

    def reset(self):
        """Open with Resume highlighted, so Enter continues the round."""
        self.selected = 0
        self.rects = pause_menu_rects()
        self._hover = None

    def _select(self, index):
        """Move the highlight. Play the tick only when the choice actually changes."""
        if index == self.selected:
            return
        self.selected = index
        play("pause_move")

    def _hover_at(self, pos):
        """Highlight the button under the pointer. Same button twice stays silent."""
        if pos is None:
            self._hover = None
            return
        point = (int(pos[0]), int(pos[1]))
        for index, action in enumerate(self.ACTIONS):
            if self.rects[action].collidepoint(point):
                if self._hover != index:
                    self._hover = index
                    self._select(index)
                return
        self._hover = None

    def _confirm(self, action):
        play("pause_select")
        return action

    def handle(self, events, window_size, dest):
        """Return resume, restart, options, menu, or None."""
        for event in events:
            if is_pause_key(event):
                # Esc / P is a state switch back to play, not a button click.
                return RESUME
            if event.type == pygame.KEYDOWN and not getattr(event, "repeat", False):
                if event.key in (pygame.K_UP, pygame.K_w):
                    self._select((self.selected - 1) % len(self.ACTIONS))
                elif event.key in (pygame.K_DOWN, pygame.K_s):
                    self._select((self.selected + 1) % len(self.ACTIONS))
                elif event.key in (pygame.K_RETURN, pygame.K_SPACE):
                    return self._confirm(self.ACTIONS[self.selected])
            if event.type in (pygame.MOUSEMOTION, pygame.FINGERMOTION):
                self._hover_at(event_logical_pos(event, window_size, dest))
                continue
            if event.type == pygame.MOUSEBUTTONDOWN and getattr(event, "button", 1) != 1:
                continue
            if event.type not in (pygame.MOUSEBUTTONDOWN, pygame.FINGERDOWN):
                continue
            pos = event_logical_pos(event, window_size, dest)
            if pos is None:
                continue
            point = (int(pos[0]), int(pos[1]))
            for index, action in enumerate(self.ACTIONS):
                if self.rects[action].collidepoint(point):
                    self.selected = index
                    self._hover = index
                    return self._confirm(action)
        return None

    def draw(self, surface):
        """Keep the frozen round visible, then dim it and draw the menu on top."""
        veil = pygame.Surface((SCREEN_WIDTH, SCREEN_HEIGHT), pygame.SRCALPHA)
        # Dark space color, not pure black, so the 0.3.0 palette still reads through.
        veil.fill((*COLOR_BG, 175))
        surface.blit(veil, (0, 0))

        from holiday_event import decorate_pause_panel

        decorate_pause_panel(surface, self.rects)

        title = self.font_title.render("PAUSED", True, COLOR_HUD)
        surface.blit(title, title.get_rect(center=(SCREEN_WIDTH // 2, 140)))

        for index, action in enumerate(self.ACTIONS):
            draw_glow_button(
                surface,
                self.rects[action],
                self.LABELS[action],
                self.font_button,
                selected=(index == self.selected),
            )

        hint = self.font_small.render(
            "Esc or P resumes     arrows move     Enter selects",
            True,
            COLOR_TEXT_DIM,
        )
        surface.blit(hint, hint.get_rect(center=(SCREEN_WIDTH // 2, SCREEN_HEIGHT - 36)))
