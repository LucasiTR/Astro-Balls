SCREEN_WIDTH = 1280
SCREEN_HEIGHT = 720
LINE_WIDTH = 2

PLAYER_RADIUS = 20
PLAYER_TURN_SPEED = 300
PLAYER_SHOOT_SPEED = 500
PLAYER_SHOOT_COOLDOWN_SECONDS = 0.3

# Coupled drift, closer to Star Citizen than to classic endless Asteroids coast.
# Thrust speeds you up along the nose. Letting go glides for a couple of seconds.
PLAYER_ACCEL = 275.0  # was 240; about 15% quicker, coast damping is unchanged
PLAYER_MAX_SPEED = 320.0  # was 280; about 14% faster, same glide afterward
# Per-second exponential damping. 0.85 fades top speed to ~8% in about 3 seconds.
PLAYER_COAST_DAMPING = 0.85
# Much weaker while the engine is on, so thrust can still reach top speed.
PLAYER_THRUST_DAMPING = 0.08
PLAYER_BRAKE_STRENGTH = 180.0  # pixels per second squared, against current velocity
# How fast velocity swings toward the nose while thrusting (coupled-mode steer).
PLAYER_ALIGN_STRENGTH = 1.4
# Reverse only creeps backward once you are already this slow.
PLAYER_BRAKE_STANDSTILL = 45.0
PLAYER_REVERSE_ACCEL = 50.0
PLAYER_REVERSE_MAX = 36.0

ASTEROID_MIN_RADIUS = 20
ASTEROID_KINDS = 3
ASTEROID_SPAWN_RATE_SECONDS = 0.8
ASTEROID_MAX_RADIUS = ASTEROID_MIN_RADIUS * ASTEROID_KINDS

SHOT_RADIUS = 5

# Seconds the ship stays off the board after a hit. From the sounds update.
PLAYER_RESPAWN_SECONDS = 5.0
# After the countdown, blink and ignore rocks for this long. Firing does not cancel it.
RESPAWN_SHIELD_SECONDS = 2.5
# Extra wait, at most, for a clear patch in the middle. Then the ship appears anyway.
RESPAWN_READY_SECONDS = 2.0
RESPAWN_SAFE_RADIUS = 150.0
# Fresh ship: don't drop a rock on the nearest edge, or throw one straight at it.
RESPAWN_SPAWN_GUARD_SECONDS = 1.0
RESPAWN_AIM_DEGREES = 18.0

# Beam is a line weapon. It stays locked until the score reaches this.
BEAM_UNLOCK_SCORE = 2000
BEAM_LENGTH = 760
BEAM_RECHARGE_SECONDS = 4.5  # starts only after the beam turns off
BEAM_VISIBLE_SECONDS = 5.0
BEAM_WIDTH = 12  # twice the old 6px line
BEAM_CORE_WIDTH = 4

# Bright colors on dark space so the ship stays readable on a phone.
# This is the 0.3.0 palette.
COLOR_BG = (4, 6, 16)
COLOR_SHIP = (80, 240, 255)
COLOR_FLAME = (255, 150, 40)
COLOR_SHOT = (255, 236, 90)
COLOR_ASTEROID_SMALL = (130, 230, 255)
COLOR_ASTEROID_MED = (255, 170, 70)
COLOR_ASTEROID_LARGE = (220, 140, 255)
COLOR_BEAM = (140, 255, 190)
COLOR_BEAM_CORE = (230, 255, 245)
COLOR_HUD = (236, 244, 255)
COLOR_BEAM_READY = (120, 255, 170)
COLOR_BEAM_WAIT = (140, 160, 180)
COLOR_EXPLOSION = (255, 120, 70)
COLOR_TEXT_DIM = (190, 200, 220)

# Analog stick. Dead zone is a fraction of the base. Expo > 1 keeps the
# first half of the throw gentle so small moves stay precise.
JOY_DEADZONE = 0.09
JOY_EXPO = 1.8
# Low-pass time constant. About three frames at 60fps, so jitter dies
# without a lag you can feel.
JOY_SMOOTH_SECONDS = 0.045
# Stick inside this many degrees of straight behind the nose brakes instead of turning.
STICK_REVERSE_CONE = 35.0
# Share of the short screen edge. Large is about 1.6x the old 78px stick
# and is still clamped so the base stays on screen.
JOY_SIZE_SCALE = {"small": 0.108, "medium": 0.145, "large": 0.175}

# Options screen only. Main menu and game over stay full size.
# 0.75 is three quarters of the old Options layout, in both width and height.
OPTIONS_UI_SCALE = 0.75
