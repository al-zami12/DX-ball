"""Long randomized runs asserting properties that must hold at every step."""

import random

import pytest

from conftest import make_state

from dxball.core import constants as C
from dxball.core.events import GameOver, LevelComplete
from dxball.core.game import InputState, Phase

BUSY = """\
# name: Invariant Field
# speed: 1.3
.RRRRRRRRRRR.
.OSOSOSOSOSO.
.YYYXYYYXYYY.
.GGGGGGGGGGG.
.#B#B#B#B#B#.
.PPPPPPPPPPP.
"""

STEPS = 100_000


@pytest.fixture(scope="module")
def played():
    """Run one long game with randomized input, capturing violations as we go.

    Module-scoped: 100k steps is the expensive part of the suite, and every
    invariant below reads the same run.
    """
    rng = random.Random(1202)
    state = make_state(BUSY, BUSY, rng=rng)
    violations: list[str] = []
    max_score = 0
    best_score = 0
    inputs = InputState(fire=True)
    level_complete_count = 0
    game_over_count = 0

    for i in range(STEPS):
        if i % 17 == 0:
            if state.balls and rng.random() < 0.9:
                target = max(state.balls, key=lambda b: b.pos.y)
                slack = 2.6
                inputs = InputState(
                    left=target.pos.x < state.paddle.center_x - slack,
                    right=target.pos.x > state.paddle.center_x + slack,
                    fire=rng.random() < 0.25,
                )
            else:
                inputs = InputState(
                    left=rng.random() < 0.35,
                    right=rng.random() < 0.35,
                    fire=rng.random() < 0.25,
                )
        events = state.step(C.PHYSICS_DT, inputs)

        for event in events:
            if isinstance(event, LevelComplete):
                level_complete_count += 1
            elif isinstance(event, GameOver):
                game_over_count += 1

        if state.phase is Phase.LEVEL_COMPLETE:
            state.advance_level()
        best_score = max(best_score, state.score)
        if state.phase is Phase.GAME_OVER:
            state = make_state(BUSY, BUSY, rng=rng)
            max_score = 0
            continue

        for ball in state.balls:
            if not (C.PLAYFIELD_L - ball.radius - 1.0
                    <= ball.pos.x
                    <= C.PLAYFIELD_R + ball.radius + 1.0):
                violations.append(f"step {i}: ball escaped sideways at {ball.pos}")
            if ball.pos.y < C.PLAYFIELD_T - ball.radius - 1.0:
                violations.append(f"step {i}: ball escaped upward at {ball.pos}")
            if not ball.stuck:
                speed = ball.vel.length()
                if abs(speed - state.ball_speed) > 1.0:
                    violations.append(
                        f"step {i}: speed drifted to {speed}, "
                        f"expected {state.ball_speed}")
                vertical = abs(ball.vel.y) / max(speed, C.EPSILON)
                if vertical < C.MIN_VERTICAL_FRACTION - 1e-6:
                    violations.append(
                        f"step {i}: ball went shallow, vertical={vertical}")

        if state.score < max_score:
            violations.append(f"step {i}: score fell to {state.score}")
        max_score = max(max_score, state.score)

        left, _, right, _ = state.paddle.aabb()
        if left < C.PLAYFIELD_L - 1e-6 or right > C.PLAYFIELD_R + 1e-6:
            violations.append(f"step {i}: paddle left the playfield")

    return state, violations, level_complete_count, game_over_count, best_score


def test_no_invariant_was_violated(played):
    _, violations, _, _, _ = played
    assert violations[:5] == [], f"{len(violations)} violations"


def test_the_run_actually_played(played):
    """Guards against a vacuous pass — a crashed sim violates nothing.

    Uses best_score (the maximum score seen across ALL restarts, never
    reset) rather than the final state.score, per ruling R2: a restart
    landing near step 100,000 would otherwise leave state.score == 0 and
    fail this assertion on a perfectly healthy core."""
    _, _, _, _, best_score = played
    assert best_score > 0


def test_the_run_reaches_level_complete_and_game_over(played):
    """A weak input policy that never tracks the ball can pass every safety
    invariant while never once exercising level completion -- exactly the
    code path Task 12's two Critical bugs lived in. This guards against a
    silently shallow run the same way test_the_run_actually_played guards
    against a vacuous one."""
    _, _, level_complete_count, game_over_count, _ = played
    assert level_complete_count > 0, "100k steps never once completed a level"
    assert game_over_count > 0, "100k steps never once ended a game"


def test_the_simulation_is_deterministic_under_a_fixed_seed():
    def play(seed):
        state = make_state(BUSY, rng=random.Random(seed))
        rng = random.Random(99)
        for i in range(5_000):
            state.step(C.PHYSICS_DT, InputState(
                left=rng.random() < 0.3,
                right=rng.random() < 0.3,
                fire=i % 40 == 0,
            ))
        return state.score, len(state.bricks), state.lives

    assert play(7) == play(7)


def test_a_long_run_leaves_no_orphaned_capsules_or_lasers(played):
    state, _, _, _, _ = played
    assert len(state.capsules) <= C.CAPSULE_MAX_IN_FLIGHT
    assert len(state.lasers) <= C.LASER_MAX_IN_FLIGHT
