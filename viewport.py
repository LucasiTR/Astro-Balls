import pygame
from constants import SCREEN_HEIGHT, SCREEN_WIDTH

_MOUSE = (pygame.MOUSEBUTTONDOWN, pygame.MOUSEBUTTONUP, pygame.MOUSEMOTION)
_FINGER = (pygame.FINGERDOWN, pygame.FINGERUP, pygame.FINGERMOTION)


def fit_rect(window_size: tuple[int, int]) -> pygame.Rect:
    """Letterbox the 1280x720 playfield inside the real window."""
    window_w, window_h = window_size
    if window_w <= 0 or window_h <= 0:
        return pygame.Rect(0, 0, SCREEN_WIDTH, SCREEN_HEIGHT)
    scale = min(window_w / SCREEN_WIDTH, window_h / SCREEN_HEIGHT)
    dest_w = max(1, int(SCREEN_WIDTH * scale))
    dest_h = max(1, int(SCREEN_HEIGHT * scale))
    return pygame.Rect((window_w - dest_w) // 2, (window_h - dest_h) // 2, dest_w, dest_h)


def event_logical_pos(event, window_size: tuple[int, int], dest: pygame.Rect):
    """Map a mouse or finger event from window pixels into playfield coordinates.

    Returns None for events that are not pointers, and for taps in the black
    bars around a letterboxed game.
    """
    if event.type in _MOUSE:
        raw = event.pos
    elif event.type in _FINGER:
        raw = (event.x * window_size[0], event.y * window_size[1])
    else:
        return None
    if dest.w <= 0 or dest.h <= 0:
        return None
    if raw[0] < dest.left or raw[1] < dest.top or raw[0] >= dest.right or raw[1] >= dest.bottom:
        return None
    x = (raw[0] - dest.x) / dest.w * SCREEN_WIDTH
    y = (raw[1] - dest.y) / dest.h * SCREEN_HEIGHT
    return (x, y)


def present(window: pygame.Surface, game_surface: pygame.Surface, dest: pygame.Rect) -> None:
    """Copy the playfield onto the window. Skip the scale when the sizes already match."""
    if dest.size == game_surface.get_size() and dest.topleft == (0, 0):
        window.blit(game_surface, (0, 0))
        return
    scaled = pygame.transform.scale(game_surface, dest.size)
    window.fill("black")
    window.blit(scaled, dest.topleft)
