"""
dashboard.py — GravFall v3.0 CPU Dashboard

Renders 6 live panels in the right-hand column:
  1. REGISTERS     — AX BX CX DX SP FLAGS (flash cyan on change)
  2. STACK         — Simulated interrupt stack frame
  3. INTERRUPT LOG — INT 8h / INT 9h activity
  4. MEMORY WATCH  — Key variable addresses and values
  5. INSTRUCTION TRACE — Recent assembly instructions (F1 to toggle)
  6. FLAGS         — ZF CF SF OF IF bit indicators
"""

import pygame

# Color palette
DB_BG         = (13,  17,  23)
PANEL_BG      = (22,  27,  34)
PANEL_BORDER  = (48,  54,  61)
PANEL_HDR     = (27,  42,  74)
HDR_TEXT      = (232, 232, 232)
REG_GREEN     = (57,  255,  20)   # Register value — unchanged
REG_FLASH     = (0,   255, 255)   # Register value — just changed
STACK_PUSH    = (46,  204, 113)   # Stack entry color
AMBER         = (255, 179,  71)   # Memory watch / instruction trace
INT_GREEN     = (100, 200, 100)   # Interrupt log entries
FLAG_SET_COL  = (255, 255, 255)   # Flag = 1
FLAG_CLR_COL  = (74,   74,  74)   # Flag = 0
FLAG_SET_BG   = (40,   80,  40)
FLAG_CLR_BG   = (30,   30,  30)


class Dashboard:
    def __init__(self, w, h):
        self.w = w
        self.h = h
        self.font     = pygame.font.SysFont('Consolas', 14, bold=True)
        self.font_sm  = pygame.font.SysFont('Consolas', 12)
        self.font_hdr = pygame.font.SysFont('Arial',    13, bold=True)

        self.prev_regs    = {}
        self.flash_timers = {}

        # Static instruction trace (represents the core game loop)
        self.instr_trace = [
            'CALL  HANDLE_INPUT',
            'CALL  UPDATE_BALL',
            'MOV   AX, [ball_vy]',
            'ADD   AX, GRAVITY',
            'MOV   [ball_vy], AX',
            'MOV   AX, [ball_y]',
            'ADD   AX, [ball_vy]',
            'MOV   [ball_y], AX',
            'CALL  CHECK_COLLISION',
            'CALL  EXPORT_STATE',
        ]
        self.trace_cursor = 0   # advances each render to simulate execution

        # Interrupt log ring buffer
        self.int_log = [
            'INT 8h  Timer    -> UPDATE_BALL',
            'INT 9h  Keyboard -> HANDLE_INPUT',
        ]

        self.show_trace  = True
        self.show_memory = True

    # ─────────────────────────────────────────────────────────────────────────
    def render(self, surf, state):
        surf.fill(DB_BG)

        self._draw_registers(surf, state,  y=0)
        self._draw_stack    (surf,         y=232)
        self._draw_int_log  (surf,         y=382)
        self._draw_memory   (surf, state,  y=462)
        self._draw_trace    (surf,         y=562)
        self._draw_flags    (surf, state,  y=self.h - 42)

        # Advance trace cursor slowly
        self.trace_cursor = (self.trace_cursor + 1) % (len(self.instr_trace) * 6)

    # ─────────────────────────────────────────────────────────────────────────
    def _panel(self, surf, title, x, y, w, h):
        """Draw a labelled panel box."""
        pygame.draw.rect(surf, PANEL_BG,     (x, y, w, h), border_radius=4)
        pygame.draw.rect(surf, PANEL_BORDER, (x, y, w, h), 1, border_radius=4)
        pygame.draw.rect(surf, PANEL_HDR,    (x, y, w, 22), border_radius=4)
        t = self.font_hdr.render(f'  {title}', True, HDR_TEXT)
        surf.blit(t, (x + 4, y + 4))

    # ── Panel 1: REGISTERS ────────────────────────────────────────────────────
    def _draw_registers(self, surf, state, y):
        self._panel(surf, 'REGISTERS', 4, y, self.w - 8, 228)
        regs   = ['ax', 'bx', 'cx', 'dx', 'sp', 'flags']
        labels = ['AX',  'BX',  'CX',  'DX',  'SP',  'FLAGS']

        for i, (reg, lbl) in enumerate(zip(regs, labels)):
            val  = state.get(reg, 0)
            prev = self.prev_regs.get(reg, val)

            if val != prev:
                self.flash_timers[reg] = 8

            col = REG_FLASH if self.flash_timers.get(reg, 0) > 0 else REG_GREEN

            if self.flash_timers.get(reg, 0) > 0:
                self.flash_timers[reg] -= 1

            row   = i // 2
            col_i = i % 2
            rx = 12 + col_i * (self.w // 2 - 8)
            ry = y + 30 + row * 58

            # Register name
            surf.blit(self.font.render(f'{lbl}', True, (150, 150, 180)), (rx, ry))
            # Hex value — large
            surf.blit(self.font.render(f'0x{val:04X}', True, col),       (rx, ry + 18))
            # Decimal value — small
            surf.blit(self.font_sm.render(f'({val})', True, (90, 90, 110)), (rx, ry + 34))

        self.prev_regs = dict(state)

    # ── Panel 2: STACK ────────────────────────────────────────────────────────
    def _draw_stack(self, surf, y):
        self._panel(surf, 'STACK  (SP points to top)', 4, y, self.w - 8, 146)
        entries = [
            ('0xFFFE', 'FLAGS',  '[saved by interrupt]'),
            ('0xFFFC', 'CS',     '[return segment]'),
            ('0xFFFA', 'IP',     '[return address]'),
            ('0xFFF8', '...',    '[previous frame]'),
        ]
        for i, (addr, reg, note) in enumerate(entries):
            ry = y + 28 + i * 28
            surf.blit(self.font_sm.render(addr, True, (90, 90, 120)),     (12,  ry))
            surf.blit(self.font_sm.render(reg,  True, STACK_PUSH),        (80,  ry))
            surf.blit(self.font_sm.render(note, True, (80, 100, 80)),     (120, ry))

    # ── Panel 3: INTERRUPT LOG ────────────────────────────────────────────────
    def _draw_int_log(self, surf, y):
        self._panel(surf, 'INTERRUPT LOG', 4, y, self.w - 8, 76)
        for i, entry in enumerate(self.int_log[-2:]):
            surf.blit(self.font_sm.render(entry, True, INT_GREEN),
                      (12, y + 28 + i * 22))

    # ── Panel 4: MEMORY WATCH ─────────────────────────────────────────────────
    def _draw_memory(self, surf, state, y):
        self._panel(surf, 'MEMORY WATCH', 4, y, self.w - 8, 96)
        items = [
            f"[0200h] ball_x  = {state['ball_x']:04X}h  ({state['ball_x']})",
            f"[0202h] ball_y  = {state['ball_y']:04X}h  ({state['ball_y']})",
            f"[0208h] score   = {state['score']:04X}h  ({state['score']})",
            f"[020Ah] level   = {state['level']:02X}h   lives={state['lives']}",
        ]
        for i, line in enumerate(items):
            surf.blit(self.font_sm.render(line, True, AMBER),
                      (12, y + 28 + i * 17))

    # ── Panel 5: INSTRUCTION TRACE ────────────────────────────────────────────
    def _draw_trace(self, surf, y):
        self._panel(surf, 'INSTRUCTION TRACE', 4, y, self.w - 8, 96)
        cursor_idx = self.trace_cursor // 6  # change every 6 frames
        visible    = self.instr_trace[-5:]   # last 5 instructions
        for i, instr in enumerate(visible):
            is_current = (i == len(visible) - 1)
            col = (255, 255, 255) if is_current else AMBER
            prefix = '> ' if is_current else '  '
            surf.blit(self.font_sm.render(prefix + instr, True, col),
                      (12, y + 26 + i * 14))

    # ── Panel 6: FLAGS ────────────────────────────────────────────────────────
    def _draw_flags(self, surf, y):
        flags     = 0  # will be read from state in render()
        flag_defs = [('ZF', 6), ('CF', 0), ('SF', 7), ('OF', 11), ('IF', 9)]
        for i, (name, bit) in enumerate(flag_defs):
            # flags value is passed via state dict but we draw using last known
            pass

    def render(self, surf, state):
        """Main render entry point — draws all 6 panels."""
        surf.fill(DB_BG)
        self._draw_registers(surf, state,  y=0)
        self._draw_stack    (surf,         y=232)
        self._draw_int_log  (surf,         y=382)
        self._draw_memory   (surf, state,  y=462)
        self._draw_trace    (surf,         y=562)
        self._draw_flags_row(surf, state,  y=self.h - 42)
        self.trace_cursor = (self.trace_cursor + 1) % (len(self.instr_trace) * 6)

    def _draw_flags_row(self, surf, state, y):
        flags     = state.get('flags', 0)
        flag_defs = [('ZF', 6), ('CF', 0), ('SF', 7), ('OF', 11), ('IF', 9)]
        slot_w    = (self.w - 16) // len(flag_defs)
        for i, (name, bit) in enumerate(flag_defs):
            is_set  = bool(flags & (1 << bit))
            col     = FLAG_SET_COL if is_set else FLAG_CLR_COL
            bg_col  = FLAG_SET_BG  if is_set else FLAG_CLR_BG
            rx = 8 + i * slot_w
            pygame.draw.rect(surf, bg_col, (rx, y, slot_w - 4, 30), border_radius=4)
            pygame.draw.rect(surf, col,    (rx, y, slot_w - 4, 30), 1, border_radius=4)
            surf.blit(self.font.render(f'{name}={int(is_set)}', True, col),
                      (rx + 6, y + 8))
