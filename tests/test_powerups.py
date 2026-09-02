import pytest

from conftest import make_state

from dxball.core import constants as C
from dxball.core.entities import Capsule, PowerUpKind
from dxball.core.events import PowerUpCollected, PowerUpExpired, PowerUpSpawned
from dxball.core.game import InputState
from dxball.core.vector import Vec2

HOLD = InputState()
FIRE = InputState(fire=True)


def run(state, steps, inputs=HOLD):
    events = []
    for _ in range(steps):
        events.extend(state.step(C.PHYSICS_DT, inputs))
    return events


def drop(state, kind, above_paddle=True):
    y = C.PADDLE_Y - 60.0 if above_paddle else C.PLAYFIELD_T + 10.0
    capsule = Capsule(pos=Vec2(state.paddle.center_x, y), kind=kind)
    state.capsules.append(capsule)
    return capsule


def test_capsule_falls_at_the_configured_speed(state):
    capsule = drop(state, PowerUpKind.EXPAND, above_paddle=False)
    y0 = capsule.pos.y
    run(state, 30)
    assert capsule.pos.y - y0 == pytest.approx(
        C.CAPSULE_FALL_SPEED * 30 * C.PHYSICS_DT, rel=1e-6)


def test_capsule_caught_by_the_paddle_is_collected(state):
    drop(state, PowerUpKind.EXPAND)
    events = run(state, 60)
    assert any(isinstance(e, PowerUpCollected) and e.kind is PowerUpKind.EXPAND
               for e in events)
    assert state.capsules == []


def test_missed_capsule_leaves_play_without_being_collected(state):
    state.capsules.append(
        Capsule(pos=Vec2(C.PLAYFIELD_L + 20.0, C.PADDLE_Y - 60.0),
                kind=PowerUpKind.EXPAND))
    state.paddle.center_x = C.PLAYFIELD_R - 100.0
    events = run(state, 200)
    assert not any(isinstance(e, PowerUpCollected) for e in events)
    assert state.capsules == []


def test_expand_widens_the_paddle_and_expires(state):
    drop(state, PowerUpKind.EXPAND)
    run(state, 60)
    assert state.paddle.width == pytest.approx(C.PADDLE_W_WIDE)
    events = run(state, int(C.POWERUP_DURATION / C.PHYSICS_DT) + 5)
    assert any(isinstance(e, PowerUpExpired) and e.kind is PowerUpKind.EXPAND
               for e in events)
    assert state.paddle.width == pytest.approx(C.PADDLE_W_NORMAL)


def test_shrink_narrows_the_paddle(state):
    drop(state, PowerUpKind.SHRINK)
    run(state, 60)
    assert state.paddle.width == pytest.approx(C.PADDLE_W_NARROW)


def test_collecting_the_same_powerup_refreshes_rather_than_stacks(state):
    """Collecting a power-up you already hold refreshes its timer rather than
    adding to it. The observable property is a bound, not an exact value: a
    refresh can never exceed one full duration, while stacking would. The
    lower bound catches the opposite failure -- a second collection ignored
    entirely, leaving the timer to decay from the first."""
    drop(state, PowerUpKind.EXPAND)
    run(state, 60)
    half_life = int((C.POWERUP_DURATION / 2) / C.PHYSICS_DT)
    run(state, half_life)
    drop(state, PowerUpKind.EXPAND)
    run(state, 60)
    remaining = state.timers[PowerUpKind.EXPAND]
    assert remaining <= C.POWERUP_DURATION, (
        f"timer stacked past one full duration ({remaining:.3f}s) -- collecting "
        f"the same power-up again must refresh, not add"
    )
    assert remaining > C.POWERUP_DURATION * 0.9, (
        f"timer was not refreshed ({remaining:.3f}s) -- it decayed as though "
        f"the second capsule was ignored"
    )
    assert state.paddle.width == pytest.approx(C.PADDLE_W_WIDE)


def test_opposite_powerup_cancels_instead_of_stacking(state):
    drop(state, PowerUpKind.SHRINK)
    run(state, 60)
    assert state.paddle.width == pytest.approx(C.PADDLE_W_NARROW)
    drop(state, PowerUpKind.EXPAND)
    run(state, 60)
    assert state.paddle.width == pytest.approx(C.PADDLE_W_NORMAL)
    assert PowerUpKind.SHRINK not in state.timers
    assert PowerUpKind.EXPAND not in state.timers


def test_slow_and_fast_cancel_each_other(state):
    base = state.ball_speed
    drop(state, PowerUpKind.FAST)
    run(state, 60)
    assert state.ball_speed > base
    drop(state, PowerUpKind.SLOW)
    run(state, 60)
    assert state.ball_speed == pytest.approx(base)


def test_slow_changes_the_speed_of_a_ball_already_in_flight(state):
    state.step(C.PHYSICS_DT, FIRE)
    drop(state, PowerUpKind.SLOW)
    run(state, 60)
    assert state.balls[0].vel.length() == pytest.approx(state.ball_speed)


def test_points_capsule_scores_immediately_and_starts_no_timer(state):
    drop(state, PowerUpKind.POINTS_1000)
    run(state, 60)
    assert state.score == 1000
    assert PowerUpKind.POINTS_1000 not in state.timers


def test_no_more_than_the_cap_can_be_in_flight_at_once(state, rng):
    for _ in range(200):
        state._maybe_drop_capsule(Vec2(400.0, 200.0), [])
    assert len(state.capsules) <= C.CAPSULE_MAX_IN_FLIGHT


def test_capsule_spawn_emits_an_event(state):
    events = []
    for _ in range(200):
        state._maybe_drop_capsule(Vec2(400.0, 200.0), events)
    assert any(isinstance(e, PowerUpSpawned) for e in events)


def test_drop_rate_is_near_the_configured_chance(state):
    """Guards against an inverted comparison silently making every brick
    drop a capsule, or none."""
    drops = 0
    trials = 4000
    for _ in range(trials):
        state.capsules.clear()
        before = len(state.capsules)
        state._maybe_drop_capsule(Vec2(400.0, 200.0), [])
        drops += len(state.capsules) - before
    assert abs(drops / trials - C.CAPSULE_DROP_CHANCE) < 0.03


def test_beneficial_capsules_outnumber_detrimental_ones(state):
    from dxball.core.entities import DETRIMENTAL, POWERUP_WEIGHTS
    good = sum(w for k, w in POWERUP_WEIGHTS.items() if k not in DETRIMENTAL)
    bad = sum(w for k, w in POWERUP_WEIGHTS.items() if k in DETRIMENTAL)
    assert good > bad


def test_every_powerup_kind_is_reachable(state):
    from dxball.core.entities import POWERUP_WEIGHTS
    assert set(POWERUP_WEIGHTS) == set(PowerUpKind)
    assert all(w > 0 for w in POWERUP_WEIGHTS.values())
