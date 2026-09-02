"""Full-screen overlays: title, pause, level complete, game over."""

from __future__ import annotations

import pygame

from dxball.core import constants as C
from dxball.core.game import GameState

TEXT = (232, 236, 248)
DIM = (150, 158, 186)
ACCENT = (240, 196, 96)


def _overlay(surface: pygame.Surface, alpha: int = 190) -> None:
    veil = pygame.Surface((C.WINDOW_W, C.WINDOW_H), pygame.SRCALPHA)
    veil.fill((6, 7, 16, alpha))
    surface.blit(veil, (0, 0))


def _centered(surface: pygame.Surface, lines: list[tuple[str, pygame.font.Font,
                                                         tuple[int, int, int]]],
              start_y: int) -> None:
    y = start_y
    for text, font, colour in lines:
        rendered = font.render(text, True, colour)
        surface.blit(rendered,
                     rendered.get_rect(center=(C.WINDOW_W // 2, y)))
        y += rendered.get_height() + 14


def draw_title(surface: pygame.Surface, state: GameState,
               font: pygame.font.Font, big_font: pygame.font.Font) -> None:
    _overlay(surface, 210)
    _centered(surface, [
        ("DX BALL", big_font, ACCENT),
        ("Left / Right to move", font, TEXT),
        ("Space to launch, and to fire when armed", font, TEXT),
        ("Esc to pause, M to mute", font, DIM),
        ("Press Space to start", font, ACCENT),
    ], C.WINDOW_H // 2 - 120)


def draw_level_complete(surface: pygame.Surface, state: GameState,
                        font: pygame.font.Font,
                        big_font: pygame.font.Font) -> None:
    _overlay(surface)
    _centered(surface, [
        (f"LEVEL {state.level_number} CLEARED", big_font, ACCENT),
        (f"Score {state.score:,}", font, TEXT),
        (f"Balls remaining: {state.lives}", font, DIM),
        ("Press Space to continue", font, ACCENT),
    ], C.WINDOW_H // 2 - 90)


def draw_game_over(surface: pygame.Surface, state: GameState,
                   font: pygame.font.Font,
                   big_font: pygame.font.Font) -> None:
    _overlay(surface, 215)
    _centered(surface, [
        ("GAME OVER", big_font, (232, 108, 108)),
        (f"Final score {state.score:,}", font, TEXT),
        (f"Reached level {state.level_number}", font, DIM),
        ("Press Space to play again", font, ACCENT),
    ], C.WINDOW_H // 2 - 90)


def draw_pause(surface: pygame.Surface, state: GameState,
               font: pygame.font.Font, big_font: pygame.font.Font) -> None:
    _overlay(surface, 160)
    _centered(surface, [
        ("PAUSED", big_font, TEXT),
        ("Esc to resume", font, DIM),
    ], C.WINDOW_H // 2 - 40)
