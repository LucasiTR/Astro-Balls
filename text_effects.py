import pygame
import colorsys


def create_fading_text(text, font, top_color, bottom_color, overall_alpha=180):
    """
    Renders text with a top-to-bottom color gradient and custom opacity.
    Returns a static pygame.Surface optimized for blitting.
    """
    text_mask = font.render(text, True, (255, 255, 255))
    width, height = text_mask.get_size()

    text_surface = pygame.Surface((width, height), pygame.SRCALPHA)
    gradient_surf = pygame.Surface((width, height), pygame.SRCALPHA)

    for y in range(height):
        ratio = y / float(height) if height > 1 else 0.0
        r = int(top_color[0] + (bottom_color[0] - top_color[0]) * ratio)
        g = int(top_color[1] + (bottom_color[1] - top_color[1]) * ratio)
        b = int(top_color[2] + (bottom_color[2] - top_color[2]) * ratio)
        pygame.draw.line(gradient_surf, (r, g, b, 255), (0, y), (width, y))

    text_surface.blit(text_mask, (0, 0))
    text_surface.blit(gradient_surf, (0, 0), special_flags=pygame.BLEND_RGBA_MULT)
    text_surface.set_alpha(overall_alpha)
    return text_surface


def rainbow_rgb(hue):
    """One rainbow color. hue is 0..1 and wraps. Same shine as the title."""
    red, green, blue = colorsys.hsv_to_rgb(hue % 1.0, 0.9, 1.0)
    return (int(red * 255), int(green * 255), int(blue * 255))


def create_rainbow_title(text, font, time, alpha=180):
    """
    Renders text with a moving rainbow shine.
    time = pygame.time.get_ticks() / 1000.0
    """
    base = font.render(text, True, (255, 255, 255))
    width, height = base.get_size()
    surf = pygame.Surface((width, height), pygame.SRCALPHA)

    offset = (time * 0.4) % 1.0

    for x in range(width):
        hue = (x / width + offset) % 1.0
        red, green, blue = rainbow_rgb(hue)
        pygame.draw.line(surf, (red, green, blue, 255), (x, 0), (x, height))

    surf.blit(base, (0, 0), special_flags=pygame.BLEND_RGBA_MULT)
    surf.set_alpha(alpha)
    return surf
