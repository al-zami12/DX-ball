"""Score, lives, level and active power-up readout."""

from __future__ import annotations

import pygame

from dxball.core import constants as C
from dxball.core.game import GameState
from dxball.shell.renderer import CAPSULE_COLORS, CAPSULE_LABEL

TEXT = (226, 230, 244)
DIM = (140, 148, 176)


def draw_hud(surface: pygame.Surface, state: GameState,
             font: pygame.font.Font) -> None:
    surface.fill((8, 9, 18), pygame.Rect(0, 0, C.WINDOW_W, C.HUD_H))

    score = font.render(f"SCORE {state.score:,}", True, TEXT)
    surface.blit(score, (16, 10))

    level = font.render(f"LEVEL {state.level_number}  {state.level.name}",
                        True, DIM)
    surface.blit(level, (16, 32))

    lives = font.render("BALLS " + "o" * state.lives, True, TEXT)
    surface.blit(lives, (C.WINDOW_W - lives.get_width() - 16, 10))

    x = C.WINDOW_W - 16
    for kind, remaining in sorted(state.timers.items(), key=lambda kv: kv[0].name):
        label = font.render(CAPSULE_LABEL[kind], True, CAPSULE_COLORS[kind])
        x -= label.get_width() + 10
        surface.blit(label, (x, 34))
        width = int(label.get_width() * min(1.0, remaining / C.POWERUP_DURATION))
        pygame.draw.rect(surface, CAPSULE_COLORS[kind],
                         pygame.Rect(x, 34 + label.get_height(), width, 2))
