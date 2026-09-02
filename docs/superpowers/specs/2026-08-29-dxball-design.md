# DX-Ball Clone — Design Spec

**Date:** 2026-08-29
**Status:** Approved, pending implementation plan
**Stack:** Python 3.13 · pygame 2.6.1 · pytest 9.1.1 (all present on this machine; no installs required)

## 1. Purpose

A faithful desktop clone of DX-Ball (1996): a paddle at the bottom of a playfield, a ball, a grid of destructible bricks, falling power-up capsules, lives, score, and level progression.

Faithful to the original's *mechanics and feel*, not its assets. There are no art or sound files in this project and none will be added: all visuals are drawn as shapes in code, and all sound is synthesized as waveforms at startup.

## 2. Architecture

### 2.1 The core/shell split

The simulation lives in `dxball/core/` and **never imports pygame**. It exposes one entry point:

```python
GameState.step(dt: float, inputs: InputState) -> list[Event]
```

`step` advances the simulation by exactly `dt` seconds and returns a list of events describing what happened. The core never draws, never plays sound, and never reads the keyboard.

Everything pygame touches lives in `dxball/shell/`. It reads `GameState` to draw a frame, and consumes the returned events to trigger sound and particles.

**Rationale.** The core is testable at thousands of frames per second with no display, no SDL, and no window. Tests are deterministic because they control `dt` directly. Replacing or adding a frontend later does not move game logic.

**Rejected alternatives.**

- *pygame.sprite.Group throughout* — less code, but physics tests would require initializing SDL and creating surfaces, and rendering concerns would leak into collision logic.
- *Single-file monolith* — fastest to a playable build, but adding a power-up or debugging a collision escape becomes disproportionately expensive.

### 2.2 Module layout

```
DX ball/
├── dxball/
│   ├── core/
│   │   ├── vector.py       Vec2: add, scale, reflect, normalize, length
│   │   ├── entities.py     Ball, Paddle, Brick, PowerUp, Laser, Particle
│   │   ├── collision.py    swept circle-vs-AABB, time-of-impact, reflection
│   │   ├── level.py        parse .lvl text files into a brick grid
│   │   ├── powerups.py     effect table, active-timer bookkeeping
│   │   ├── events.py       the event vocabulary the shell consumes
│   │   └── game.py         GameState.step(dt, InputState) -> list[Event]
│   ├── shell/
│   │   ├── renderer.py     draws GameState; bevelled bricks, gradients
│   │   ├── audio.py        numpy-synthesized blips, pings, explosions
│   │   ├── hud.py          score, lives, level, active power-up icons
│   │   └── screens.py      title, level-complete, game-over, pause
│   ├── levels/             *.lvl plain-text level files (12 shipped)
│   └── app.py              main loop: fixed timestep, input, wiring
├── tests/                  pytest; mirrors core/ file-for-file
├── docs/superpowers/specs/
├── pyproject.toml
└── README.md
```

### 2.3 Event vocabulary

`step` returns instances of: `BrickHit`, `BrickDestroyed`, `PaddleBounce`, `WallBounce`, `PowerUpSpawned`, `PowerUpCollected`, `PowerUpExpired`, `LaserFired`, `BallLost`, `LifeLost`, `ExtraLife`, `LevelComplete`, `GameOver`.

Each carries the data the shell needs (position, brick colour, points awarded) and nothing more. The core does not know that `BrickDestroyed` means "play a pock and emit twelve particles".

## 3. Simulation rules

### 3.0 Dimensions and constants

Concrete starting values. Tunable, but the implementation reads them from one
`core/constants.py` rather than scattering literals.

| Quantity | Value |
|----------|-------|
| Window | 800 × 900 px |
| Playfield (inside walls) | 780 × 900, side walls 10 px |
| HUD band (top) | 60 px |
| Brick cell | 60 × 26 px (brick drawn 56 × 22, 2 px gap) |
| Brick field origin | x = 10, y = 100 |
| Grid | 13 columns × up to 18 rows |
| Paddle | 96 × 14 px normal; 150 expanded; 60 shrunk |
| Paddle speed | 620 px/s |
| Paddle rest line | y = 860 |
| Ball radius | 7 px |
| Ball base speed | 420 px/s |
| Ball speed modifiers | Slow ×0.70, Fast ×1.55 |
| Level speed multiplier | 1.0 → 1.5 across the 12 levels |
| Capsule | 34 × 16 px, falling at 170 px/s |
| Laser bolt | 4 × 12 px, 700 px/s upward |

### 3.1 Fixed timestep

The main loop accumulates real elapsed time and consumes it in fixed **1/120 s** steps. Rendering happens once per display refresh and interpolates between the two most recent states.

Ball speed is therefore identical on a 60 Hz laptop and a 144 Hz desktop, and physics tests are fully deterministic because the step size is a constant the test controls.

To avoid a death spiral if a frame stalls (window drag, GC pause), the accumulator is capped at 0.25 s per frame; excess time is discarded.

### 3.2 Continuous (swept) collision

Ball movement is resolved by solving for the earliest time-of-impact along the movement segment, advancing exactly to that point, reflecting, and continuing with the remaining time. Up to 4 impacts are resolved per step; if a 5th would occur, the remaining time is consumed as straight-line movement with no further collision tests that step.

**Rationale.** At the constants above, a Fast Ball on level 12 travels
420 × 1.5 × 1.55 ≈ 975 px/s, or ~8 px per 1/120 s step, against 22 px bricks —
so brick-body tunneling is *not* reachable at the shipped physics rate, and
swept collision is not being bought to fix that.

What it is bought for:

1. **Correct ordering.** A single step can cross two bricks. Overlap testing
   resolves them in list order, which is arbitrary; swept resolution picks the
   one actually hit first, so the reflection direction is right.
2. **Exact contact point.** The paddle-relative bounce in §3.3 maps impact
   position to outgoing angle. An overlap test reports the position *after*
   penetration, skewing the angle by however far the ball sank in.
3. **The paddle is thin.** At 14 px against ~8 px steps, an overlap test has a
   narrow margin and the paddle moves too, closing it further.
4. **Endless mode has no speed ceiling.** Speed rises 10% per cycle
   indefinitely (§6). Discrete collision would force an arbitrary speed cap to
   stay correct; swept collision decouples maximum ball speed from the physics
   rate entirely, so the escalation needs no cap.

### 3.3 Paddle-relative bounce

The horizontal offset of the impact point from the paddle centre, normalized to [-1, 1], maps to an outgoing angle of up to 60 degrees off vertical. Centre hits travel near-vertically; edge hits kick out sharply. Speed is preserved.

**Rationale.** Mirror reflection is what makes bad Breakout clones unplayable — the ball locks into a shallow angle the player cannot influence. Paddle-relative bounce is the mechanic that gives the player steering, and it is most of what makes the original feel good.

### 3.4 Shallow-angle guard

After any bounce, if the absolute vertical velocity component falls below 15% of total speed, it is clamped to that floor and the vector is re-normalized so total speed is unchanged.

**Rationale.** Reflections are lossless, so without this the ball can settle into a near-horizontal path and ping between the side walls indefinitely, producing a stalled game the player cannot recover from.

## 4. Level format

Plain-text `.lvl` files, one per level, editable without touching code.

```
# name: Opening Salvo
# speed: 1.0
.............
..RRRRRRRRR..
..OOOOOOOOO..
..YYYYYYYYY..
..GGGGGGGGG..
.............
```

Grid is **13 columns wide, up to 18 rows**.

| Char | Brick | Hits | Points |
|------|-------|------|--------|
| `.` | empty | — | — |
| `R` | red | 1 | 100 |
| `O` | orange | 1 | 90 |
| `Y` | yellow | 1 | 80 |
| `G` | green | 1 | 70 |
| `B` | blue | 1 | 60 |
| `P` | purple | 1 | 50 |
| `S` | silver | 2 (3 from level 8 onward) | 150 |
| `X` | explosive — destroys the 8 surrounding bricks | 1 | 200 |
| `#` | gold, indestructible | infinite | 0 |

Header keys: `name` (string, required), `speed` (float multiplier on base ball velocity, required).

**Parsing is strict.** Unknown character, ragged row widths, row count over 18, missing or malformed header, or a level containing zero destructible bricks all raise `LevelParseError` naming the file and line number.

**Rationale.** An unclearable level is a defect that should surface at load time, not after minutes of play.

**Explosive brick resolution.** A detonating `X` applies one hit to each of the
8 surrounding cells:

- Single-hit coloured bricks are destroyed and award their normal points.
- Silver bricks take **one** hit from a blast; they are not destroyed outright
  unless already at 1 remaining hit.
- Gold `#` is unaffected — blasts never destroy indestructible bricks.
- Another `X` in range detonates in turn. Chains resolve breadth-first, each
  brick detonating **at most once per chain**, which terminates cyclic layouts.
- All points from a chain credit to the shot that started it. The chain emits
  one `BrickDestroyed` event per brick so the shell can stagger the particle
  bursts.

12 hand-designed levels ship. Difficulty ramps via `speed` independently of layout, so pacing can be tuned without redrawing levels.

## 5. Power-ups

A destroyed brick drops a capsule with probability **0.22**, capped at **3 capsules in flight** at once. Capsules fall at constant velocity and are collected by paddle contact; uncollected capsules leave play at the bottom.

**Beneficial:** Expand Paddle · Multi-Ball (splits each ball into 3) · Catch (ball sticks to paddle, released with Space) · Laser (Space fires, 2 shots in flight max) · Slow Ball · Power Ball (passes through bricks without deflecting) · Extra Life · 1000 Points · Warp (immediately completes the level)

**Detrimental:** Shrink Paddle · Fast Ball · Skull

**Skull, precisely.** It removes exactly **one** ball from play — the lowest on
screen — emitting `BallLost`. If that was the last ball, the normal life-loss
path in §6 runs. It never clears a whole Multi-Ball spread at once, so catching
one during Multi-Ball is a setback rather than an instant death.

Weighted so beneficial capsules dominate; detrimental ones are visually distinct and exist to make capsule collection a decision rather than a reflex.

**Duration:** timed effects last **15 s**. `Extra Life`, `1000 Points`, `Warp`, `Skull` and `Multi-Ball` are instantaneous.

**Stacking rules:**

- The same power-up collected again **refreshes** its timer; the effect does not double.
- An opposing power-up **cancels** the active one and applies nothing further — Expand while shrunk returns the paddle to normal size.
- Opposing pairs: Expand/Shrink, Slow/Fast.

**Rationale.** Without refresh-not-stack and explicit cancellation, paddle size and ball speed accumulate into unbounded modifier stacks and the logic degrades into special cases within about three power-ups.

## 6. Lives, scoring, flow

- **Lives:** start at 3. A life is lost only when the *last* ball in play is lost — during Multi-Ball, losing one of several balls costs nothing. Losing a life resets the paddle to normal size, clears all timed power-ups, and re-serves the ball attached to the paddle.
- **Serving.** A new ball starts stuck to the paddle centre and moves with it. `Space` launches it upward at 60° off vertical (matching the paddle-bounce convention), angled toward the side the paddle was last travelling (straight up if stationary). The same mechanic backs the Catch power-up. There is no serve timer — the ball waits indefinitely.
- **Extra life** at every 25,000 points.
- **Level bonus:** 1,000 on completion, plus 500 per remaining life.
- **Flow:** Title → Play → Level Complete → next level. `Esc` pauses. Losing the last life ends the game and shows the final score.
- **Endless mode:** after level 12, levels recycle with `speed` increased by 10% per cycle.

## 7. Presentation

**Visuals, drawn in code.** Bricks are rounded rectangles with a lighter top-left bevel and darker bottom-right bevel over a vertical gradient, matching the original's chunky moulded look. The paddle is a three-segment capsule that recolours by active power-up. The ball is a radial-gradient circle with a short motion trail. Particle bursts on brick destruction. No image files.

**Audio, synthesized at startup** with numpy into `pygame.sndarray` buffers: short square-wave blips for brick hits pitched by brick colour, a softer sine ping for paddle bounces, filtered-noise bursts for explosions, a rising arpeggio for power-up collection, a falling tone for life loss. No sound files.

## 8. Testing

pytest, mirroring `core/` file-for-file. All core tests run headless — no window, no SDL video driver — and complete in under a second.

- **Collision** — tunneling (a ball at 3× maximum speed fired at one brick must destroy it, not pass through); corner impacts; simultaneous two-brick impacts; wall-corner reflection; the 4-impacts-per-step ceiling.
- **Paddle bounce** — angle mapping sampled across the paddle face; the shallow-angle clamp engages at the threshold; speed conserved through bounces.
- **Invariants** — 100,000 steps of randomized play asserting the ball never leaves the playfield, total speed never drifts, and score never decreases.
- **Levels** — every shipped `.lvl` parses and is clearable; each malformed-file case raises `LevelParseError` with file and line in the message; explosive chain resolution including cycles.
- **Power-ups** — expiry at 15 s; refresh-not-stack; opposite-cancellation; Multi-Ball life accounting; capsule cap.
- **Flow** — life loss, game over, level complete, Warp, Skull, the extra-life threshold.

The shell gets a single smoke test: it initializes, draws one frame to an off-screen surface, and exits. Pixel-comparing a renderer costs more to maintain than it catches.

## 9. Out of scope

Persistent high-score file · level editor · multiplayer · gamepad support · mouse control (keyboard only: Left/Right, Space, Esc) · web/pygbag build · packaged .exe distribution.

Each is a clean addition later; none is required for the game to be complete.
