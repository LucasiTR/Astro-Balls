import pygame

# White button, dark letters, blue edge with a soft glow behind it.
INK = (16, 18, 28)
WHITE = (255, 255, 255)
BLUE = (45, 125, 255)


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
