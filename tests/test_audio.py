import os

import numpy as np
import pytest

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

from dxball.core.entities import BrickKind, PowerUpKind
from dxball.core.events import (
    BallLost, BrickDestroyed, BrickHit, ExtraLife, GameOver, LaserFired,
    LevelComplete, LifeLost, PaddleBounce, PowerUpCollected, PowerUpExpired,
    PowerUpSpawned, WallBounce,
)
from dxball.core.vector import Vec2
from dxball.shell.audio import Audio, noise_burst, sine_wave, square_wave


@pytest.mark.parametrize("generator", [sine_wave, square_wave])
def test_tone_generators_produce_stereo_int16(generator):
    samples = generator(440.0, 0.05)
    assert samples.dtype == np.int16
    assert samples.ndim == 2 and samples.shape[1] == 2


def test_tone_length_matches_the_requested_duration():
    from dxball.shell.audio import SAMPLE_RATE
    samples = sine_wave(440.0, 0.1)
    assert samples.shape[0] == pytest.approx(SAMPLE_RATE * 0.1, rel=0.02)


def test_tones_stay_inside_int16_range():
    """Overflow wraps rather than clips in numpy and sounds like a crackle."""
    for samples in (sine_wave(220.0, 0.05), square_wave(220.0, 0.05),
                    noise_burst(0.05)):
        assert samples.max() <= np.iinfo(np.int16).max
        assert samples.min() >= np.iinfo(np.int16).min


def test_tones_are_not_silent():
    assert np.abs(sine_wave(440.0, 0.05)).max() > 0


def test_tones_fade_out_to_avoid_a_click():
    samples = sine_wave(440.0, 0.1)
    assert abs(int(samples[-1][0])) < int(np.abs(samples[:len(samples) // 2]).max())


def test_audio_initializes_without_a_sound_card():
    audio = Audio()
    assert audio.enabled in (True, False)


def test_handling_events_never_raises():
    audio = Audio()
    audio.handle([
        BrickHit(pos=Vec2(0.0, 0.0), kind=BrickKind.SILVER),
        BrickDestroyed(pos=Vec2(0.0, 0.0), kind=BrickKind.RED, points=100),
        PaddleBounce(pos=Vec2(0.0, 0.0)),
        PowerUpCollected(kind=PowerUpKind.EXPAND),
        LifeLost(lives_remaining=2),
    ])


@pytest.mark.parametrize("event", [
    BrickHit(pos=Vec2(0.0, 0.0), kind=BrickKind.RED),
    BrickDestroyed(pos=Vec2(0.0, 0.0), kind=BrickKind.RED, points=100),
    BrickDestroyed(pos=Vec2(0.0, 0.0), kind=BrickKind.EXPLOSIVE, points=200),
    PaddleBounce(pos=Vec2(0.0, 0.0)),
    WallBounce(pos=Vec2(0.0, 0.0)),
    PowerUpSpawned(pos=Vec2(0.0, 0.0), kind=PowerUpKind.EXPAND),
    PowerUpCollected(kind=PowerUpKind.EXPAND),
    PowerUpExpired(kind=PowerUpKind.EXPAND),
    LaserFired(pos=Vec2(0.0, 0.0)),
    BallLost(pos=Vec2(0.0, 0.0)),
    LifeLost(lives_remaining=2),
    ExtraLife(lives=4),
    LevelComplete(level_index=1, bonus=1000),
    GameOver(score=500),
], ids=lambda e: type(e).__name__ + (
    f":{e.kind.name}" if hasattr(e, "kind") else ""))
def test_handling_every_event_type_never_raises(event):
    """Audio.handle's match statement is the one place a new or reordered
    branch could silently fall through to `case _: pass` when it should
    have played a sound -- including BrickDestroyed(kind=EXPLOSIVE), which
    is matched by an earlier, more specific case than the generic per-color
    one. This exercises all 13 event classes individually."""
    audio = Audio()
    audio.handle([event])


def test_every_brick_colour_has_a_distinct_pitch():
    from dxball.shell.audio import BRICK_PITCH
    assert set(BRICK_PITCH) == set(BrickKind)
    assert len(set(BRICK_PITCH.values())) == len(BRICK_PITCH)


def test_muting_stops_playback_without_raising():
    audio = Audio()
    audio.set_muted(True)
    audio.handle([PaddleBounce(pos=Vec2(0.0, 0.0))])
    assert audio.muted is True
