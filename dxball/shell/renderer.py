"""Draws the playfield. Every shape is computed; nothing is loaded."""

from __future__ import annotations

import random
from collections.abc import Iterable
from dataclasses import dataclass

import pygame

from dxball.core import constants as C
from dxball.core.entities import Ball, Brick, BrickKind, PowerUpKind
from dxball.core.events import BrickDestroyed, Event
from dxball.core.game import GameState
from dxball.core.vector import Vec2

BACKGROUND = (12, 14, 28)
WALL = (52, 58, 92)
PADDLE_BASE = (208, 214, 236)
PADDLE_LASER = (240, 138, 116)
PADDLE_CATCH = (140, 220, 190)
BALL_CORE = (255, 255, 255)
BALL_POWER = (255, 176, 92)

BRICK_COLORS: dict[BrickKind, tuple[int, int, int]] = {
    BrickKind.RED: (214, 74, 74),
    BrickKind.ORANGE: (222, 132, 60),
    BrickKind.YELLOW: (222, 200, 78),
    BrickKind.GREEN: (96, 190, 104),
    BrickKind.BLUE: (78, 142, 220),
    BrickKind.PURPLE: (156, 104, 208),
    BrickKind.SILVER: (176, 182, 196),
    BrickKind.EXPLOSIVE: (238, 96, 132),
    BrickKind.GOLD: (198, 162, 74),
}

CAPSULE_COLORS: dict[PowerUpKind, tuple[int, int, int]] = {
    PowerUpKind.EXPAND: (96, 200, 120),
    PowerUpKind.MULTI_BALL: (96, 176, 232),
    PowerUpKind.CATCH: (120, 220, 190),
    PowerUpKind.LASER: (232, 120, 96),
    PowerUpKind.SLOW: (140, 160, 232),
    PowerUpKind.POWER_BALL: (240, 176, 88),
    PowerUpKind.EXTRA_LIFE: (232, 108, 156),
    PowerUpKind.POINTS_1000: (226, 208, 96),
    PowerUpKind.WARP: (168, 128, 240),
    PowerUpKind.SHRINK: (150, 96, 96),
    PowerUpKind.FAST: (200, 88, 72),
    PowerUpKind.SKULL: (96, 96, 108),
}

CAPSULE_LABEL: dict[PowerUpKind, str] = {
    PowerUpKind.EXPAND: "E", PowerUpKind.MULTI_BALL: "M",
    PowerUpKind.CATCH: "C", PowerUpKind.LASER: "L",
    PowerUpKind.SLOW: "S", PowerUpKind.POWER_BALL: "P",
    PowerUpKind.EXTRA_LIFE: "1UP", PowerUpKind.POINTS_1000: "$",
    PowerUpKind.WARP: "W", PowerUpKind.SHRINK: "s",
    PowerUpKind.FAST: "F", PowerUpKind.SKULL: "X",
}

PARTICLE_LIFETIME = 0.55
PARTICLES_PER_BRICK = 12


def _shade(colour: tuple[int, int, int], factor: float) -> tuple[int, int, int]:
    return tuple(max(0, min(255, int(c * factor))) for c in colour)  # type: ignore[return-value]


@dataclass(slots=True)
class Particle:
    pos: Vec2
    vel: Vec2
    life: float
    colour: tuple[int, int, int]


class Renderer:
    def __init__(self, surface: pygame.Surface) -> None:
        self.surface = surface
        self.particles: list[Particle] = []
        self.font = pygame.font.Font(None, 18)
        self._rng = random.Random(4242)

    # --- particles --------------------------------------------------------

    def add_particles(self, events: Iterable[Event]) -> None:
        for event in events:
            if not isinstance(event, BrickDestroyed):
                continue
            colour = BRICK_COLORS[event.kind]
            for _ in range(PARTICLES_PER_BRICK):
                angle = self._rng.uniform(0.0, 6.283185)
                speed = self._rng.uniform(60.0, 260.0)
                self.particles.append(Particle(
                    pos=event.pos,
                    vel=Vec2(speed * pygame.math.Vector2(1, 0).rotate_rad(angle).x,
                             speed * pygame.math.Vector2(1, 0).rotate_rad(angle).y),
                    life=PARTICLE_LIFETIME,
                    colour=colour,
                ))

    def update_particles(self, dt: float) -> None:
        alive: list[Particle] = []
        for p in self.particles:
            p.life -= dt
            if p.life <= 0.0:
                continue
            p.vel = p.vel + Vec2(0.0, 520.0 * dt)
            p.pos = p.pos + p.vel * dt
            alive.append(p)
        self.particles = alive

    # --- drawing ----------------------------------------------------------

    def draw(self, state: GameState, alpha: float) -> None:
        # alpha is the render-interpolation fraction (0.0-1.0) between the
        # two most recent physics steps. Reserved for future interpolation
        # of Ball/Paddle positions; not yet consumed anywhere below -- this
        # is intentional, not a bug.
        self.surface.fill(BACKGROUND)
        self._draw_walls()
        for brick in state.bricks:
            self._draw_brick(brick)
        for capsule in state.capsules:
            self._draw_capsule(capsule)
        for laser in state.lasers:
            pygame.draw.rect(self.surface, (255, 200, 120),
                             pygame.Rect(laser.aabb()[0], laser.aabb()[1],
                                         C.LASER_W, C.LASER_H))
        self._draw_paddle(state)
        for ball in state.balls:
            self._draw_ball(ball, state)
        self._draw_particles()

    def _draw_walls(self) -> None:
        pygame.draw.rect(self.surface, WALL,
                         pygame.Rect(0, C.PLAYFIELD_T,
                                     C.WALL_THICKNESS, C.WINDOW_H))
        pygame.draw.rect(self.surface, WALL,
                         pygame.Rect(C.PLAYFIELD_R, C.PLAYFIELD_T,
                                     C.WALL_THICKNESS, C.WINDOW_H))
        pygame.draw.rect(self.surface, WALL,
                         pygame.Rect(0, C.PLAYFIELD_T - 4, C.WINDOW_W, 4))

    def _draw_brick(self, brick: Brick) -> None:
        left, top, _, _ = brick.aabb()
        rect = pygame.Rect(int(left), int(top), C.BRICK_W, C.BRICK_H)
        base = BRICK_COLORS[brick.kind]
        if brick.kind is BrickKind.SILVER and brick.hits_left > 1:
            base = _shade(base, 0.75)
        # Vertical gradient: two bands read as moulded at this size.
        pygame.draw.rect(self.surface, _shade(base, 1.12),
                         pygame.Rect(rect.left, rect.top,
                                     rect.width, rect.height // 2))
        pygame.draw.rect(self.surface, _shade(base, 0.88),
                         pygame.Rect(rect.left, rect.top + rect.height // 2,
                                     rect.width, rect.height - rect.height // 2))
        pygame.draw.line(self.surface, _shade(base, 1.45),
                         rect.topleft, (rect.right - 1, rect.top))
        pygame.draw.line(self.surface, _shade(base, 1.45),
                         rect.topleft, (rect.left, rect.bottom - 1))
        pygame.draw.line(self.surface, _shade(base, 0.55),
                         (rect.left, rect.bottom - 1),
                         (rect.right - 1, rect.bottom - 1))
        pygame.draw.line(self.surface, _shade(base, 0.55),
                         (rect.right - 1, rect.top),
                         (rect.right - 1, rect.bottom - 1))

    def _draw_paddle(self, state: GameState) -> None:
        left, top, right, bottom = state.paddle.aabb()
        colour = PADDLE_BASE
        if PowerUpKind.LASER in state.timers:
            colour = PADDLE_LASER
        elif PowerUpKind.CATCH in state.timers:
            colour = PADDLE_CATCH
        rect = pygame.Rect(int(left), int(top),
                           int(right - left), int(bottom - top))
        pygame.draw.rect(self.surface, _shade(colour, 0.7), rect,
                         border_radius=C.PADDLE_H // 2)
        pygame.draw.rect(self.surface, colour, rect.inflate(-4, -4),
                         border_radius=C.PADDLE_H // 2)
        if PowerUpKind.LASER in state.timers:
            for x in (rect.left + 5, rect.right - 8):
                pygame.draw.rect(self.surface, (255, 220, 180),
                                 pygame.Rect(x, rect.top - 5, 3, 6))

    def _draw_ball(self, ball: Ball, state: GameState) -> None:
        colour = (BALL_POWER if PowerUpKind.POWER_BALL in state.timers
                  else BALL_CORE)
        centre = (int(ball.pos.x), int(ball.pos.y))
        pygame.draw.circle(self.surface, _shade(colour, 0.45), centre,
                           int(ball.radius) + 2)
        pygame.draw.circle(self.surface, colour, centre, int(ball.radius))

    def _draw_capsule(self, capsule) -> None:
        left, top, _, _ = capsule.aabb()
        rect = pygame.Rect(int(left), int(top), C.CAPSULE_W, C.CAPSULE_H)
        colour = CAPSULE_COLORS[capsule.kind]
        pygame.draw.rect(self.surface, _shade(colour, 0.6), rect,
                         border_radius=C.CAPSULE_H // 2)
        pygame.draw.rect(self.surface, colour, rect.inflate(-3, -3),
                         border_radius=C.CAPSULE_H // 2)
        label = self.font.render(CAPSULE_LABEL[capsule.kind], True, (18, 18, 24))
        self.surface.blit(label, label.get_rect(center=rect.center))

    def _draw_particles(self) -> None:
        for p in self.particles:
            fade = max(0.0, p.life / PARTICLE_LIFETIME)
            pygame.draw.rect(self.surface, _shade(p.colour, 0.4 + fade * 0.6),
                             pygame.Rect(int(p.pos.x), int(p.pos.y), 3, 3))
