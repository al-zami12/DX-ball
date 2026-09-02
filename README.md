# DX Ball

A faithful clone of DX-Ball (1996) in Python. Paddle, ball, bricks, twelve
levels, twelve power-ups — and not a single asset file: every shape is drawn
in code and every sound is synthesized at startup.

## Install

```bash
pip install -e ".[dev]"
```

## Play

```bash
python -m dxball
```

Once installed, the `dxball` console script (defined in `pyproject.toml`'s
`[project.scripts]`) works as an alternative:

```bash
dxball
```

| Key | Action |
|-----|--------|
| Left / Right (or A / D) | Move the paddle |
| Space | Launch the ball; fire when the laser is armed |
| Esc | Pause |
| M | Mute |

There is no dedicated quit key: Esc pauses, and the window's close button
exits.

## Design

The simulation in `dxball/core/` never imports pygame. It exposes one entry
point — `GameState.step(dt, inputs) -> list[Event]` — which advances the game
and reports what happened. `dxball/shell/` reads that state to draw and
consumes those events to make sound. A test enforces the split.

Consequences worth knowing:

- The collision and motion suites run in about a second; the full suite,
  including the 100k-step invariant soak, takes roughly 25s. All of it runs
  headless, with no window and no audio device.
- Physics runs on a fixed 1/120 s timestep, so the game plays identically on a
  60 Hz laptop and a 144 Hz desktop.
- Ball-versus-brick collision is swept rather than overlap-tested, so hits
  resolve in the order they actually occur and the endless mode's rising ball
  speed needs no arbitrary cap.

Full rationale: `docs/superpowers/specs/2026-08-29-dxball-design.md`.

## Levels

Plain text in `dxball/levels/`, editable in any editor:

```
# name: Opening Salvo
# speed: 1.0
.............
..RRRRRRRRR..
```

`R O Y G B P` are coloured bricks, `S` silver (two hits, three from level 8),
`X` explosive, `#` indestructible gold, `.` empty. Rows are exactly 13
characters. Parsing is strict — a ragged row, an unknown character, or a level
with no destructible bricks fails at load with the file and line number.

## Tests

```bash
python -m pytest
```
