import pygame

# White button, dark letters, blue edge with a soft glow behind it.
INK = (16, 18, 28)
WHITE = (255, 255, 255)
BLUE = (45, 125, 255)
# Options only. Dark fill so the white letters stay readable.
NIGHT = (7, 10, 22, 220)
NIGHT_ON = (18, 34, 68, 235)
HALO = (120, 180, 255)
_LABEL_CACHE = {}
_FILL_CACHE = {}


def draw_glow_button(screen, rect, label, font, selected=False, subtitle=None, subfont=None):
    """White rectangle with a blue edge. The glow is a faint halo, not stacked slabs."""
    pad = 6 if selected else 4
    glow = pygame.Surface((rect.w + pad * 2, rect.h + pad * 2), pygame.SRCALPHA)
    # Alpha is strongest against the button and fades out. Thin rings, not filled blocks.
    for i in range(pad, 0, -1):
        fade = 1.0 - (i / pad)
        alpha = int((110 if selected else 70) * fade * fade)
        if alpha < 3:
            continue
        box = pygame.Rect(pad - i, pad - i, rect.w + i * 2, rect.h + i * 2)
        pygame.draw.rect(glow, (50, 130, 255, alpha), box, width=2, border_radius=12 + i // 3)
    screen.blit(glow, (rect.x - pad, rect.y - pad))
    pygame.draw.rect(screen, WHITE, rect, border_radius=10)
    pygame.draw.rect(screen, BLUE, rect, 4 if selected else 3, border_radius=10)
    draw_font = font
    if font.size(label)[0] > rect.w - 20 and subfont is not None:
        draw_font = subfont
    text = draw_font.render(label, True, INK)
    if subtitle and subfont is not None:
        sub = subfont.render(subtitle, True, INK)
        block_h = text.get_height() + sub.get_height() - 2
        top = rect.centery - block_h // 2
        screen.blit(text, text.get_rect(midtop=(rect.centerx, top)))
        screen.blit(sub, sub.get_rect(midtop=(rect.centerx, top + text.get_height() - 2)))
    else:
        screen.blit(text, text.get_rect(center=rect.center))
    from holiday_event import decorate_button

    decorate_button(screen, rect, selected=selected, night=False)


def draw_options_button(screen, rect, label, font, selected=False, subtitle=None, subfont=None):
    """Dark Options button. White letters with a cached blue halo, blue edge unchanged."""
    # Glow, rim, and corner radius use the same scale as the button rects.
    from options_menu import ui_px

    pad = ui_px(7 if selected else 4)
    radius = ui_px(10)
    border = ui_px(4 if selected else 2)
    glow = pygame.Surface((rect.w + pad * 2, rect.h + pad * 2), pygame.SRCALPHA)
    # Selected gets a brighter rim so the active choice reads at a glance.
    peak = 160 if selected else 70
    edge = (150, 200, 255) if selected else BLUE
    ring = max(1, ui_px(2))
    for i in range(pad, 0, -1):
        fade = 1.0 - (i / pad)
        alpha = int(peak * fade * fade)
        if alpha < 3:
            continue
        box = pygame.Rect(pad - i, pad - i, rect.w + i * 2, rect.h + i * 2)
        pygame.draw.rect(glow, (80, 150, 255, alpha), box, width=ring, border_radius=radius + i // 3)
    screen.blit(glow, (rect.x - pad, rect.y - pad))
    screen.blit(_night_fill(rect.w, rect.h, selected, radius), rect.topleft)
    pygame.draw.rect(screen, edge, rect, border, border_radius=radius)
    draw_font = font
    if font.size(label)[0] > rect.w - ui_px(20) and subfont is not None:
        draw_font = subfont
    text = _glow_label(draw_font, label, selected)
    if subtitle and subfont is not None:
        sub = _plain_label(subfont, subtitle, (186, 206, 235))
        block_h = text.get_height() + sub.get_height() - 4
        top = rect.centery - block_h // 2
        screen.blit(text, text.get_rect(midtop=(rect.centerx, top)))
        screen.blit(sub, sub.get_rect(midtop=(rect.centerx, top + text.get_height() - 6)))
    else:
        screen.blit(text, text.get_rect(center=rect.center))
    from holiday_event import decorate_button

    decorate_button(screen, rect, selected=selected, night=True)


def _night_fill(width, height, selected, radius):
    key = (width, height, bool(selected), radius)
    cached = _FILL_CACHE.get(key)
    if cached is not None:
        return cached
    fill = pygame.Surface((width, height), pygame.SRCALPHA)
    pygame.draw.rect(fill, NIGHT_ON if selected else NIGHT, fill.get_rect(), border_radius=radius)
    _FILL_CACHE[key] = fill
    return fill


def _glow_label(font, label, selected):
    """White glyphs with a soft blue halo. Built once per label, then reused.

    The halo is drawn from the font at this size. It is not a shrunk copy of a larger word.
    """
    from options_menu import ui_px

    pad = ui_px(4 if selected else 3)
    key = (id(font), label, bool(selected), pad)
    cached = _LABEL_CACHE.get(key)
    if cached is not None:
        return cached
    white = font.render(label, True, WHITE)
    blue = font.render(label, True, HALO)
    spread = ui_px(2)
    image = pygame.Surface((white.get_width() + pad * 2, white.get_height() + pad * 2), pygame.SRCALPHA)
    # A few offset copies stand in for a blur. Cheap, and it stays off the per-frame path.
    strength = 78 if selected else 42
    for dx, dy, alpha in (
        (spread, 0, strength),
        (-spread, 0, strength),
        (0, spread, strength),
        (0, -spread, strength),
        (max(1, spread // 2), max(1, spread // 2), strength // 2),
        (-max(1, spread // 2), -max(1, spread // 2), strength // 2),
        (0, 0, strength),
    ):
        ghost = blue.copy()
        ghost.set_alpha(alpha)
        image.blit(ghost, (pad + dx, pad + dy))
    image.blit(white, (pad, pad))
    _LABEL_CACHE[key] = image
    return image


def _plain_label(font, label, color):
    key = (id(font), label, color)
    cached = _LABEL_CACHE.get(key)
    if cached is not None:
        return cached
    image = font.render(label, True, color)
    _LABEL_CACHE[key] = image
    return image
