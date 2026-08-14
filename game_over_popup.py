"""
game_over_popup.py — Cinematic game-over panel over a dimmed frozen game frame.
"""

import pygame

PANEL_BG = (12, 18, 42)
PANEL_BORDER = (0, 140, 255)
PANEL_GLOW = (40, 120, 255)
GO_RED = (220, 50, 50)
SCORE_GOLD = (255, 210, 60)
BEST_BLUE = (80, 160, 255)
BEST_GREEN = (60, 255, 120)
NEW_BEST_COLOR = (100, 255, 160)
HINT_COLOR = (130, 140, 165)
DIM_ALPHA = 170

BTN_PLAY_NORMAL = (25, 70, 140)
BTN_PLAY_HOVER = (40, 110, 200)
BTN_PLAY_BORDER = (0, 180, 255)
BTN_MENU_NORMAL = (90, 25, 35)
BTN_MENU_HOVER = (140, 40, 55)
BTN_MENU_BORDER = (220, 70, 70)


class GameOverPopup:
    """Centered panel with scores and Play Again / Main Menu actions."""

    PANEL_W = 520
    PANEL_H = 340

    def __init__(self, w, h):
        self.w = w
        self.h = h
        px = (w - self.PANEL_W) // 2
        py = (h - self.PANEL_H) // 2
        self.panel_rect = pygame.Rect(px, py, self.PANEL_W, self.PANEL_H)

        btn_w, btn_h, gap = 200, 44, 24
        total = btn_w * 2 + gap
        bx0 = self.panel_rect.centerx - total // 2
        by = self.panel_rect.bottom - 88
        self.btn_play = pygame.Rect(bx0, by, btn_w, btn_h)
        self.btn_menu = pygame.Rect(bx0 + btn_w + gap, by, btn_w, btn_h)

        self.font_go = pygame.font.SysFont('Consolas', 44, bold=True)
        self.font_score = pygame.font.SysFont('Consolas', 30, bold=True)
        self.font_best = pygame.font.SysFont('Consolas', 22, bold=True)
        self.font_label = pygame.font.SysFont('Consolas', 14, bold=True)
        self.font_btn = pygame.font.SysFont('Consolas', 20, bold=True)
        self.font_hint = pygame.font.SysFont('Consolas', 13)

    def _hovered(self, rect, mouse_pos):
        if mouse_pos[0] < 0:
            return False
        return rect.collidepoint(mouse_pos)

    def handle_click(self, mouse_pos):
        if self.btn_play.collidepoint(mouse_pos):
            return 'restart'
        if self.btn_menu.collidepoint(mouse_pos):
            return 'menu'
        return None

    def handle_key(self, key):
        if key == pygame.K_r:
            return 'restart'
        if key == pygame.K_m:
            return 'menu'
        if key == pygame.K_ESCAPE:
            return 'quit'
        return None

    def draw(self, surf, mouse_pos, final_score, high_score, is_new_best):
        dim = pygame.Surface((self.w, self.h), pygame.SRCALPHA)
        dim.fill((0, 0, 0, DIM_ALPHA))
        surf.blit(dim, (0, 0))

        glow = pygame.Surface(
            (self.panel_rect.w + 24, self.panel_rect.h + 24), pygame.SRCALPHA)
        pygame.draw.rect(
            glow, (*PANEL_GLOW, 55), glow.get_rect(), border_radius=18)
        surf.blit(glow, (self.panel_rect.x - 12, self.panel_rect.y - 12))

        pygame.draw.rect(surf, PANEL_BG, self.panel_rect, border_radius=14)
        pygame.draw.rect(
            surf, PANEL_BORDER, self.panel_rect, width=3, border_radius=14)

        y = self.panel_rect.top + 28
        go = self.font_go.render('GAME OVER', True, GO_RED)
        surf.blit(go, (self.panel_rect.centerx - go.get_width() // 2, y))
        y += go.get_height() + 22

        score_lbl = self.font_score.render('YOUR SCORE', True, (160, 170, 190))
        surf.blit(score_lbl, (self.panel_rect.centerx - score_lbl.get_width() // 2, y))
        y += score_lbl.get_height() + 6

        score_val = self.font_score.render(f'{final_score:,}', True, SCORE_GOLD)
        surf.blit(score_val, (self.panel_rect.centerx - score_val.get_width() // 2, y))
        y += score_val.get_height() + 20

        best_color = BEST_GREEN if is_new_best else BEST_BLUE
        best_txt = self.font_best.render(f'BEST: {high_score:,}', True, best_color)
        surf.blit(best_txt, (self.panel_rect.centerx - best_txt.get_width() // 2, y))
        if is_new_best:
            nb = self.font_label.render('NEW BEST', True, NEW_BEST_COLOR)
            surf.blit(nb, (self.panel_rect.centerx - nb.get_width() // 2, y + 28))
            y += 52
        else:
            y += 36

        play_hover = self._hovered(self.btn_play, mouse_pos)
        menu_hover = self._hovered(self.btn_menu, mouse_pos)
        self._draw_button(
            surf, self.btn_play, 'PLAY AGAIN', play_hover,
            BTN_PLAY_NORMAL, BTN_PLAY_HOVER, BTN_PLAY_BORDER)
        self._draw_button(
            surf, self.btn_menu, 'MAIN MENU', menu_hover,
            BTN_MENU_NORMAL, BTN_MENU_HOVER, BTN_MENU_BORDER)

        hint = self.font_hint.render(
            'R = restart   |   M = menu   |   ESC = quit', True, HINT_COLOR)
        surf.blit(hint, (
            self.panel_rect.centerx - hint.get_width() // 2,
            self.panel_rect.bottom - 32,
        ))

    def _draw_button(self, surf, rect, label, hovered, normal, hover, border):
        bg = hover if hovered else normal
        if hovered:
            bg = tuple(min(255, int(c * 1.2)) for c in bg)
            border = tuple(min(255, int(c * 1.15)) for c in border)
        pygame.draw.rect(surf, bg, rect, border_radius=10)
        bw = 3 if hovered else 2
        pygame.draw.rect(surf, border, rect, width=bw, border_radius=10)
        text = self.font_btn.render(label, True, (255, 255, 255))
        surf.blit(text, (
            rect.centerx - text.get_width() // 2,
            rect.centery - text.get_height() // 2,
        ))