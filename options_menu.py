import pygame
from backgrounds import BACKGROUNDS, is_unlocked
from constants import COLOR_HUD, COLOR_TEXT_DIM, SCREEN_WIDTH
from viewport import event_logical_pos
from widgets import draw_glow_button

# One row of big targets. Nothing here sells power.
_DIFFICULTIES = ("easy", "medium", "hard")


class OptionsMenu:
    def __init__(self, menu):
        self.menu = menu
        self.font = menu.font_options
        self.small = menu.font_small
        self.button_font = menu.font_button
        self.confirm_reset = False
        self.hits = []
        self.back_rect = pygame.Rect(0, 0, 0, 0)
        self._layout()

    def _layout(self):
        self.hits = []
        self.captions = []
        self.back_rect = pygame.Rect((SCREEN_WIDTH - 420) // 2, 648, 420, 60)
        self._section(78, "GAME", "difficulty", [("easy", "EASY"), ("medium", "MEDIUM"), ("hard", "HARD")])
        self._section(168, "CONTROLS", "control", [("joystick", "JOYSTICK"), ("dpad", "D-PAD")])
        self.captions.append((258, "GRAPHICS"))
        self._background_row(278)
        self._section(360, "GRAPHICS OPTIONS", "toggle", [("shake", "SHAKE"), ("fps", "FPS"), ("haptics", "VIBRATE")])
        self._section(450, "AUDIO", "audio", [("vol_down", "-"), ("vol_up", "+"), ("mute", "MUTE")])
        if self.confirm_reset:
            self._section(540, "ERASE HIGH SCORES?", "confirm", [("reset_no", "NO"), ("reset_yes", "YES, ERASE")])
        else:
            self._section(540, "OTHER", "reset", [("reset", "RESET SCORES")])

    def _section(self, y, caption, group, items):
        self.captions.append((y, caption))
        self._row(y + 18, group, items)

    def _row(self, y, group, items):
        gap = 14
        width = min(280, (SCREEN_WIDTH - 80 - gap * (len(items) - 1)) // len(items))
        total = len(items) * width + (len(items) - 1) * gap
        x = (SCREEN_WIDTH - total) // 2
        for key, _label in items:
            rect = pygame.Rect(x, y, width, 62)
            self.hits.append((group, key, rect))
            x += width + gap

    def _background_row(self, y):
        gap = 10
        width = 150
        total = len(BACKGROUNDS) * width + (len(BACKGROUNDS) - 1) * gap
        x = (SCREEN_WIDTH - total) // 2
        for bg in BACKGROUNDS:
            rect = pygame.Rect(x, y, width, 70)
            self.hits.append(("background", bg["id"], rect))
            x += width + gap

    def handle(self, events, window_size, dest, escaped=False):
        if escaped:
            self.confirm_reset = False
            return "MENU"
        for event in events:
            if event.type == pygame.KEYDOWN and event.key in (pygame.K_ESCAPE, pygame.K_RETURN):
                self.confirm_reset = False
                return "MENU"
            if event.type == pygame.MOUSEBUTTONDOWN and getattr(event, "button", 1) != 1:
                continue
            if event.type not in (pygame.MOUSEBUTTONDOWN, pygame.FINGERDOWN):
                continue
            pos = event_logical_pos(event, window_size, dest)
            if pos is None:
                continue
            point = (int(pos[0]), int(pos[1]))
            if self.back_rect.collidepoint(point):
                self.confirm_reset = False
                return "MENU"
            for group, key, rect in self.hits:
                if rect.collidepoint(point):
                    self._activate(group, key)
                    return None
        return None

    def _activate(self, group, key):
        board = self.menu.leaderboard
        if group == "difficulty":
            self.menu.difficulty = key
            board.set_setting("difficulty", key)
        elif group == "control":
            self.menu.control_style = key
            board.set_setting("control", key)
        elif group == "background":
            bg = next(item for item in BACKGROUNDS if item["id"] == key)
            if is_unlocked(bg, self.menu.best_score()):
                self.menu.background_id = key
                board.set_setting("background", key)
        elif group == "toggle":
            self._toggle(key)
        elif group == "audio":
            self._audio(key)
        elif group == "reset" and key == "reset":
            # First tap only asks. Scores stay until YES.
            self.confirm_reset = True
            self._layout()
        elif group == "confirm" and key == "reset_yes":
            board.clear_scores()
            self.confirm_reset = False
            self._layout()
        elif group == "confirm" and key == "reset_no":
            self.confirm_reset = False
            self._layout()

    def _toggle(self, key):
        board = self.menu.leaderboard
        if key == "shake":
            self.menu.screen_shake = not self.menu.screen_shake
            board.set_setting("screen_shake", self.menu.screen_shake)
        elif key == "fps":
            self.menu.show_fps = not self.menu.show_fps
            board.set_setting("show_fps", self.menu.show_fps)
        elif key == "haptics":
            self.menu.haptics = not self.menu.haptics
            board.set_setting("haptics", self.menu.haptics)

    def _audio(self, key):
        if key == "mute":
            self.menu.muted = not self.menu.muted
        elif key == "vol_down":
            self.menu.muted = False
            self.menu.sfx_volume = max(0.0, round(self.menu.sfx_volume - 0.1, 2))
        elif key == "vol_up":
            self.menu.muted = False
            self.menu.sfx_volume = min(1.0, round(self.menu.sfx_volume + 0.1, 2))
        self.menu.leaderboard.set_setting("muted", self.menu.muted)
        self.menu.leaderboard.set_setting("sfx_volume", self.menu.sfx_volume)

    def draw(self, screen):
        title = self.button_font.render("OPTIONS", True, COLOR_HUD)
        screen.blit(title, title.get_rect(center=(SCREEN_WIDTH // 2, 36)))
        note = self.small.render("Skill only. No shop, ads, or battle pass.", True, COLOR_TEXT_DIM)
        screen.blit(note, note.get_rect(center=(SCREEN_WIDTH // 2, 62)))
        for y, caption in self.captions:
            text = caption
            if caption == "AUDIO":
                level = "MUTED" if self.menu.muted else f"SFX {int(self.menu.sfx_volume * 100)}%"
                text = f"AUDIO    {level}"
            self._caption(screen, y, text)
        best = self.menu.best_score()
        for group, key, rect in self.hits:
            selected = self._selected(group, key)
            label, subtitle = self._label(group, key, best)
            draw_glow_button(
                screen, rect, label, self.small if group == "background" else self.font,
                selected=selected, subtitle=subtitle, subfont=self.small,
            )
        draw_glow_button(screen, self.back_rect, "BACK", self.button_font, selected=False)

    def _caption(self, screen, y, text):
        image = self.small.render(text, True, COLOR_TEXT_DIM)
        screen.blit(image, image.get_rect(midleft=(36, y)))

    def _selected(self, group, key):
        menu = self.menu
        if group == "difficulty":
            return menu.difficulty == key
        if group == "control":
            return menu.control_style == key
        if group == "background":
            return menu.background_id == key
        if group == "toggle":
            if key == "shake":
                return menu.screen_shake
            if key == "fps":
                return menu.show_fps
            if key == "haptics":
                return menu.haptics
        if group == "audio" and key == "mute":
            return menu.muted
        return False

    def _label(self, group, key, best):
        if group == "difficulty":
            return key.upper(), None
        if group == "control":
            return "JOYSTICK" if key == "joystick" else "D-PAD", None
        if group == "background":
            bg = next(item for item in BACKGROUNDS if item["id"] == key)
            if is_unlocked(bg, best):
                return bg["name"], None
            return bg["name"], f"locked {bg['unlock_score']}"
        if group == "toggle":
            if key == "shake":
                return "SHAKE " + ("ON" if self.menu.screen_shake else "OFF"), None
            if key == "fps":
                return "FPS " + ("ON" if self.menu.show_fps else "OFF"), None
            return "VIBRATE " + ("ON" if self.menu.haptics else "OFF"), None
        if group == "audio":
            if key == "vol_down":
                return "-", None
            if key == "vol_up":
                return "+", None
            return ("MUTED" if self.menu.muted else "MUTE"), None
        if key == "reset":
            return "RESET SCORES", None
        if key == "reset_no":
            return "NO", None
        return "YES, ERASE", None
