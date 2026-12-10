import math

import pygame
from constants import SCREEN_HEIGHT, SCREEN_WIDTH
from viewport import event_logical_pos


class TouchController:
    """On-screen stick and buttons. Keyboard input is read separately and combined.

    The stick turns the ship when pushed sideways and thrusts when pushed up,
    matching WASD. The two buttons are thrust and fire. Mouse clicks hit the
    same controls, so the layout can be tried on a PC.
    """

    def __init__(self) -> None:
        self.joy_center = (140, SCREEN_HEIGHT - 150)
        self.joy_radius = 78
        self.thrust_center = (SCREEN_WIDTH - 120, SCREEN_HEIGHT - 250)
        self.thrust_radius = 52
        self.fire_center = (SCREEN_WIDTH - 250, SCREEN_HEIGHT - 120)
        self.fire_radius = 52
        self.deadzone = 18
        self.active: dict[tuple, dict] = {}
        self.signals = self._blank_signals()
        self._font = None

    def clear(self) -> None:
        self.active.clear()
        self.signals = self._blank_signals()

    def process_events(self, events, window_size, dest) -> dict:
        for event in events:
            pos = event_logical_pos(event, window_size, dest)
            pointer = self._pointer_id(event)
            if event.type in (pygame.MOUSEBUTTONDOWN, pygame.FINGERDOWN):
                if event.type == pygame.MOUSEBUTTONDOWN and getattr(event, "button", 1) != 1:
                    continue
                if pos is None:
                    continue
                role = self._role_at(pos)
                if role is not None:
                    self.active[pointer] = {"role": role, "pos": pos}
            elif event.type in (pygame.MOUSEMOTION, pygame.FINGERMOTION):
                held = self.active.get(pointer)
                if held is not None and pos is not None:
                    held["pos"] = pos
            elif event.type in (pygame.MOUSEBUTTONUP, pygame.FINGERUP):
                if event.type == pygame.MOUSEBUTTONUP and getattr(event, "button", 1) != 1:
                    continue
                self.active.pop(pointer, None)

        self.signals = self._signals_from_active()
        return self.signals

    def draw(self, screen: pygame.Surface) -> None:
        # Highlight a button only while that button is held. Stick-up also thrusts,
        # and that should move the knob, not light up GO.
        thrust_on = any(held["role"] == "THRUST" for held in self.active.values())
        fire_on = any(held["role"] == "FIRE" for held in self.active.values())
        thrust_color = (0, 220, 80) if thrust_on else (140, 140, 140)
        fire_color = (230, 50, 50) if fire_on else (180, 70, 70)
        pygame.draw.circle(screen, (150, 150, 150), self.joy_center, self.joy_radius, 2)
        pygame.draw.circle(screen, (0, 220, 220), self._knob_pos(), 26)
        pygame.draw.circle(
            screen, thrust_color, self.thrust_center, self.thrust_radius, 0 if thrust_on else 2
        )
        pygame.draw.circle(
            screen, fire_color, self.fire_center, self.fire_radius, 0 if fire_on else 2
        )
        font = self._label_font()
        if font is None:
            return
        self._label(screen, font, "TURN", self.joy_center, (180, 180, 180))
        self._label(screen, font, "GO", self.thrust_center, (230, 255, 230))
        self._label(screen, font, "FIRE", self.fire_center, (255, 220, 220))

    def _role_at(self, pos) -> str | None:
        if self._near(pos, self.thrust_center, self.thrust_radius):
            return "THRUST"
        if self._near(pos, self.fire_center, self.fire_radius):
            return "FIRE"
        if self._near(pos, self.joy_center, self.joy_radius + 24):
            return "STEER"
        return None

    def _signals_from_active(self) -> dict:
        signals = self._blank_signals()
        for held in self.active.values():
            role = held["role"]
            if role == "THRUST":
                signals["thrust"] = True
            elif role == "FIRE":
                signals["shoot"] = True
            elif role == "STEER":
                dx = held["pos"][0] - self.joy_center[0]
                dy = held["pos"][1] - self.joy_center[1]
                if dx < -self.deadzone:
                    signals["rotate_left"] = True
                elif dx > self.deadzone:
                    signals["rotate_right"] = True
                if dy < -self.deadzone:
                    signals["thrust"] = True
                elif dy > self.deadzone:
                    signals["reverse"] = True
        return signals

    def _knob_pos(self) -> tuple[float, float]:
        for held in self.active.values():
            if held["role"] != "STEER":
                continue
            dx = held["pos"][0] - self.joy_center[0]
            dy = held["pos"][1] - self.joy_center[1]
            distance = math.hypot(dx, dy)
            if distance > self.joy_radius and distance > 0:
                scale = self.joy_radius / distance
                dx *= scale
                dy *= scale
            return (self.joy_center[0] + dx, self.joy_center[1] + dy)
        return self.joy_center

    def _label_font(self):
        if self._font is not None:
            return self._font
        try:
            self._font = pygame.font.Font(None, 22)
        except pygame.error:
            self._font = False
        return self._font or None

    @staticmethod
    def _label(screen, font, text, center, color) -> None:
        image = font.render(text, True, color)
        rect = image.get_rect(center=center)
        screen.blit(image, rect)

    @staticmethod
    def _blank_signals() -> dict:
        return {
            "thrust": False,
            "reverse": False,
            "shoot": False,
            "rotate_left": False,
            "rotate_right": False,
        }

    @staticmethod
    def _pointer_id(event) -> tuple:
        finger_id = getattr(event, "finger_id", None)
        if event.type in (pygame.FINGERDOWN, pygame.FINGERUP, pygame.FINGERMOTION) and finger_id is not None:
            return ("finger", finger_id)
        return ("mouse", 0)

    @staticmethod
    def _near(pos, center, radius) -> bool:
        return math.hypot(pos[0] - center[0], pos[1] - center[1]) <= radius
