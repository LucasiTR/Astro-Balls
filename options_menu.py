import pygame
from backgrounds import BACKGROUNDS, is_unlocked
from constants import COLOR_HUD, COLOR_TEXT_DIM, SCREEN_WIDTH
from viewport import event_logical_pos
from audio import play
from widgets import draw_options_button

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
        y = 58
        y = self._section(y, "GAME", "difficulty", [("easy", "EASY"), ("medium", "MEDIUM"), ("hard", "HARD")])
        y = self._section(y, "CONTROLS", "control", [("joystick", "JOYSTICK"), ("dpad", "D-PAD")])
        y = self._section(y, "STICK SIZE", "joy_size", [("small", "SMALL"), ("medium", "MED"), ("large", "LARGE")])
        self.captions.append((y, "GRAPHICS"))
        y += self.small.get_height() + 8
        self._background_row(y)
        y += 58 + 8
        y = self._section(
            y, "DISPLAY", "toggle",
            [("shake", "SHAKE"), ("fps", "FPS"), ("twinkle", "TWINKLE"), ("haptics", "VIBRATE")],
        )
        y = self._section(y, "AUDIO", "audio", [("vol_down", "-"), ("vol_up", "+"), ("mute", "MUTE")])
        if self.confirm_reset:
            y = self._section(y, "ERASE HIGH SCORES?", "confirm", [("reset_no", "NO"), ("reset_yes", "YES, ERASE")])
        else:
            y = self._section(y, "OTHER", "reset", [("reset", "RESET SCORES")])
        # Back sits under the last row, never on top of it.
        self.back_rect = pygame.Rect((SCREEN_WIDTH - 420) // 2, y + 4, 420, 52)

    def _section(self, y, caption, group, items):
        """Caption on its own line, then the buttons. Returns the y under the row."""
        self.captions.append((y, caption))
        button_y = y + self.small.get_height() + 6
        height = 46
        self._row(button_y, group, items, height)
        return button_y + height + 4

    def _row(self, y, group, items, height=52):
        gap = 14
        labels = [self._label(group, key, 0)[0] for key, _unused in items]
        text_width = max(self.font.size(label)[0] for label in labels)
        # Wide enough for the words, and still a large touch target.
        needed = text_width + 36
        max_width = (SCREEN_WIDTH - 48 - gap * (len(items) - 1)) // len(items)
        width = min(max_width, max(needed, 150))
        total = len(items) * width + (len(items) - 1) * gap
        x = (SCREEN_WIDTH - total) // 2
        for key, _label in items:
            rect = pygame.Rect(x, y, width, height)
            self.hits.append((group, key, rect))
            x += width + gap

    def _background_row(self, y):
        gap = 10
        count = len(BACKGROUNDS)
        width = min(168, (SCREEN_WIDTH - 48 - gap * (count - 1)) // count)
        total = count * width + (count - 1) * gap
        x = (SCREEN_WIDTH - total) // 2
        for bg in BACKGROUNDS:
            rect = pygame.Rect(x, y, width, 58)
            self.hits.append(("background", bg["id"], rect))
            x += width + gap

    def handle(self, events, window_size, dest, escaped=False):
        if escaped:
            self.confirm_reset = False
            return "MENU"
        for event in events:
            if event.type == pygame.KEYDOWN and event.key in (pygame.K_ESCAPE, pygame.K_RETURN):
                self.confirm_reset = False
                play("ui_tap")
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
                play("ui_tap")
                return "MENU"
            for group, key, rect in self.hits:
                if rect.collidepoint(point):
                    self._activate(group, key)
                    return None
        return None

    def _activate(self, group, key):
        board = self.menu.leaderboard
        changed = False
        if group == "difficulty":
            changed = self.menu.difficulty != key
            self.menu.difficulty = key
            board.set_setting("difficulty", key)
        elif group == "control":
            changed = self.menu.control_style != key
            self.menu.control_style = key
            board.set_setting("control", key)
        elif group == "joy_size":
            changed = self.menu.joy_size != key
            self.menu.joy_size = key
            board.set_setting("joy_size", key)
        elif group == "background":
            bg = next(item for item in BACKGROUNDS if item["id"] == key)
            if is_unlocked(bg, self.menu.best_score()):
                changed = self.menu.background_id != key
                self.menu.background_id = key
                board.set_setting("background", key)
        elif group == "toggle":
            self._toggle(key)
            changed = True
        elif group == "audio":
            self._audio(key)
            changed = True
        elif group == "reset" and key == "reset":
            # First tap only asks. Scores stay until YES.
            self.confirm_reset = True
            self._layout()
        elif group == "confirm" and key == "reset_yes":
            board.clear_scores()
            self.confirm_reset = False
            self._layout()
            changed = True
        elif group == "confirm" and key == "reset_no":
            self.confirm_reset = False
            self._layout()
        # A new choice gets the higher blip. A tap that changes nothing stays the click.
        play("ui_confirm" if changed else "ui_tap")

    def _toggle(self, key):
        board = self.menu.leaderboard
        if key == "shake":
            self.menu.screen_shake = not self.menu.screen_shake
            board.set_setting("screen_shake", self.menu.screen_shake)
        elif key == "fps":
            self.menu.show_fps = not self.menu.show_fps
            board.set_setting("show_fps", self.menu.show_fps)
        elif key == "twinkle":
            self.menu.twinkle = not self.menu.twinkle
            board.set_setting("twinkle", self.menu.twinkle)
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
        screen.blit(title, title.get_rect(center=(SCREEN_WIDTH // 2, 28)))
        note = self.small.render("Skill only. No shop, ads, or battle pass.", True, COLOR_TEXT_DIM)
        screen.blit(note, note.get_rect(center=(SCREEN_WIDTH // 2, 54)))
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
            draw_options_button(
                screen, rect, label, self.small if group == "background" else self.font,
                selected=selected, subtitle=subtitle, subfont=self.small,
            )
        draw_options_button(screen, self.back_rect, "BACK", self.button_font, selected=False)

    def _caption(self, screen, y, text):
        image = self.small.render(text, True, COLOR_TEXT_DIM)
        screen.blit(image, image.get_rect(midtop=(SCREEN_WIDTH // 2, y)))

    def _selected(self, group, key):
        menu = self.menu
        if group == "difficulty":
            return menu.difficulty == key
        if group == "control":
            return menu.control_style == key
        if group == "joy_size":
            return menu.joy_size == key
        if group == "background":
            return menu.background_id == key
        if group == "toggle":
            if key == "shake":
                return menu.screen_shake
            if key == "fps":
                return menu.show_fps
            if key == "twinkle":
                return menu.twinkle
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
        if group == "joy_size":
            return {"small": "SMALL", "medium": "MED", "large": "LARGE"}.get(key, key.upper()), None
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
            if key == "twinkle":
                return "TWINKLE " + ("ON" if self.menu.twinkle else "OFF"), None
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
