from conftest import make_state

from dxball.core import constants as C
from dxball.core.entities import BRICK_POINTS, BrickKind
from dxball.core.events import BrickDestroyed, BrickHit
from dxball.core.game import InputState
from dxball.core.vector import Vec2

FIRE = InputState(fire=True)
HOLD = InputState()

ONE_RED = "# name: T\n# speed: 1.0\n......R......\n"
SILVER = "# name: T\n# speed: 1.0\n......S......\n"
GOLD = "# name: T\n# speed: 1.0\n#####GX######\n"
BLAST_ROW = "# name: T\n# speed: 1.0\n.....RXR.....\n"
CHAIN = "# name: T\n# speed: 1.0\n.....XXX.....\n.....RRR.....\n"
BLAST_INTO_SILVER = "# name: T\n# speed: 1.0\n.....SXS.....\n"
BLAST_INTO_GOLD = "# name: T\n# speed: 1.0\n.....#X#.....\n"


def aim_at(state, brick, from_below=True):
    """Park a launched ball directly under a brick, moving into it."""
    state.step(C.PHYSICS_DT, FIRE)
    ball = state.balls[0]
    left, top, right, bottom = brick.aabb()
    cx = (left + right) / 2
    if from_below:
        ball.pos = Vec2(cx, bottom + ball.radius + 3.0)
        ball.vel = Vec2(0.0, -state.ball_speed)
    else:
        ball.pos = Vec2(cx, top - ball.radius - 3.0)
        ball.vel = Vec2(0.0, state.ball_speed)
    return ball


def run(state, steps=30, inputs=HOLD):
    events = []
    for _ in range(steps):
        events.extend(state.step(C.PHYSICS_DT, inputs))
    return events


def test_hitting_a_single_hit_brick_destroys_it_and_scores():
    state = make_state(ONE_RED)
    brick = state.bricks[0]
    aim_at(state, brick)
    events = run(state)
    # Sum the destroy events rather than state.score: once a level is cleared
    # the flow layer adds a level-clear bonus, which is not what this test
    # measures.
    destroyed = [e for e in events if isinstance(e, BrickDestroyed)]
    assert destroyed
    assert state.bricks == []
    assert sum(e.points for e in destroyed) == BRICK_POINTS[BrickKind.RED]


def test_ball_reflects_off_a_brick():
    state = make_state(ONE_RED)
    aim_at(state, state.bricks[0])
    run(state)
    assert state.balls[0].vel.y > 0.0


def test_silver_takes_two_hits_and_reports_a_hit_then_a_destroy():
    state = make_state(SILVER)
    brick = state.bricks[0]
    assert brick.hits_left == C.SILVER_HITS
    ball = aim_at(state, brick)
    first = run(state, 10)
    assert any(isinstance(e, BrickHit) for e in first)
    assert not any(isinstance(e, BrickDestroyed) for e in first)
    assert state.bricks[0].hits_left == C.SILVER_HITS - 1
    ball.pos = Vec2(ball.pos.x, brick.aabb()[3] + ball.radius + 3.0)
    ball.vel = Vec2(0.0, -state.ball_speed)
    second = run(state, 10)
    assert any(isinstance(e, BrickDestroyed) for e in second)


def test_gold_is_never_destroyed_and_scores_nothing():
    state = make_state(GOLD)
    gold = next(b for b in state.bricks if b.kind is BrickKind.GOLD)
    aim_at(state, gold)
    events = run(state)
    assert gold in state.bricks
    assert not any(isinstance(e, BrickDestroyed) and e.kind is BrickKind.GOLD
                   for e in events)
    assert state.score == 0


def test_explosive_takes_out_its_neighbours():
    state = make_state(BLAST_ROW)
    bomb = next(b for b in state.bricks if b.kind is BrickKind.EXPLOSIVE)
    aim_at(state, bomb)
    run(state)
    assert state.bricks == []


def test_explosion_awards_points_for_every_brick_it_removes():
    state = make_state(BLAST_ROW)
    aim_at(state, next(b for b in state.bricks
                       if b.kind is BrickKind.EXPLOSIVE))
    events = run(state)
    # Sum the destroy events rather than state.score: once a level is cleared
    # the flow layer adds a level-clear bonus, which is not what this test
    # measures.
    destroyed = [e for e in events if isinstance(e, BrickDestroyed)]
    expected = BRICK_POINTS[BrickKind.EXPLOSIVE] + 2 * BRICK_POINTS[BrickKind.RED]
    assert sum(e.points for e in destroyed) == expected


def test_explosion_emits_one_event_per_brick():
    state = make_state(BLAST_ROW)
    aim_at(state, next(b for b in state.bricks
                       if b.kind is BrickKind.EXPLOSIVE))
    events = run(state)
    destroyed = [e for e in events if isinstance(e, BrickDestroyed)]
    assert len(destroyed) == 3


def test_explosions_chain_through_adjacent_bombs():
    state = make_state(CHAIN)
    bomb = next(b for b in state.bricks
                if b.kind is BrickKind.EXPLOSIVE and b.col == 5)
    aim_at(state, bomb, from_below=False)
    run(state)
    assert state.bricks == []


def test_a_blast_takes_only_one_hit_off_silver():
    state = make_state(BLAST_INTO_SILVER)
    bomb = next(b for b in state.bricks if b.kind is BrickKind.EXPLOSIVE)
    aim_at(state, bomb)
    run(state)
    silvers = [b for b in state.bricks if b.kind is BrickKind.SILVER]
    assert len(silvers) == 2
    assert all(b.hits_left == C.SILVER_HITS - 1 for b in silvers)


def test_a_blast_never_removes_gold():
    state = make_state(BLAST_INTO_GOLD)
    bomb = next(b for b in state.bricks if b.kind is BrickKind.EXPLOSIVE)
    aim_at(state, bomb)
    run(state)
    assert len(state.bricks) == 2
    assert all(b.kind is BrickKind.GOLD for b in state.bricks)


def test_chain_terminates_and_does_not_double_count():
    """Each brick detonates at most once, so a dense field of bombs must not
    loop forever or award a brick's points twice."""
    dense = "# name: T\n# speed: 1.0\n" + "\n".join([".XXXXXXXXXXX."] * 3) + "\n"
    state = make_state(dense)
    total_bombs = len(state.bricks)
    aim_at(state, state.bricks[len(state.bricks) // 2], from_below=False)
    events = run(state, 60)
    assert state.bricks == []
    # Sum the destroy events rather than state.score: once a level is cleared
    # the flow layer adds a level-clear bonus, which is not what this test
    # measures.
    destroyed = [e for e in events if isinstance(e, BrickDestroyed)]
    assert sum(e.points for e in destroyed) == total_bombs * BRICK_POINTS[BrickKind.EXPLOSIVE]


def test_destroying_a_brick_adds_its_points_to_the_running_score():
    """The event payload and state.score are separate data. The other tests in
    this file read the event stream so the level-clear bonus cannot pollute
    them, which leaves nothing checking that _award actually credits a
    destroyed brick. This does that.

    The fixture keeps a spare brick at column 0 that the ball never reaches, so
    the level is never completed and no bonus lands in the score."""
    state = make_state('# name: T\n# speed: 1.0\nR.....R......\n')
    target = max(state.bricks, key=lambda b: b.col)
    spare = min(state.bricks, key=lambda b: b.col)

    aim_at(state, target)
    run(state)

    assert target.destroyed, "the aimed-at brick was not destroyed"
    assert spare in state.bricks, "the spare brick must survive, or the level completes"
    assert state.score == BRICK_POINTS[BrickKind.RED]


def test_the_nearer_of_two_bricks_is_the_one_hit():
    """Earliest-wins ordering. Both bricks must be candidates in the SAME
    sweep for there to be an ordering decision at all -- at a normal 3.5 px
    sub-step only the near one is ever in reach, so this queries
    _earliest_hit with a window long enough that both return a Hit. The
    farther brick is deliberately EARLIER in state.bricks, so an
    implementation resolving by list order picks the wrong one."""
    stacked = "# name: T\n# speed: 1.0\n......R......\n......O......\n"
    state = make_state(stacked)
    state.step(C.PHYSICS_DT, FIRE)

    red = next(b for b in state.bricks if b.kind is BrickKind.RED)
    orange = next(b for b in state.bricks if b.kind is BrickKind.ORANGE)
    assert state.bricks.index(red) < state.bricks.index(orange), (
        "fixture assumption: the farther brick must come first in the list"
    )

    ball = state.balls[0]
    left, _, right, bottom = orange.aabb()
    ball.pos = Vec2((left + right) / 2, bottom + ball.radius + 5.0)
    ball.vel = Vec2(0.0, -state.ball_speed)

    hit, handler = state._earliest_hit(ball, 1.0)
    assert hit is not None
    events = []
    handler(ball, hit, events)

    assert any(isinstance(e, BrickDestroyed) and e.kind is BrickKind.ORANGE
               for e in events), "the nearer brick was not the one struck"
    assert not red.destroyed
