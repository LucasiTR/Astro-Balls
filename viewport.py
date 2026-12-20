"""Fit the 1280x720 playfield to whatever window or phone screen is available.

Gameplay, wrap-around, ship size, and difficulty all stay in logical pixels.
This module only measures the real window, letterboxes the playfield without
stretching it, converts mouse and finger positions, and copies the finished
frame onto the window.

Luke: tweak MIN_WINDOW_SIZE or LETTERBOX_COLOR here. The rest of the game
keeps talking in 1280x720 coordinates.
"""

import pygame
from constants import COLOR_BG, SCREEN_HEIGHT, SCREEN_WIDTH

LOGICAL_SIZE = (SCREEN_WIDTH, SCREEN_HEIGHT)
MIN_WINDOW_SIZE = (320, 240)
LETTERBOX_COLOR = COLOR_BG

_MOUSE = (pygame.MOUSEBUTTONDOWN, pygame.MOUSEBUTTONUP, pygame.MOUSEMOTION)
_FINGER = (pygame.FINGERDOWN, pygame.FINGERUP, pygame.FINGERMOTION)
_RESIZE_TYPES = tuple(
    event_type
    for event_type in (
        getattr(pygame, "VIDEORESIZE", None),
        getattr(pygame, "WINDOWRESIZED", None),
        getattr(pygame, "WINDOWSIZECHANGED", None),
    )
    if event_type is not None
)


def _positive_size(size):
    """Return a usable (width, height), or None when the display is not ready."""
    if size is None:
        return None
    try:
        width, height = int(size[0]), int(size[1])
    except (TypeError, ValueError, IndexError):
        return None
    if width <= 1 or height <= 1:
        return None
    return (width, height)


def detect_display_size(fallback=LOGICAL_SIZE):
    """Best available desktop or phone size before a window exists.

    pygame.display.Info() can report 0 on Android until the surface is created,
    so callers should read the window again after set_mode.
    """
    try:
        info = pygame.display.Info()
        size = _positive_size((info.current_w, info.current_h))
        if size is not None:
            return size
    except pygame.error:
        pass
    return fallback


def open_window(android=False, fullscreen=False, windowed_size=LOGICAL_SIZE):
    """Create the real window. Android is always fullscreen at the device size."""
    pygame.display.set_caption("Astro-Balls")
    if android or fullscreen:
        # (0, 0) asks SDL for the current display size, which is more reliable
        # on a phone than a size read before the surface exists.
        return pygame.display.set_mode((0, 0), pygame.FULLSCREEN)
    width, height = windowed_size
    width = max(MIN_WINDOW_SIZE[0], int(width))
    height = max(MIN_WINDOW_SIZE[1], int(height))
    return pygame.display.set_mode((width, height), pygame.RESIZABLE)


def fit_playfield(window_size, logical_size=LOGICAL_SIZE):
    """Largest axis-aligned rectangle of the playfield that fits in the window.

    One axis fills the window. The other is centered, with bars on the leftover
    sides. The playfield is never stretched, so a 16:9 field stays 16:9 on an
    ultrawide monitor or a 20:9 phone.
    """
    logical_w, logical_h = logical_size
    size = _positive_size(window_size)
    if size is None:
        return pygame.Rect(0, 0, logical_w, logical_h), 1.0
    window_w, window_h = size
    scale = min(window_w / logical_w, window_h / logical_h)
    dest_w = max(1, min(window_w, int(round(logical_w * scale))))
    dest_h = max(1, min(window_h, int(round(logical_h * scale))))
    dest = pygame.Rect((window_w - dest_w) // 2, (window_h - dest_h) // 2, dest_w, dest_h)
    return dest, scale


def fit_rect(window_size: tuple[int, int]) -> pygame.Rect:
    """Letterbox the 1280x720 playfield inside the real window."""
    dest, _scale = fit_playfield(window_size)
    return dest


def pointer_window_pos(event, window_size):
    """Window-pixel position of a mouse or finger event, or None."""
    size = _positive_size(window_size) or LOGICAL_SIZE
    if event.type in _MOUSE:
        pos = getattr(event, "pos", None)
        if pos is None:
            return None
        return (float(pos[0]), float(pos[1]))
    if event.type in _FINGER:
        x = float(getattr(event, "x", 0.0))
        y = float(getattr(event, "y", 0.0))
        # pygame finger events are 0..1. A driver that already reports pixels
        # is left alone so a tap is not multiplied by the window size twice.
        if 0.0 <= x <= 1.0 and 0.0 <= y <= 1.0:
            return (x * size[0], y * size[1])
        return (x, y)
    return None


def screen_to_logical(pos, dest, logical_size=LOGICAL_SIZE, reject_outside=True):
    """Map a window pixel into playfield coordinates.

    Returns None when the point sits in a letterbox bar and reject_outside is
    true. Menus and the stick ignore those taps.
    """
    if dest.w <= 0 or dest.h <= 0:
        return None
    x, y = float(pos[0]), float(pos[1])
    if reject_outside and (x < dest.left or y < dest.top or x >= dest.right or y >= dest.bottom):
        return None
    logical_w, logical_h = logical_size
    logical_x = (x - dest.x) / dest.w * logical_w
    logical_y = (y - dest.y) / dest.h * logical_h
    return (logical_x, logical_y)


def logical_to_screen(pos, dest, logical_size=LOGICAL_SIZE):
    """Map a playfield point onto the window. Inverse of screen_to_logical."""
    logical_w, logical_h = logical_size
    if logical_w <= 0 or logical_h <= 0:
        return (float(dest.x), float(dest.y))
    x = dest.x + float(pos[0]) / logical_w * dest.w
    y = dest.y + float(pos[1]) / logical_h * dest.h
    return (x, y)


def event_logical_pos(event, window_size: tuple[int, int], dest: pygame.Rect):
    """Map a mouse or finger event from window pixels into playfield coordinates.

    Returns None for events that are not pointers, and for taps in the black
    bars around a letterboxed game.
    """
    raw = pointer_window_pos(event, window_size)
    if raw is None:
        return None
    return screen_to_logical(raw, dest)


def present(window: pygame.Surface, game_surface: pygame.Surface, dest: pygame.Rect) -> None:
    """Copy the playfield onto the window. Skip the scale when the sizes already match."""
    if dest.size == game_surface.get_size() and dest.topleft == (0, 0) and window.get_size() == dest.size:
        window.blit(game_surface, (0, 0))
        return
    window.fill(LETTERBOX_COLOR)
    if dest.w <= 0 or dest.h <= 0:
        return
    if dest.size == game_surface.get_size():
        window.blit(game_surface, dest.topleft)
        return
    # smoothscale keeps lines and the starfield from turning into chunky pixels
    # when a 720p field is shown on a 1080p or 1440p screen.
    scaled = pygame.transform.smoothscale(game_surface, dest.size)
    window.blit(scaled, dest.topleft)


def resize_event_size(event):
    """New window size from a pygame resize event, or None."""
    if event.type not in _RESIZE_TYPES:
        return None
    if hasattr(event, "w") and hasattr(event, "h"):
        return _positive_size((event.w, event.h))
    # WINDOWRESIZED and WINDOWSIZECHANGED store the new size in x and y.
    if hasattr(event, "x") and hasattr(event, "y"):
        return _positive_size((event.x, event.y))
    size = getattr(event, "size", None)
    return _positive_size(size)


class ScreenScaler:
    """One object for the current window, the fitted playfield, and conversions.

    Call update() once per frame with the live window size. Desktop resizes,
    F11 fullscreen, and an Android surface that appears a moment late all go
    through the same path.
    """

    def __init__(self, window_size=LOGICAL_SIZE):
        self.window_size = LOGICAL_SIZE
        self.dest = pygame.Rect(0, 0, SCREEN_WIDTH, SCREEN_HEIGHT)
        self.scale = 1.0
        self.update(window_size)

    def update(self, window_size):
        size = _positive_size(window_size) or LOGICAL_SIZE
        self.window_size = size
        self.dest, self.scale = fit_playfield(size)
        return self.dest

    def note_resize(self, event):
        """Apply a resize event when it carries a size. Returns True if handled."""
        size = resize_event_size(event)
        if size is None:
            return False
        self.update(size)
        return True

    def sync_from_window(self, window):
        """Trust the live surface. This is what actually got created."""
        if window is None:
            return self.dest
        return self.update(window.get_size())

    def screen_to_logical(self, pos, reject_outside=True):
        return screen_to_logical(pos, self.dest, reject_outside=reject_outside)

    def logical_to_screen(self, pos):
        return logical_to_screen(pos, self.dest)

    def event_pos(self, event):
        return event_logical_pos(event, self.window_size, self.dest)

    def present(self, window, game_surface):
        present(window, game_surface, self.dest)
