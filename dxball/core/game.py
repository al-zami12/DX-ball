"""The simulation. Imports no pygame, opens no window, plays no sound."""

from __future__ import annotations

import math
import random
from collections import deque
from dataclasses import dataclass
from enum import Enum, auto
from typing import Callable

from dxball.core import constants as C
from dxball.core.collision import (
    Hit,
    apply_shallow_angle_guard,
    launch_velocity,
    paddle_bounce_velocity,
    reflect,
    sweep_circle_aabb,
)
from dxball.core.entities import (
    BRICK_POINTS, OPPOSITE, POWERUP_WEIGHTS, TIMED_POWERUPS, Ball, Brick,
    BrickKind, Capsule, Laser, Paddle, PowerUpKind,
)
from dxball.core.events import (
    BallLost, BrickDestroyed, BrickHit, Event, ExtraLife, GameOver, LaserFired,
    LevelComplete, LifeLost, PaddleBounce, PowerUpCollected, PowerUpExpired,
    PowerUpSpawned, WallBounce,
)
from dxball.core.level import Level
from dxball.core.vector import Vec2


class Phase(Enum):
    SERVING = auto()
    PLAYING = auto()
    LEVEL_COMPLETE = auto()
    GAME_OVER = auto()


@dataclass(frozen=True, slots=True)
class InputState:
    left: bool = False
    right: bool = False
    fire: bool = False
    """Held state of the fire key. Edge detection happens inside GameState."""


PLAYFIELD_CENTER_X = (C.PLAYFIELD_L + C.PLAYFIELD_R) / 2


class GameState:
    def __init__(self, levels: list[Level], rng: random.Random | None = None) -> None:
        if not levels:
            raise ValueError("GameState requires at least one level")
        self.levels = levels
        self.rng = rng if rng is not None else random.Random()

        self.level_index = 0
        self.cycle = 0
        self.score = 0
        self.lives = C.STARTING_LIVES
        self.phase = Phase.SERVING

        self.paddle = Paddle(center_x=PLAYFIELD_CENTER_X)
        self.balls: list[Ball] = []
        self.bricks: list[Brick] = []
        self.capsules: list[Capsule] = []
        self.lasers: list[Laser] = []
        self.timers: dict[PowerUpKind, float] = {}

        self._grid: dict[tuple[int, int], Brick] = {}
        self._paddle_dir = 0
        self._fire_was_down = False
        self._next_extra_life = C.EXTRA_LIFE_INTERVAL

        self._load_level(0)

    # --- derived state ----------------------------------------------------

    @property
    def level(self) -> Level:
        return self.levels[self.level_index]

    @property
    def level_number(self) -> int:
        return self.level_index + 1

    @property
    def speed_multiplier(self) -> float:
        return self.level.speed * (1.0 + self.cycle * C.ENDLESS_SPEED_STEP)

    @property
    def ball_speed(self) -> float:
        speed = C.BALL_BASE_SPEED * self.speed_multiplier
        if PowerUpKind.SLOW in self.timers:
            speed *= C.SLOW_FACTOR
        elif PowerUpKind.FAST in self.timers:
            speed *= C.FAST_FACTOR
        return speed

    @property
    def paddle_width(self) -> float:
        if PowerUpKind.EXPAND in self.timers:
            return C.PADDLE_W_WIDE
        if PowerUpKind.SHRINK in self.timers:
            return C.PADDLE_W_NARROW
        return C.PADDLE_W_NORMAL

    # --- level and serve setup -------------------------------------------

    def _load_level(self, index: int) -> None:
        self.level_index = index
        level = self.levels[index]
        self.bricks = [
            Brick(col=b.col, row=b.row, kind=b.kind, hits_left=b.hits_left)
            for b in level.bricks
        ]
        self._grid = {(b.col, b.row): b for b in self.bricks}
        self.capsules.clear()
        self.lasers.clear()
        self.timers.clear()
        self._serve()

    def _serve(self) -> None:
        self.paddle.width = self.paddle_width
        self.balls = [
            Ball(
                pos=Vec2(self.paddle.center_x, C.PADDLE_Y - C.PADDLE_H / 2 - C.BALL_RADIUS),
                vel=Vec2(0.0, 0.0),
                stuck=True,
                stuck_offset=0.0,
            )
        ]
        self.phase = Phase.SERVING

    # --- the step ---------------------------------------------------------

    def step(self, dt: float, inputs: InputState) -> list[Event]:
        events: list[Event] = []
        if dt <= 0.0 or self.phase in (Phase.LEVEL_COMPLETE, Phase.GAME_OVER):
            # Keep edge-detection current even on frames we do not simulate,
            # or a fire key held across a phase transition reads as a fresh
            # press on the next live frame and auto-launches the serve.
            self._fire_was_down = inputs.fire
            return events

        self._move_paddle(dt, inputs)
        self._handle_fire(inputs, events)
        self._tick_timers(dt, events)
        for ball in list(self.balls):
            self._advance_ball(ball, dt, events)
        self._resolve_paddle_overlap(events)
        self._move_capsules(dt, events)
        self._move_lasers(dt, events)
        self._check_level_complete(events)
        self._cull_lost_balls(events)
        return events

    def _move_paddle(self, dt: float, inputs: InputState) -> None:
        direction = (1 if inputs.right else 0) - (1 if inputs.left else 0)
        self._paddle_dir = direction
        self.paddle.width = self.paddle_width
        self.paddle.center_x += direction * C.PADDLE_SPEED * dt

        half = self.paddle.width / 2
        self.paddle.center_x = max(C.PLAYFIELD_L + half,
                                   min(C.PLAYFIELD_R - half, self.paddle.center_x))

        rest_y = C.PADDLE_Y - C.PADDLE_H / 2 - C.BALL_RADIUS
        for ball in self.balls:
            if ball.stuck:
                ball.pos = Vec2(self.paddle.center_x + ball.stuck_offset, rest_y)

    def _handle_fire(self, inputs: InputState, events: list[Event]) -> None:
        pressed = inputs.fire and not self._fire_was_down
        self._fire_was_down = inputs.fire
        if not pressed:
            return
        launched = False
        for ball in self.balls:
            if ball.stuck:
                ball.stuck = False
                ball.stuck_offset = 0.0
                ball.vel = launch_velocity(self.ball_speed, self._paddle_dir)
                launched = True
        if launched:
            self.phase = Phase.PLAYING
            return
        if PowerUpKind.LASER in self.timers:
            self._fire_laser(events)

    def _advance_ball(self, ball: Ball, dt: float, events: list[Event]) -> None:
        if ball.stuck:
            return
        remaining = dt
        for _ in range(C.MAX_IMPACTS_PER_STEP):
            hit, handler = self._earliest_hit(ball, remaining)
            if hit is None:
                break
            ball.pos = hit.point
            handler(ball, hit, events)
            ball.vel = apply_shallow_angle_guard(ball.vel)
            remaining -= hit.t
            if remaining <= C.EPSILON:
                return
        else:
            # Budget exhausted with impacts still pending. Forfeit the leftover
            # motion rather than advancing without collision checks: losing
            # <=3.5 px of travel once is far safer than tunnelling into a
            # surface, which is permanent.
            return
        ball.pos = ball.pos + ball.vel * remaining

    def _earliest_hit(self, ball: Ball, max_t: float):
        """Return (hit, handler) for the first surface struck, or (None, None).

        Tasks 9 and 11 extend this with bricks; keeping the search in one
        place is what makes 'earliest wins' true across all surface types.
        """
        best: Hit | None = None
        best_handler = None
        for box, handler in self._collidable_surfaces():
            hit = sweep_circle_aabb(ball.pos, ball.vel, ball.radius, box, max_t)
            if hit is not None and (best is None or hit.t < best.t):
                best, best_handler = hit, handler
        return best, best_handler

    def _collidable_surfaces(self):
        far = 10_000.0
        yield ((C.PLAYFIELD_L - far, C.PLAYFIELD_T - far,
                C.PLAYFIELD_L, C.PLAYFIELD_B + far), self._on_wall)
        yield ((C.PLAYFIELD_R, C.PLAYFIELD_T - far,
                C.PLAYFIELD_R + far, C.PLAYFIELD_B + far), self._on_wall)
        yield ((C.PLAYFIELD_L - far, C.PLAYFIELD_T - far,
                C.PLAYFIELD_R + far, C.PLAYFIELD_T), self._on_wall)
        for brick in self.bricks:
            yield (brick.aabb(), self._make_brick_handler(brick))
        yield (self.paddle.aabb(), self._on_paddle)

    def _on_wall(self, ball: Ball, hit: Hit, events: list[Event]) -> None:
        ball.vel = reflect(ball.vel, hit.normal)
        events.append(WallBounce(pos=hit.point))

    def _on_paddle(self, ball: Ball, hit: Hit, events: list[Event]) -> None:
        if hit.normal.y >= 0.0:
            ball.vel = reflect(ball.vel, hit.normal)
            events.append(PaddleBounce(pos=hit.point))
            return
        self._apply_paddle_contact(ball, hit.point.x, events)

    def _apply_paddle_contact(self, ball: Ball, contact_x: float,
                              events: list[Event]) -> None:
        """The CATCH-or-bounce decision shared by a normal top-face hit
        (_on_paddle) and the overlap-recovery top branch
        (_resolve_paddle_overlap). Extracted because the two used to
        duplicate this decision, which is exactly the kind of drift that
        goes unnoticed when the two call sites come from different tasks.

        `ball.pos` is assumed already set to the contact point by the
        caller (both call sites do this before invoking the helper), so it
        is used directly for the emitted event's position.
        """
        if PowerUpKind.CATCH in self.timers:
            ball.stuck = True
            ball.stuck_offset = max(
                -self.paddle.width / 2,
                min(self.paddle.width / 2, contact_x - self.paddle.center_x),
            )
            ball.vel = Vec2(0.0, 0.0)
        else:
            ball.vel = paddle_bounce_velocity(
                contact_x, self.paddle.center_x,
                self.paddle.width, self.ball_speed,
            )
        events.append(PaddleBounce(pos=ball.pos))

    def _resolve_paddle_overlap(self, events: list[Event]) -> None:
        """Recover from the paddle moving INTO a ball.

        sweep_circle_aabb only sees the ball's velocity, so a laterally moving
        paddle can engulf a ball without ever registering a hit; left alone the
        paddle passes straight through it. Resolve by minimum translation:
        push the ball out along whichever axis it is least deep into, so a
        side clip is shoved sideways rather than scooped onto the paddle top.

        The top-face branch honours CATCH: with it active the ball sticks to
        the paddle instead of bouncing.
        """
        left, top, right, bottom = self.paddle.aabb()
        for ball in self.balls:
            if ball.stuck:
                continue
            nearest_x = max(left, min(right, ball.pos.x))
            nearest_y = max(top, min(bottom, ball.pos.y))
            dx = ball.pos.x - nearest_x
            dy = ball.pos.y - nearest_y
            if dx * dx + dy * dy >= ball.radius * ball.radius:
                continue

            out_top = ball.pos.y - (top - ball.radius)
            out_bottom = (bottom + ball.radius) - ball.pos.y
            out_left = ball.pos.x - (left - ball.radius)
            out_right = (right + ball.radius) - ball.pos.x

            # Vertical pushes are always available: the paddle sits well clear
            # of the ceiling and the floor is not a collision box, so both
            # targets are always legal positions.
            candidates: list[tuple[float, str]] = [
                (out_top, "top"),
                (out_bottom, "bottom"),
            ]
            # A sideways push is only available when there is room for the ball
            # between the paddle's edge and the wall. With the paddle flush to
            # a wall there is none, and forcing one would bury the ball inside
            # the paddle -- so that axis is simply not a candidate.
            if left - ball.radius >= C.PLAYFIELD_L + ball.radius:
                candidates.append((out_left, "left"))
            if right + ball.radius <= C.PLAYFIELD_R - ball.radius:
                candidates.append((out_right, "right"))

            # min() keeps the first of any tie, so top wins over bottom.
            _, axis = min(candidates, key=lambda c: c[0])

            if axis == "top":
                ball.pos = Vec2(ball.pos.x, top - ball.radius)
                self._apply_paddle_contact(ball, ball.pos.x, events)
            elif axis == "bottom":
                # Below the paddle and on its way out. Push clear and let it
                # go -- rescuing a ball from under the paddle is not a save.
                ball.pos = Vec2(ball.pos.x, bottom + ball.radius)
                if ball.vel.y < 0.0:
                    ball.vel = Vec2(ball.vel.x, -ball.vel.y)
            elif axis == "left":
                ball.pos = Vec2(left - ball.radius, ball.pos.y)
                if ball.vel.x > 0.0:
                    ball.vel = Vec2(-ball.vel.x, ball.vel.y)
                events.append(PaddleBounce(pos=ball.pos))
            else:
                ball.pos = Vec2(right + ball.radius, ball.pos.y)
                if ball.vel.x < 0.0:
                    ball.vel = Vec2(-ball.vel.x, ball.vel.y)
                events.append(PaddleBounce(pos=ball.pos))

    def _cull_lost_balls(self, events: list[Event]) -> None:
        surviving: list[Ball] = []
        for ball in self.balls:
            if ball.pos.y - ball.radius > C.PLAYFIELD_B:
                events.append(BallLost(pos=ball.pos))
            else:
                surviving.append(ball)
        self.balls = surviving
        if not self.balls:
            self._lose_life(events)

    def _lose_life(self, events: list[Event]) -> None:
        if self.phase in (Phase.LEVEL_COMPLETE, Phase.GAME_OVER):
            return
        self.lives -= 1
        events.append(LifeLost(lives_remaining=self.lives))
        self.capsules.clear()
        self.lasers.clear()
        self.timers.clear()
        if self.lives <= 0:
            self.lives = 0
            self.phase = Phase.GAME_OVER
            events.append(GameOver(score=self.score))
            return
        self._serve()

    def _check_level_complete(self, events: list[Event]) -> None:
        if any(not b.is_indestructible for b in self.bricks):
            return
        self._complete_level(events)

    def _complete_level(self, events: list[Event]) -> None:
        if self.phase is not Phase.PLAYING:
            return
        bonus = C.LEVEL_CLEAR_BONUS + C.LIFE_REMAINING_BONUS * self.lives
        self.phase = Phase.LEVEL_COMPLETE
        events.append(LevelComplete(level_index=self.level_index, bonus=bonus))
        self._award(bonus, events)

    def advance_level(self) -> None:
        """Called by the shell once the level-complete screen is dismissed."""
        next_index = self.level_index + 1
        if next_index >= len(self.levels):
            next_index = 0
            self.cycle += 1
        self._load_level(next_index)

    def _make_brick_handler(self, brick: Brick):
        def handler(ball: Ball, hit: Hit, events: list[Event]) -> None:
            piercing = (PowerUpKind.POWER_BALL in self.timers
                        and not brick.is_indestructible)
            if not piercing:
                ball.vel = reflect(ball.vel, hit.normal)
            self._damage_brick(brick, events)
        return handler

    def _damage_brick(self, brick: Brick, events: list[Event]) -> None:
        """Apply one hit. Gold absorbs it; explosives detonate; others chip."""
        if brick.destroyed:
            return
        if brick.is_indestructible:
            events.append(BrickHit(pos=brick.center(), kind=brick.kind))
            return
        if brick.kind is BrickKind.EXPLOSIVE:
            self._detonate(brick, events)
            return

        brick.hits_left -= 1
        if brick.hits_left > 0:
            events.append(BrickHit(pos=brick.center(), kind=brick.kind))
            return

        self._destroy(brick, events)

    def _detonate(self, origin: Brick, events: list[Event]) -> None:
        """Breadth-first chain; every brick detonates at most once, which is
        what makes cyclic layouts terminate (spec section 4)."""
        queue: deque[Brick] = deque([origin])
        detonated: set[Brick] = {origin}

        while queue:
            bomb = queue.popleft()
            if bomb.destroyed:
                continue
            self._destroy(bomb, events)

            for dcol in (-1, 0, 1):
                for drow in (-1, 0, 1):
                    if dcol == 0 and drow == 0:
                        continue
                    neighbour = self._grid.get((bomb.col + dcol, bomb.row + drow))
                    if neighbour is None or neighbour.destroyed:
                        continue
                    if neighbour.is_indestructible:
                        continue  # blasts never remove gold
                    if neighbour.kind is BrickKind.EXPLOSIVE:
                        # Do not route through _damage_brick: that would
                        # recurse into a fresh _detonate per neighbour,
                        # discarding this shared `detonated` set and turning
                        # the guaranteed-terminating BFS into unbounded DFS.
                        if neighbour not in detonated:
                            detonated.add(neighbour)
                            queue.append(neighbour)
                        continue
                    neighbour.hits_left -= 1
                    if neighbour.hits_left > 0:
                        events.append(BrickHit(pos=neighbour.center(),
                                               kind=neighbour.kind))
                        continue
                    self._destroy(neighbour, events)

    def _destroy(self, brick: Brick, events: list[Event]) -> None:
        """The single destruction path: remove, announce, score.

        Every route that destroys a brick goes through here -- ball impact,
        blast origin, blast neighbour. Task 10 hangs capsule drops off this
        one place rather than off three call sites.
        """
        points = BRICK_POINTS[brick.kind]
        self._remove_brick(brick)
        events.append(BrickDestroyed(pos=brick.center(), kind=brick.kind,
                                     points=points))
        self._award(points, events)
        self._maybe_drop_capsule(brick.center(), events)

    def _remove_brick(self, brick: Brick) -> None:
        """Take a brick out of play. Gold never reaches here -- the guard is
        repeated at the primitive so the invariant does not depend on every
        caller remembering it."""
        if brick.is_indestructible:
            return
        brick.destroyed = True
        self._grid.pop((brick.col, brick.row), None)
        self.bricks.remove(brick)

    def _award(self, points: int, events: list[Event]) -> None:
        """Extra-life bookkeeping lives here so no caller can forget it."""
        self.score += points
        while self.score >= self._next_extra_life:
            self.lives += 1
            self._next_extra_life += C.EXTRA_LIFE_INTERVAL
            events.append(ExtraLife(lives=self.lives))

    # --- power-ups ----------------------------------------------------

    def _roll_powerup_kind(self) -> PowerUpKind:
        kinds = list(POWERUP_WEIGHTS)
        weights = [POWERUP_WEIGHTS[k] for k in kinds]
        return self.rng.choices(kinds, weights=weights, k=1)[0]

    def _maybe_drop_capsule(self, pos: Vec2, events: list[Event]) -> None:
        if len(self.capsules) >= C.CAPSULE_MAX_IN_FLIGHT:
            return
        if self.rng.random() >= C.CAPSULE_DROP_CHANCE:
            return
        kind = self._roll_powerup_kind()
        self.capsules.append(Capsule(pos=pos, kind=kind))
        events.append(PowerUpSpawned(pos=pos, kind=kind))

    def _move_capsules(self, dt: float, events: list[Event]) -> None:
        paddle_box = self.paddle.aabb()
        surviving: list[Capsule] = []
        for capsule in self.capsules:
            capsule.pos = capsule.pos + Vec2(0.0, C.CAPSULE_FALL_SPEED * dt)
            if _boxes_overlap(capsule.aabb(), paddle_box):
                self._collect(capsule.kind, events)
                continue
            if capsule.pos.y - C.CAPSULE_H / 2 > C.PLAYFIELD_B:
                continue
            surviving.append(capsule)
        self.capsules = surviving

    def _collect(self, kind: PowerUpKind, events: list[Event]) -> None:
        events.append(PowerUpCollected(kind=kind))

        opposite = OPPOSITE.get(kind)
        if opposite is not None and opposite in self.timers:
            del self.timers[opposite]
            events.append(PowerUpExpired(kind=opposite))
            self._sync_after_timer_change()
            return  # cancellation consumes the capsule; nothing else applies

        if kind in TIMED_POWERUPS:
            self.timers[kind] = C.POWERUP_DURATION
            self._sync_after_timer_change()
            return

        self._apply_instant(kind, events)

    def _apply_instant(self, kind: PowerUpKind, events: list[Event]) -> None:
        match kind:
            case PowerUpKind.POINTS_1000:
                self._award(1000, events)
            case PowerUpKind.MULTI_BALL:
                self._split_balls()
            case PowerUpKind.EXTRA_LIFE:
                self.lives += 1
                events.append(ExtraLife(lives=self.lives))
            case PowerUpKind.WARP:
                self._complete_level(events)
            case PowerUpKind.SKULL:
                self._kill_lowest_ball(events)

    def _kill_lowest_ball(self, events: list[Event]) -> None:
        """Spec section 5: removes ONE ball, the lowest, never the whole
        multi-ball spread.

        Deliberately does not call _lose_life itself even when this empties
        self.balls: _cull_lost_balls runs later in the same step() and would
        catch the same empty-list condition from outside _move_capsules'
        iteration, where clearing self.capsules mid-loop cannot corrupt the
        `surviving` list being built (Task 12 review, Finding 3)."""
        if not self.balls:
            return
        victim = max(self.balls, key=lambda b: b.pos.y)
        self.balls.remove(victim)
        events.append(BallLost(pos=victim.pos))

    def _tick_timers(self, dt: float, events: list[Event]) -> None:
        if not self.timers:
            return
        expired: list[PowerUpKind] = []
        for kind in list(self.timers):
            self.timers[kind] -= dt
            if self.timers[kind] <= 0.0:
                expired.append(kind)
        for kind in expired:
            del self.timers[kind]
            events.append(PowerUpExpired(kind=kind))
        if expired:
            self._sync_after_timer_change()

    def _sync_after_timer_change(self) -> None:
        """Paddle width and ball speed are derived from the active timers, so
        re-derive them whenever the timer set changes."""
        self.paddle.width = self.paddle_width
        half = self.paddle.width / 2
        self.paddle.center_x = max(C.PLAYFIELD_L + half,
                                   min(C.PLAYFIELD_R - half, self.paddle.center_x))
        speed = self.ball_speed
        for ball in self.balls:
            if not ball.stuck and ball.vel.length() > C.EPSILON:
                ball.vel = ball.vel.with_speed(speed)

    def _split_balls(self) -> None:
        """Each free ball becomes three, fanned out by SPLIT_ANGLE_DEG."""
        spawned: list[Ball] = []
        for ball in self.balls:
            if ball.stuck:
                continue
            for angle_deg in (-C.SPLIT_ANGLE_DEG, C.SPLIT_ANGLE_DEG):
                theta = math.radians(angle_deg)
                cos_t, sin_t = math.cos(theta), math.sin(theta)
                rotated = Vec2(
                    ball.vel.x * cos_t - ball.vel.y * sin_t,
                    ball.vel.x * sin_t + ball.vel.y * cos_t,
                )
                spawned.append(
                    Ball(pos=ball.pos,
                         vel=apply_shallow_angle_guard(
                             rotated.with_speed(self.ball_speed)))
                )
        # MULTI_BALL is uncapped otherwise: 3 -> 9 -> 27 -> 81 balls across
        # repeated pickups, well past what _earliest_hit's per-ball O(bricks)
        # rescan can afford in a 1/120s step. Truncate the fan-out rather
        # than changing how it is built.
        room = C.MAX_BALLS - len(self.balls)
        self.balls.extend(spawned[:max(room, 0)])

    def _fire_laser(self, events: list[Event]) -> None:
        if len(self.lasers) >= C.LASER_MAX_IN_FLIGHT:
            return
        pos = Vec2(self.paddle.center_x, self.paddle.y - C.PADDLE_H)
        self.lasers.append(Laser(pos=pos))
        events.append(LaserFired(pos=pos))

    def _move_lasers(self, dt: float, events: list[Event]) -> None:
        surviving: list[Laser] = []
        for laser in self.lasers:
            laser.pos = laser.pos - Vec2(0.0, C.LASER_SPEED * dt)
            if laser.pos.y + C.LASER_H / 2 < C.PLAYFIELD_T:
                continue
            candidates = [b for b in self.bricks
                          if _boxes_overlap(laser.aabb(), b.aabb())]
            if candidates:
                # Pick the nearest brick, not the first in list order. Today
                # the laser is always consumed in the 26px lower-only band
                # before it can reach the 8px band where two bricks overlap,
                # so the two selections cannot currently disagree -- this is
                # correctness by intent, not a live bug fix. It stays correct
                # if LASER_H, CELL_H or BRICK_H are ever retuned.
                struck = max(candidates, key=lambda b: b.row)
                self._damage_brick(struck, events)
                continue
            surviving.append(laser)
        self.lasers = surviving


def _boxes_overlap(a: tuple[float, float, float, float],
                   b: tuple[float, float, float, float]) -> bool:
    return not (a[2] <= b[0] or a[0] >= b[2] or a[3] <= b[1] or a[1] >= b[3])
