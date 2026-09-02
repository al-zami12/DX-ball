"""All game audio, synthesized at startup. No sound files exist in this repo."""

from __future__ import annotations

from collections.abc import Iterable

import numpy as np
import pygame

from dxball.core.entities import BrickKind, PowerUpKind
from dxball.core.events import (
    BrickDestroyed, BrickHit, Event, ExtraLife, GameOver, LaserFired,
    LevelComplete, LifeLost, PaddleBounce, PowerUpCollected, WallBounce,
)

SAMPLE_RATE = 44_100
AMPLITUDE = 6_000
FADE_FRACTION = 0.35

BRICK_PITCH: dict[BrickKind, float] = {
    BrickKind.RED: 523.25,
    BrickKind.ORANGE: 493.88,
    BrickKind.YELLOW: 440.00,
    BrickKind.GREEN: 392.00,
    BrickKind.BLUE: 349.23,
    BrickKind.PURPLE: 329.63,
    BrickKind.SILVER: 293.66,
    BrickKind.EXPLOSIVE: 261.63,
    BrickKind.GOLD: 220.00,
}


def _envelope(count: int) -> np.ndarray:
    """Linear fade over the tail. Without it every sound ends in a click."""
    env = np.ones(count, dtype=np.float64)
    fade = max(int(count * FADE_FRACTION), 1)
    env[-fade:] = np.linspace(1.0, 0.0, fade)
    return env


def _stereo(mono: np.ndarray) -> np.ndarray:
    scaled = np.clip(mono * AMPLITUDE, np.iinfo(np.int16).min,
                     np.iinfo(np.int16).max).astype(np.int16)
    return np.ascontiguousarray(np.column_stack((scaled, scaled)))


def _t(duration: float) -> np.ndarray:
    return np.linspace(0.0, duration, int(SAMPLE_RATE * duration), endpoint=False)


def sine_wave(frequency: float, duration: float) -> np.ndarray:
    t = _t(duration)
    return _stereo(np.sin(2.0 * np.pi * frequency * t) * _envelope(len(t)))


def square_wave(frequency: float, duration: float) -> np.ndarray:
    t = _t(duration)
    wave = np.sign(np.sin(2.0 * np.pi * frequency * t)) * 0.6
    return _stereo(wave * _envelope(len(t)))


def noise_burst(duration: float, seed: int = 0) -> np.ndarray:
    rng = np.random.default_rng(seed)
    t = _t(duration)
    noise = rng.uniform(-1.0, 1.0, len(t))
    # One-pole low-pass turns hiss into a thud.
    filtered = np.convolve(noise, np.ones(24) / 24.0, mode="same")
    return _stereo(filtered * _envelope(len(t)))


def arpeggio(frequencies: Iterable[float], step: float) -> np.ndarray:
    parts = [sine_wave(f, step) for f in frequencies]
    return np.concatenate(parts) if parts else sine_wave(440.0, step)


def sweep(start: float, end: float, duration: float) -> np.ndarray:
    t = _t(duration)
    freq = np.linspace(start, end, len(t))
    phase = np.cumsum(2.0 * np.pi * freq / SAMPLE_RATE)
    return _stereo(np.sin(phase) * _envelope(len(t)))


class Audio:
    """Turns core events into sound. Degrades to silence with no sound card."""

    def __init__(self) -> None:
        self.enabled = False
        self.muted = False
        self._sounds: dict[str, pygame.mixer.Sound] = {}
        try:
            pygame.mixer.init(frequency=SAMPLE_RATE, size=-16, channels=2,
                              buffer=512)
            self.enabled = True
        except pygame.error:
            return
        self._build()

    def _build(self) -> None:
        make = pygame.sndarray.make_sound
        for kind, pitch in BRICK_PITCH.items():
            self._sounds[f"brick:{kind.name}"] = make(square_wave(pitch, 0.06))
        self._sounds["hit"] = make(square_wave(180.0, 0.05))
        self._sounds["paddle"] = make(sine_wave(320.0, 0.07))
        self._sounds["wall"] = make(sine_wave(240.0, 0.04))
        self._sounds["explode"] = make(noise_burst(0.22))
        self._sounds["powerup"] = make(arpeggio((523.25, 659.25, 783.99), 0.05))
        self._sounds["laser"] = make(sweep(900.0, 300.0, 0.08))
        self._sounds["life"] = make(sweep(400.0, 90.0, 0.5))
        self._sounds["extra"] = make(arpeggio((523.25, 783.99, 1046.5), 0.07))
        self._sounds["level"] = make(
            arpeggio((392.0, 523.25, 659.25, 783.99), 0.09))
        self._sounds["over"] = make(sweep(300.0, 60.0, 1.0))

    def set_muted(self, muted: bool) -> None:
        self.muted = muted

    def _play(self, key: str) -> None:
        if not self.enabled or self.muted:
            return
        sound = self._sounds.get(key)
        if sound is not None:
            sound.play()

    def handle(self, events: Iterable[Event]) -> None:
        for event in events:
            match event:
                case BrickDestroyed(kind=BrickKind.EXPLOSIVE):
                    self._play("explode")
                case BrickDestroyed(kind=kind):
                    self._play(f"brick:{kind.name}")
                case BrickHit():
                    self._play("hit")
                case PaddleBounce():
                    self._play("paddle")
                case WallBounce():
                    self._play("wall")
                case PowerUpCollected():
                    self._play("powerup")
                case LaserFired():
                    self._play("laser")
                case LifeLost():
                    self._play("life")
                case ExtraLife():
                    self._play("extra")
                case LevelComplete():
                    self._play("level")
                case GameOver():
                    self._play("over")
                case _:
                    pass
