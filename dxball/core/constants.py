"""Every tunable number in the game.

No other module may contain a numeric literal with game meaning. Tests in
tests/test_constants.py enforce that these values stay mutually coherent.
"""

# --- Window and playfield -------------------------------------------------
WINDOW_W = 800
WINDOW_H = 900

WALL_THICKNESS = 10
HUD_H = 60

PLAYFIELD_L = WALL_THICKNESS          # 10
PLAYFIELD_R = WINDOW_W - WALL_THICKNESS  # 790
PLAYFIELD_T = HUD_H                   # 60
PLAYFIELD_B = WINDOW_H                # 900

# --- Brick grid -----------------------------------------------------------
GRID_COLS = 13
GRID_ROWS_MAX = 18

CELL_W = 60
CELL_H = 26
BRICK_W = 56
BRICK_H = 22

FIELD_ORIGIN_X = PLAYFIELD_L          # 10
FIELD_ORIGIN_Y = 100

SILVER_HITS = 2
SILVER_HITS_HARD = 3
SILVER_HARD_FROM_LEVEL = 8

# --- Paddle ---------------------------------------------------------------
PADDLE_W_NORMAL = 96
PADDLE_W_WIDE = 150
PADDLE_W_NARROW = 60
PADDLE_H = 14
PADDLE_SPEED = 620.0
PADDLE_Y = 860.0

# --- Ball -----------------------------------------------------------------
BALL_RADIUS = 7.0
BALL_BASE_SPEED = 420.0
SLOW_FACTOR = 0.70
FAST_FACTOR = 1.55

LEVEL_SPEED_MIN = 1.0
LEVEL_SPEED_MAX = 1.5

MAX_BOUNCE_ANGLE_DEG = 60.0
LAUNCH_ANGLE_DEG = 60.0
MIN_VERTICAL_FRACTION = 0.15
SPLIT_ANGLE_DEG = 22.0

# Bounds the O(balls x bricks) cost of _earliest_hit's per-ball rescan;
# uncapped MULTI_BALL stacking (3 -> 9 -> 27 -> ...) is a measured
# performance cliff well before it reaches this many balls.
MAX_BALLS = 16

# --- Capsules -------------------------------------------------------------
CAPSULE_W = 34
CAPSULE_H = 16
CAPSULE_FALL_SPEED = 170.0
CAPSULE_DROP_CHANCE = 0.22
CAPSULE_MAX_IN_FLIGHT = 3

# --- Lasers ---------------------------------------------------------------
LASER_W = 4
LASER_H = 12
LASER_SPEED = 700.0
LASER_MAX_IN_FLIGHT = 2

# --- Timing ---------------------------------------------------------------
PHYSICS_DT = 1.0 / 120.0
MAX_FRAME_TIME = 0.25
MAX_IMPACTS_PER_STEP = 4
POWERUP_DURATION = 15.0

# --- Scoring and lives ----------------------------------------------------
STARTING_LIVES = 3
EXTRA_LIFE_INTERVAL = 25_000
LEVEL_CLEAR_BONUS = 1_000
LIFE_REMAINING_BONUS = 500
ENDLESS_SPEED_STEP = 0.10

EPSILON = 1e-9
