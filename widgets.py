import pygame

# White button, dark letters, blue edge with a soft glow behind it.
INK = (16, 18, 28)
WHITE = (255, 255, 255)
BLUE = (45, 125, 255)


def draw_glow_button(screen, rect, label, font, selected=False, subtitle=None, subfont=None):
    """Rectangle button. Selected/pressed gets a stronger glow so the finger target is obvious."""
    layers = 5 if selected else 3
    pad = 8 + layers * 3
    glow = pygame.Surface((rect.w + pad * 2, rect.h + pad * 2), pygame.SRCALPHA)
    for step in range(layers, 0, -1):
        alpha = 36 + step * 18
        if selected:
            alpha += 40
        inset = (layers - step) * 3
        box = pygame.Rect(inset, inset, glow.get_width() - inset * 2, glow.get_height() - inset * 2)
        pygame.draw.rect(glow, (40, 120, 255, min(alpha, 200)), box, border_radius=18)
    screen.blit(glow, (rect.x - pad, rect.y - pad))
    pygame.draw.rect(screen, WHITE, rect, border_radius=12)
    pygame.draw.rect(screen, BLUE, rect, 5 if selected else 3, border_radius=12)
    text = font.render(label, True, INK)
    if subtitle and subfont is not None:
        sub = subfont.render(subtitle, True, INK)
        block_h = text.get_height() + sub.get_height() - 2
        top = rect.centery - block_h // 2
        screen.blit(text, text.get_rect(midtop=(rect.centerx, top)))
        screen.blit(sub, sub.get_rect(midtop=(rect.centerx, top + text.get_height() - 2)))
    else:
        screen.blit(text, text.get_rect(center=rect.center))
