import math

from constants import (
    JOY_DEADZONE,
    JOY_EXPO,
    JOY_SIZE_SCALE,
    SCREEN_HEIGHT,
    SCREEN_WIDTH,
    STICK_REVERSE_CONE,
)


def shortest_turn(current, target):
    """Degrees from current to target, in (-180, 180]. Negative means clockwise on screen."""
    return (target - current + 180.0) % 360.0 - 180.0


def stick_heading(dx, dy):
    """Ship rotation, in degrees, that points exactly along this stick offset.

    0 is down the screen, matching Player.facing. atan2 is continuous around
    the circle: 13, 197, and 359 stay those headings (mod 360), with no 4-way
    or 8-way snap.
    """
    return math.degrees(math.atan2(-dx, dy))


def stick_in_rear_cone(ship_rotation, stick_heading, cone=None):
    """True when the stick is within `cone` degrees of straight behind the nose.

    The check uses the short way around the circle, so 350° and 10° still meet.
    """
    if cone is None:
        cone = STICK_REVERSE_CONE
    behind = (ship_rotation + 180.0) % 360.0
    return abs(shortest_turn(behind, stick_heading)) <= cone


def stick_offset(heading_degrees, amount=1.0):
    """Pixel offset that points the stick at heading_degrees. Inverse of stick_heading."""
    rad = math.radians(heading_degrees)
    return (-math.sin(rad) * amount, math.cos(rad) * amount)


def stick_axis(offset, radius):
    """Signed stick response, from -1 to 1, for one axis.

    The dead zone and the expo curve apply to this axis by itself, so a small
    nudge stays small. Positive offset stays positive.
    """
    if radius <= 0:
        return 0.0
    travel = offset / radius
    if travel > 1.0:
        travel = 1.0
    elif travel < -1.0:
        travel = -1.0
    magnitude = abs(travel)
    if magnitude <= JOY_DEADZONE:
        return 0.0
    unit = (magnitude - JOY_DEADZONE) / (1.0 - JOY_DEADZONE)
    shaped = unit ** JOY_EXPO
    return shaped if travel > 0.0 else -shaped


def stick_thrust(distance, radius):
    """0..1 thrust from how far the knob is from center. 0 inside the dead zone."""
    if radius <= 0:
        return 0.0
    travel = min(1.0, max(0.0, distance / radius))
    if travel <= JOY_DEADZONE:
        return 0.0
    # 0 at the edge of the dead zone, 1 at full throw.
    unit = (travel - JOY_DEADZONE) / (1.0 - JOY_DEADZONE)
    return unit ** JOY_EXPO


def radius_for_size(size):
    """Base radius in pixels. Large is the default and stays inside the corner."""
    short = min(SCREEN_WIDTH, SCREEN_HEIGHT)
    scale = JOY_SIZE_SCALE.get(size, JOY_SIZE_SCALE["large"])
    radius = short * scale
    # Corner placement is (margin + r, height - margin - r), so r cannot
    # eat the whole corner.
    margin = 18
    limit = min(SCREEN_WIDTH, SCREEN_HEIGHT) * 0.5 - margin
    return max(56.0, min(radius, limit))
