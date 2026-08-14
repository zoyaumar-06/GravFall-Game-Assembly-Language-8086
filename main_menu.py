"""
main_menu.py — Animated main menu and game-over screen for the GravFall game panel.
"""

import math
import random
import pygame

MENU_BG = (13, 17, 23)
LINE_COLOR = (0, 120, 200)
TITLE_BLUE = (0, 180, 255)
TITLE_CYAN = (0, 255, 220)
SUBTITLE_COLOR = (150, 150, 180)
HINT_COLOR = (100, 100, 130)
HIGH_SCORE_COLOR = (180, 150, 50)

BTN_W, BTN_H = 260, 55
START_Y, EXIT_Y = 300, 380
PARTICLE_COUNT = 70


class MainMenu:
    def __init__(self, w, h):
        self.w = w
        self.h = h
        self._time = 0.0
        self._particles = []
        self._init_particles()

        self.font_title = pygame.font.SysFont('Consolas', 72, bold=True)
        self.font_subtitle = pygame.font.SysFont('Consolas', 20)
        self.font_btn = pygame.font.SysFont('Consolas', 26, bold=True)
        self.font_hint = pygame.font.SysFont('Consolas', 15)
        self.font_high = pygame.font.SysFont('Consolas', 18)

        cx = w // 2
        self._start_rect = pygame.Rect(cx - BTN_W // 2, START_Y - BTN_H // 2, BTN_W, BTN_H)
        self._exit_rect = pygame.Rect(cx - BTN_W // 2, EXIT_Y - BTN_H // 2, BTN_W, BTN_H)

    def _init_particles(self):
        self._particles = []
        for _ in range(PARTICLE_COUNT):
            self._particles.append(self._spawn_particle())

    def _spawn_particle(self, y=None):
        return {
            'x': random.uniform(0, self.w),
            'y': random.uniform(0, self.h) if y is None else y,
            'speed': random.uniform(0.3, 1.2),
            'brightness': random.randint(140, 255),
        }

    def update(self):
        self._time += 1.0 / 60.0
        for p in self._particles:
            p['y'] -= p['speed']
            if p['y'] < 0:
                p['x'] = random.uniform(0, self.w)
                p['y'] = float(self.h)
                p['speed'] = random.uniform(0.3, 1.2)
                p['brightness'] = random.randint(140, 255)

    def _title_color(self):
        pulse = (math.sin(self._time * 2.5) + 1.0) * 0.5
        return (
            int(TITLE_BLUE[0] + (TITLE_CYAN[0] - TITLE_BLUE[0]) * pulse),
            int(TITLE_BLUE[1] + (TITLE_CYAN[1] - TITLE_BLUE[1]) * pulse),
            int(TITLE_BLUE[2] + (TITLE_CYAN[2] - TITLE_BLUE[2]) * pulse),
        )

    def _hovered(self, rect, mouse_pos):
        if mouse_pos[0] < 0 or mouse_pos[1] < 0:
            return False
        return rect.collidepoint(mouse_pos)

    def handle_click(self, mouse_pos):
        if self._start_rect.collidepoint(mouse_pos):
            return 'start'
        if self._exit_rect.collidepoint(mouse_pos):
            return 'exit'
        return None

    def render(self, surf, mouse_pos, high_score=0):
        surf.fill(MENU_BG)
        self._draw_particles(surf)
        

        title_color = self._title_color()
        title = self.font_title.render('THE GRAVFALL', True, title_color)
        title_y = 140
        surf.blit(title, (self.w // 2 - title.get_width() // 2, title_y))

        subtitle = self.font_subtitle.render(
            'v3.0  |  CPU Dashboard Edition', True, SUBTITLE_COLOR)
        surf.blit(subtitle, (
            self.w // 2 - subtitle.get_width() // 2,
            title_y + title.get_height() + 4,
        ))

        start_hover = self._hovered(self._start_rect, mouse_pos)
        exit_hover = self._hovered(self._exit_rect, mouse_pos)
        self._draw_button(
            surf, self._start_rect, 'START GAME', start_hover,
            normal_bg=(20, 60, 100), hover_bg=(30, 90, 150),
            normal_border=(0, 180, 255), hover_border=(0, 220, 255),
            normal_bw=2, hover_bw=3,
        )
        self._draw_button(
            surf, self._exit_rect, 'EXIT', exit_hover,
            normal_bg=(60, 20, 20), hover_bg=(90, 30, 30),
            normal_border=(200, 60, 60), hover_border=(255, 80, 80),
            normal_bw=2, hover_bw=3,
        )

        hint = self.font_hint.render(
            'LEFT / RIGHT to move   |   SPACE to jump   |   R to restart',
            True, HINT_COLOR)
        surf.blit(hint, (self.w // 2 - hint.get_width() // 2, 460))

        hs = self.font_high.render(f'BEST SCORE: {high_score:,}', True, HIGH_SCORE_COLOR)
        surf.blit(hs, (self.w // 2 - hs.get_width() // 2, 510))

    def _draw_particles(self, surf):
        for p in self._particles:
            b = p['brightness']
            pygame.draw.circle(
                surf, (b, b, min(255, b + 30)),
                (int(p['x']), int(p['y'])), 1)

    def _draw_decorative_lines(self, surf):
        line_w = int(self.w * 0.6)
        x0 = (self.w - line_w) // 2
        for y in (120, 200):
            pygame.draw.line(surf, LINE_COLOR, (x0, y), (x0 + line_w, y), 1)

    def _draw_button(self, surf, rect, label, hovered,
                     normal_bg, hover_bg, normal_border, hover_border,
                     normal_bw, hover_bw):
        bg = hover_bg if hovered else normal_bg
        border = hover_border if hovered else normal_border
        bw = hover_bw if hovered else normal_bw
        pygame.draw.rect(surf, bg, rect, border_radius=10)
        pygame.draw.rect(surf, border, rect, width=bw, border_radius=10)
        text = self.font_btn.render(label, True, (255, 255, 255))
        surf.blit(text, (
            rect.centerx - text.get_width() // 2,
            rect.centery - text.get_height() // 2,
        ))