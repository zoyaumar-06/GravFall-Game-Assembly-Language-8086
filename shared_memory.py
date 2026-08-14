"""
shared_memory.py — Reads GravFall game state from Windows named shared memory.

Uses OpenFileMappingW (not CreateFileMapping) so it properly fails if
gravfall.exe is not already running, instead of silently creating an empty block.
"""

import struct
import ctypes
import ctypes.wintypes as wintypes
import random

SHARED_MEM_NAME = 'GravFallSharedMem'
SHARED_MEM_SIZE = 512

# Byte offsets (must match gravfall.asm OFF_* constants)
OFFSET_BALL_X      = 0
OFFSET_BALL_Y      = 2
OFFSET_BALL_VX     = 4
OFFSET_BALL_VY     = 6
OFFSET_BALL_STATE  = 8
OFFSET_SCORE       = 10
OFFSET_LEVEL       = 12
OFFSET_LIVES       = 13
OFFSET_BRICKS      = 16    # 80 bytes: 8 bricks x 10 bytes
BRICK_STRIDE       = 10
OFFSET_PLAY_TICKS  = 96
OFFSET_DIFF_LEVEL  = 98
OFFSET_HORIZ_PHASE = 99
OFFSET_FLASH_TYPE  = 100
OFFSET_FLASH_TIMER = 101
OFFSET_GAME_PHASE  = 102
OFFSET_GRAVITY     = 103
OFFSET_MAX_FALL    = 104
OFFSET_REG_AX      = 112
OFFSET_REG_BX      = 114
OFFSET_REG_CX      = 116
OFFSET_REG_DX      = 118
OFFSET_REG_SP      = 120
OFFSET_REG_FLAGS   = 122

PHASE_MENU     = 0
PHASE_PLAYING  = 1
PHASE_GAMEOVER = 2

FLASH_SPEED = 1
FLASH_HORIZ = 2

# Slab tiers — only three sizes
SLAB_WIDTHS  = (60, 100, 140)   # small, medium, large
SLAB_SCORES  = (100, 50, 20)
SIZE_SMALL, SIZE_MED, SIZE_LARGE = 0, 1, 2

DIFF_TICK_INTERVAL = 480
HORIZ_PHASE_SCORE  = 500
MIN_VERT_GAP       = 90
MIN_HORIZ_GAP      = 28
SPAWN_BASE         = 52
SPAWN_MIN          = 30
BRICK_HORIZ_GAP    = 10
BRICK_VERT_GAP     = 20
BRICK_BASE_SPEED   = 1
SPAWN_X_ATTEMPTS   = 10

FILE_MAP_READ = 0x0004


def is_valid_brick_position(new_x, new_y, new_w, existing_bricks):
    """Return True if (new_x, new_y, new_w) does not overlap any active brick."""
    for o in existing_bricks:
        if o.get('y', 0) <= 0:
            continue
        ex, ey, ew = o['x'], o['y'], o['width']
        if not (new_x > ex + ew + BRICK_HORIZ_GAP or new_x + new_w + BRICK_HORIZ_GAP < ex):
            return False
        if abs(new_y - ey) < BRICK_VERT_GAP:
            return False
    return True

_k32 = ctypes.WinDLL('kernel32', use_last_error=True)
_k32.OpenFileMappingW.restype  = wintypes.HANDLE
_k32.OpenFileMappingW.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.LPCWSTR]
_k32.MapViewOfFile.restype     = ctypes.c_void_p
_k32.MapViewOfFile.argtypes    = [wintypes.HANDLE, wintypes.DWORD,
                                   wintypes.DWORD, wintypes.DWORD, ctypes.c_size_t]
_k32.UnmapViewOfFile.argtypes  = [ctypes.c_void_p]
_k32.CloseHandle.argtypes      = [wintypes.HANDLE]


def is_assembly_running():
    """Return True if gravfall.exe has already created the shared memory block."""
    h = _k32.OpenFileMappingW(FILE_MAP_READ, False, SHARED_MEM_NAME)
    if h:
        _k32.CloseHandle(h)
        return True
    return False


def _parse_brick(buf, index):
    base = OFFSET_BRICKS + index * BRICK_STRIDE
    y = struct.unpack_from('<H', bytes(buf[base + 2:base + 4]))[0]
    if y == 0:
        return None
    vx_b = buf[base + 7]
    vx = vx_b - 256 if vx_b > 127 else vx_b
    return {
        'x':        struct.unpack_from('<H', bytes(buf[base:base + 2]))[0],
        'y':        y,
        'width':    buf[base + 4],
        'speed':    buf[base + 5],
        'has_ball': buf[base + 6],
        'vx':       vx,
        'size':     buf[base + 8],
        'scored':   buf[base + 9],
    }


class SharedMemoryReader:
    """Opens the named shared memory block created by gravfall.exe (READ-ONLY)."""

    def __init__(self):
        self._hmap = _k32.OpenFileMappingW(FILE_MAP_READ, False, SHARED_MEM_NAME)
        if not self._hmap:
            raise ConnectionError(
                f"Cannot open shared memory '{SHARED_MEM_NAME}'.\n"
                "Make sure build\\gravfall.exe is running BEFORE this script."
            )
        self._ptr = _k32.MapViewOfFile(self._hmap, FILE_MAP_READ, 0, 0, SHARED_MEM_SIZE)
        if not self._ptr:
            _k32.CloseHandle(self._hmap)
            raise RuntimeError("MapViewOfFile failed.")
        self._buf = (ctypes.c_uint8 * SHARED_MEM_SIZE).from_address(self._ptr)

    def _ru(self, off):
        return struct.unpack_from('<H', bytes(self._buf[off:off + 2]))[0]

    def _rs(self, off):
        return struct.unpack_from('<h', bytes(self._buf[off:off + 2]))[0]

    def _rb(self, off):
        return self._buf[off]

    def get_game_state(self):
        return {
            'ball_x':      self._ru(OFFSET_BALL_X),
            'ball_y':      self._ru(OFFSET_BALL_Y),
            'ball_vx':     self._rs(OFFSET_BALL_VX),
            'ball_vy':     self._rs(OFFSET_BALL_VY),
            'ball_state':  self._rb(OFFSET_BALL_STATE),
            'score':       self._ru(OFFSET_SCORE),
            'level':       self._rb(OFFSET_LEVEL),
            'lives':       self._rb(OFFSET_LIVES),
            'game_phase':  self._rb(OFFSET_GAME_PHASE),
            'play_ticks':  self._ru(OFFSET_PLAY_TICKS),
            'diff_level':  self._rb(OFFSET_DIFF_LEVEL),
            'horiz_phase': self._rb(OFFSET_HORIZ_PHASE),
            'flash_type':  self._rb(OFFSET_FLASH_TYPE),
            'flash_timer': self._rb(OFFSET_FLASH_TIMER),
            'gravity':     self._rb(OFFSET_GRAVITY),
            'max_fall':    self._rb(OFFSET_MAX_FALL),
            'ax':          self._ru(OFFSET_REG_AX),
            'bx':          self._ru(OFFSET_REG_BX),
            'cx':          self._ru(OFFSET_REG_CX),
            'dx':          self._ru(OFFSET_REG_DX),
            'sp':          self._ru(OFFSET_REG_SP),
            'flags':       self._ru(OFFSET_REG_FLAGS),
            'score_popup': None,
        }

    def get_bricks(self):
        bricks = []
        for i in range(8):
            b = _parse_brick(self._buf, i)
            if b:
                bricks.append(b)
        return bricks

    @staticmethod
    def validate_brick_spawn(new_x, new_y, new_w, existing_bricks):
        return is_valid_brick_position(new_x, new_y, new_w, existing_bricks)

    def start_game(self):
        pass

    def return_to_menu(self):
        pass

    def close(self):
        if self._ptr:
            _k32.UnmapViewOfFile(self._ptr)
        if self._hmap:
            _k32.CloseHandle(self._hmap)


class MockSharedMemoryReader:
    """
    Playable demo simulation when gravfall.exe is not running.
  Menu: ENTER / SPACE / 1 = Start   ESC / 2 = Exit
      LEFT / A — push left   RIGHT / D — push right
      SPACE / UP / W — jump off platform
    """

    SCREEN_W = 1024
    SCREEN_H = 768
    GRAVITY_BASE = 0.35
    MAX_FALL_BASE = 4.0
    MAX_FALL_MAX = 10.0
    ACCEL_FORCE = 0.85
    JUMP_FORCE = -5.0
    MAX_VX = 7.0
    DANGER_Y = 60
    FRICTION = 0.88
    BALL_R = 8
    BRICK_H = 12

    def __init__(self):
        self._keys = {}
        self._reset()

    def _reset(self):
        random.seed()
        self._phase = PHASE_MENU
        self._tick = 0
        self._play_ticks = 0
        self._diff_level = 0
        self._prev_diff = 0
        self._horiz_phase = 0
        self._gravity = self.GRAVITY_BASE
        self._max_fall = self.MAX_FALL_BASE
        self._flash_type = 0
        self._flash_timer = 0
        self._bx = 512.0
        self._by = 384.0
        self._bvx = 0.0
        self._bvy = 0.0
        self._state = 0x00
        self._riding = -1
        self._riding_offset_x = 0.0
        self._score = 0
        self._level = 1
        self._lives = 3
        self._game_over = False
        self._jump_cooldown = 0
        self._bricks = []
        self._score_popup = None
        self._score_popup_timer = 0
        self._spawn_cooldown = 0

    def start_game(self):
        self._phase = PHASE_PLAYING
        self._bx = 512.0
        self._by = 80.0
        self._bvx = 0.0
        self._bvy = 0.0
        self._state = 0x00
        self._riding = -1
        self._riding_offset_x = 0.0
        self._score = 0
        self._level = 1
        self._lives = 3
        self._game_over = False
        self._tick = 0
        self._play_ticks = 0
        self._diff_level = 0
        self._prev_diff = 0
        self._horiz_phase = 0
        self._gravity = self.GRAVITY_BASE
        self._max_fall = self.MAX_FALL_BASE
        self._flash_type = 0
        self._flash_timer = 0
        self._spawn_cooldown = 0
        self._bricks = []
        for y in (self.SCREEN_H, self.SCREEN_H - 100, self.SCREEN_H - 200):
            nb = self._new_brick_at(y=y)
            if nb is not None:
                self._bricks.append(nb)
        self._apply_brick_speeds()

    def _brick_rect(self, b):
        return (b['x'], b['y'], b['x'] + b['width'], b['y'] + self.BRICK_H)

    def _bricks_overlap(self, a, b):
        ax1, ay1, ax2, ay2 = self._brick_rect(a)
        bx1, by1, bx2, by2 = self._brick_rect(b)
        return (ax1 < bx2 + MIN_HORIZ_GAP and ax2 + MIN_HORIZ_GAP > bx1 and
                ay1 < by2 + MIN_VERT_GAP and ay2 + MIN_VERT_GAP > by1)

    def _separate_bricks(self):
        for _ in range(4):
            for i, bi in enumerate(self._bricks):
                if bi['y'] <= 0:
                    continue
                for j, bj in enumerate(self._bricks):
                    if i == j or bj['y'] <= 0:
                        continue
                    if not self._bricks_overlap(bi, bj):
                        continue
                    bj['x'] = bi['x'] + bi['width'] + MIN_HORIZ_GAP
                    if bj['x'] + bj['width'] > self.SCREEN_W:
                        bj['x'] = max(0, bi['x'] - bj['width'] - MIN_HORIZ_GAP)

    def _find_spawn_y(self):
        active = [b['y'] for b in self._bricks if b['y'] > 0]
        if not active:
            return self.SCREEN_H
        lowest = max(active)
        if lowest >= self.SCREEN_H:
            return self.SCREEN_H
        return min(self.SCREEN_H, lowest + MIN_VERT_GAP)

    def _brick_speed_for_level(self):
        return BRICK_BASE_SPEED + (self._level - 1)

    def _apply_brick_speeds(self):
        spd = self._brick_speed_for_level()
        for b in self._bricks:
            if b['y'] > 0:
                b['speed'] = spd

    def _new_brick_at(self, y=None):
        size = random.randint(0, 2)
        width = SLAB_WIDTHS[size]
        vx = 0
        if self._horiz_phase:
            vx = random.choice([-2, -1, 1, 2])
        spawn_y = self._find_spawn_y() if y is None else y
        spd = self._brick_speed_for_level()
        active = [o for o in self._bricks if o['y'] > 0]
        brick = {
            'x': 0, 'y': spawn_y, 'width': width, 'speed': spd,
            'has_ball': 0, 'vx': vx, 'size': size, 'scored': 0,
        }
        for _ in range(SPAWN_X_ATTEMPTS):
            brick['x'] = random.randint(0, max(0, self.SCREEN_W - width))
            if is_valid_brick_position(brick['x'], spawn_y, width, active):
                return brick
        return None

    def _spawn_tick(self):
        self._spawn_cooldown += 1
        interval = max(SPAWN_MIN, SPAWN_BASE - self._diff_level * 2)
        if self._spawn_cooldown < interval:
            return
        active = [b for b in self._bricks if b['y'] > 0]
        if len(active) >= 8:
            self._spawn_cooldown = 0
            return
        if len(active) < 4:
            need = True
        else:
            lowest = max(b['y'] for b in active)
            need = lowest < self.SCREEN_H - 200
        if need:
            nb = self._new_brick_at()
            if nb is not None:
                self._bricks.append(nb)
        self._spawn_cooldown = 0

    def set_keys(self, pressed):
        self._keys = pressed

    def _clamp_vx(self):
        self._bvx = max(-self.MAX_VX, min(self.MAX_VX, self._bvx))

    def _trigger_flash(self, flash_type, frames=12):
        self._flash_type = flash_type
        self._flash_timer = max(self._flash_timer, frames)

    def _update_difficulty(self):
        self._play_ticks += 1
        if self._flash_timer > 0:
            self._flash_timer -= 1
            if self._flash_timer == 0:
                self._flash_type = 0

        tier = min(12, self._play_ticks // DIFF_TICK_INTERVAL)
        if tier != self._diff_level:
            self._diff_level = tier
            if tier > self._prev_diff:
                self._prev_diff = tier
                self._trigger_flash(FLASH_SPEED)

        self._gravity = min(2.0, self.GRAVITY_BASE + tier * 0.12)
        self._max_fall = min(self.MAX_FALL_MAX, self.MAX_FALL_BASE + tier * 0.55)

        if not self._horiz_phase and self._score >= HORIZ_PHASE_SCORE:
            self._horiz_phase = 1
            self._trigger_flash(FLASH_HORIZ, 16)
            for b in self._bricks:
                if b['vx'] == 0:
                    b['vx'] = random.choice([-2, -1, 1, 2])

    def _move_bricks(self):
        for b in self._bricks:
            b['has_ball'] = 0
            b['y'] -= b['speed']
            if self._horiz_phase and b['vx']:
                b['x'] += b['vx'] * 0.5
                if b['x'] < 0:
                    b['x'] = 0
                    b['vx'] = abs(b['vx'])
                elif b['x'] + b['width'] > self.SCREEN_W:
                    b['x'] = self.SCREEN_W - b['width']
                    b['vx'] = -abs(b['vx'])
            if b['y'] < -20:
                nb = self._new_brick_at()
                if nb is not None:
                    b.update(nb)
        self._separate_bricks()

    def _land_score(self, brick):
        if brick['scored']:
            return
        brick['scored'] = 1
        pts = SLAB_SCORES[brick['size']]
        self._score += pts
        old_level = self._level
        self._level = max(1, self._score // 500 + 1)
        if self._level > old_level:
            self._apply_brick_speeds()
        self._score_popup = pts
        self._score_popup_timer = 45

    def _step(self):
        if self._phase != PHASE_PLAYING or self._game_over:
            return

        import pygame
        keys = self._keys
        self._tick += 1
        if self._jump_cooldown > 0:
            self._jump_cooldown -= 1
        if self._score_popup_timer > 0:
            self._score_popup_timer -= 1

        self._update_difficulty()
        self._move_bricks()
        self._spawn_tick()

        pushing = False
        if keys and self._state == 0x00:
            if keys[pygame.K_LEFT] or keys[pygame.K_a]:
                self._bvx -= self.ACCEL_FORCE
                pushing = True
            if keys[pygame.K_RIGHT] or keys[pygame.K_d]:
                self._bvx += self.ACCEL_FORCE
                pushing = True
        if self._state == 0x00 and not pushing:
            self._bvx *= self.FRICTION

        self._clamp_vx()

        if self._state == 0x00:
            self._bvy = min(self._bvy + self._gravity, self._max_fall)
            self._by += self._bvy
            self._bx += self._bvx

            if self._bx < self.BALL_R:
                self._bx = float(self.BALL_R)
                self._bvx = abs(self._bvx) * 0.6
            elif self._bx > self.SCREEN_W - self.BALL_R:
                self._bx = float(self.SCREEN_W - self.BALL_R)
                self._bvx = -abs(self._bvx) * 0.6

            if self._by < self.DANGER_Y:
                self._lose_life()
                return
            if self._by > self.SCREEN_H + 10:
                self._lose_life()
                return

            if self._bvy >= 0:
                for i, b in enumerate(self._bricks):
                    if b['y'] <= 0:
                        continue
                    ball_bot = self._by + self.BALL_R
                    brick_top = b['y']
                    brick_bot = b['y'] + self.BRICK_H
                    ball_left = self._bx - self.BALL_R
                    ball_right = self._bx + self.BALL_R
                    if (brick_top <= ball_bot <= brick_bot + self.BALL_R and
                            ball_right >= b['x'] and ball_left <= b['x'] + b['width']):
                        self._state = 0x01
                        self._bvy = 0.0
                        self._bvx = 0.0
                        self._riding = i
                        self._riding_offset_x = self._bx - b['x']
                        b['has_ball'] = 1
                        self._by = float(b['y'] - self.BALL_R)
                        self._land_score(b)
                        break

        elif self._state == 0x01:
            if 0 <= self._riding < len(self._bricks):
                b = self._bricks[self._riding]
                if b['y'] <= 0:
                    self._lose_life()
                    return
                b['has_ball'] = 1
                self._bvy = 0.0
                self._by = float(b['y'] - self.BALL_R)
                self._bx = b['x'] + self._riding_offset_x

                pushing_lr = False
                if keys:
                    if keys[pygame.K_LEFT] or keys[pygame.K_a]:
                        self._bx -= self.ACCEL_FORCE
                        pushing_lr = True
                    if keys[pygame.K_RIGHT] or keys[pygame.K_d]:
                        self._bx += self.ACCEL_FORCE
                        pushing_lr = True
                    if (self._jump_cooldown == 0 and
                            (keys[pygame.K_SPACE] or keys[pygame.K_UP] or keys[pygame.K_w])):
                        self._launch()

                if pushing_lr:
                    ball_left = self._bx - self.BALL_R
                    ball_right = self._bx + self.BALL_R
                    if ball_left < b['x'] or ball_right > b['x'] + b['width']:
                        self._state = 0x00
                        self._riding = -1
                        b['has_ball'] = 0
                        self._bvy = max(0.5, self._gravity)

    def _launch(self):
        if self._state != 0x01:
            return
        if 0 <= self._riding < len(self._bricks):
            self._bricks[self._riding]['has_ball'] = 0
        self._state = 0x00
        self._riding = -1
        self._riding_offset_x = 0.0
        self._bvy = self.JUMP_FORCE
        self._jump_cooldown = 12

    def _lose_life(self):
        self._lives -= 1
        if 0 <= self._riding < len(self._bricks):
            self._bricks[self._riding]['has_ball'] = 0
        self._riding = -1
        self._riding_offset_x = 0.0
        self._state = 0x00
        if self._lives <= 0:
            self._lives = 0
            self._state = 0xFF
            self._game_over = True
            self._phase = PHASE_GAMEOVER
        else:
            self._bx, self._by = 512.0, 80.0
            self._bvx, self._bvy = 0.0, 0.0

    def return_to_menu(self):
        self._phase = PHASE_MENU
        self._game_over = False
        if self._state == 0xFF:
            self._state = 0x00

    def restart(self):
        self.return_to_menu()

    def get_game_state(self):
        if self._phase == PHASE_PLAYING:
            self._step()
        t = self._tick
        zf = 1 if int(self._bvy) == 0 else 0
        cf = 1 if self._bx <= 8 or self._bx >= self.SCREEN_W - 8 else 0
        sf = 1 if self._bvy > 0 else 0
        flags = (zf << 6) | (cf << 0) | (sf << 7) | (1 << 9)
        return {
            'ball_x': int(self._bx), 'ball_y': int(self._by),
            'ball_vx': int(self._bvx), 'ball_vy': int(self._bvy),
            'ball_state': self._state, 'score': self._score,
            'level': self._level, 'lives': self._lives,
            'game_phase': self._phase,
            'play_ticks': self._play_ticks,
            'diff_level': self._diff_level,
            'horiz_phase': self._horiz_phase,
            'flash_type': self._flash_type,
            'flash_timer': self._flash_timer,
            'gravity': int(self._gravity * 10),
            'max_fall': int(self._max_fall),
            'score_popup': self._score_popup if self._score_popup_timer > 0 else None,
            'ax': int(self._by) & 0xFFFF,
            'bx': int(self._bx) & 0xFFFF,
            'cx': int(self._bvy * 10) & 0xFFFF,
            'dx': self._score & 0xFFFF,
            'sp': (0xFFFE - (t % 16) * 2) & 0xFFFF,
            'flags': flags & 0xFFFF,
        }

    def get_bricks(self):
        if self._phase != PHASE_PLAYING:
            return []
        return [dict(b) for b in self._bricks if b['y'] > 0]

    def close(self):
        pass