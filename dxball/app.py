"""Window, input, and the fixed-timestep loop that drives the core."""

from __future__ import annotations

import sys
from enum import Enum, auto
from pathlib import Path

import pygame

from dxball.core import constants as C
from dxball.core.game import GameState, InputState, Phase
from dxball.core.level import load_all_levels
from dxball.shell.audio import Audio
from dxball.shell.hud import draw_hud
from dxball.shell.renderer import Renderer
from dxball.shell.screens import (
    draw_game_over, draw_level_complete, draw_pause, draw_title,
)

LEVEL_DIR = Path(__file__).resolve().parent / "levels"


class Mode(Enum):
    TITLE = auto()
    PLAYING = auto()
    PAUSED = auto()
    LEVEL_COMPLETE = auto()
    GAME_OVER = auto()


class Game:
    def __init__(self, headless: bool = False) -> None:
        self.levels = load_all_levels(LEVEL_DIR)
        self.state = GameState(self.levels)
        self.mode = Mode.TITLE
        self.running = True
        self.accumulator = 0.0
        self.steps_last_update = 0

        flags = 0
        if headless:
            self.screen = pygame.Surface((C.WINDOW_W, C.WINDOW_H))
        else:
            self.screen = pygame.display.set_mode((C.WINDOW_W, C.WINDOW_H), flags)
            pygame.display.set_caption("DX Ball")

        self.renderer = Renderer(self.screen)
        self.audio = Audio()
        self.font = pygame.font.Font(None, 24)
        self.big_font = pygame.font.Font(None, 56)

    # --- input ------------------------------------------------------------

    def handle_event(self, event: pygame.event.Event) -> None:
        if event.type == pygame.QUIT:
            self.running = False
            return
        if event.type != pygame.KEYDOWN:
            return

        if event.key == pygame.K_m:
            self.audio.set_muted(not self.audio.muted)
            return

        match self.mode:
            case Mode.TITLE if event.key == pygame.K_SPACE:
                self.mode = Mode.PLAYING
            case Mode.PLAYING if event.key == pygame.K_ESCAPE:
                self.mode = Mode.PAUSED
            case Mode.PAUSED if event.key == pygame.K_ESCAPE:
                self.mode = Mode.PLAYING
            case Mode.LEVEL_COMPLETE if event.key == pygame.K_SPACE:
                self.state.advance_level()
                self.mode = Mode.PLAYING
            case Mode.GAME_OVER if event.key == pygame.K_SPACE:
                self.state = GameState(self.levels)
                self.mode = Mode.PLAYING
            case _:
                pass

    def _read_input(self) -> InputState:
        keys = pygame.key.get_pressed()
        return InputState(
            left=keys[pygame.K_LEFT] or keys[pygame.K_a],
            right=keys[pygame.K_RIGHT] or keys[pygame.K_d],
            fire=keys[pygame.K_SPACE],
        )

    # --- the loop ---------------------------------------------------------

    def update(self, real_dt: float) -> None:
        self.steps_last_update = 0
        if self.mode is not Mode.PLAYING:
            # Keep GameState's own fire-key edge detection current even on
            # frames we don't simulate -- dt=0 is a pure bookkeeping update
            # (GameState.step's own dt<=0 guard makes this a no-op beyond
            # that), so holding fire/space across a screen transition does
            # not read as a fresh press on the first live frame.
            self.state.step(0.0, self._read_input())
            self.renderer.update_particles(min(real_dt, C.MAX_FRAME_TIME))
            return

        # Cap the accumulated time so a stalled frame cannot spiral into
        # hundreds of catch-up steps, each of which makes the next frame later.
        self.accumulator += min(real_dt, C.MAX_FRAME_TIME)
        inputs = self._read_input()

        while self.accumulator >= C.PHYSICS_DT:
            events = self.state.step(C.PHYSICS_DT, inputs)
            self.accumulator -= C.PHYSICS_DT
            self.steps_last_update += 1
            if events:
                self.audio.handle(events)
                self.renderer.add_particles(events)
            if self.state.phase is Phase.LEVEL_COMPLETE:
                self.mode = Mode.LEVEL_COMPLETE
                # Leftover sub-step time has no meaning once the phase has
                # moved on -- left undrained it inflates render()'s alpha
                # far past the documented 0-1 range (measured 29.0 in a
                # real repro).
                self.accumulator = 0.0
                break
            if self.state.phase is Phase.GAME_OVER:
                self.mode = Mode.GAME_OVER
                self.accumulator = 0.0
                break

        self.renderer.update_particles(min(real_dt, C.MAX_FRAME_TIME))

    def render(self) -> None:
        # Clamped defensively: alpha should already be in [0, 1] because
        # update() drains the accumulator on any phase transition that
        # breaks the sub-step loop early, but this guards against a future
        # code path reintroducing the same problem.
        alpha = max(0.0, min(1.0, self.accumulator / C.PHYSICS_DT))
        self.renderer.draw(self.state, alpha)
        draw_hud(self.screen, self.state, self.font)
        match self.mode:
            case Mode.TITLE:
                draw_title(self.screen, self.state, self.font, self.big_font)
            case Mode.PAUSED:
                draw_pause(self.screen, self.state, self.font, self.big_font)
            case Mode.LEVEL_COMPLETE:
                draw_level_complete(self.screen, self.state, self.font,
                                    self.big_font)
            case Mode.GAME_OVER:
                draw_game_over(self.screen, self.state, self.font,
                               self.big_font)
            case _:
                pass


def main() -> None:
    pygame.init()
    game = Game()
    clock = pygame.time.Clock()
    while game.running:
        for event in pygame.event.get():
            game.handle_event(event)
        game.update(clock.tick(240) / 1000.0)
        game.render()
        pygame.display.flip()
    pygame.quit()
    sys.exit(0)


if __name__ == "__main__":
    main()
