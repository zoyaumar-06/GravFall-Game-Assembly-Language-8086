.386
.model flat, stdcall
option casemap:none

INCLUDE Irvine32.inc

include windows.inc
include kernel32.inc
include user32.inc
includelib kernel32.lib
includelib user32.lib

SCREEN_W      EQU 1024
SCREEN_H      EQU 768
GRAVITY_BASE  EQU 1
MAX_FALL_BASE EQU 6
MAX_FALL_MAX  EQU 18
ACCEL_FORCE   EQU 2
JUMP_FORCE    EQU -10
MAX_VX        EQU 14
MIN_VERT_GAP  EQU 90
MIN_HORIZ_GAP EQU 28
SPAWN_BASE    EQU 52
SPAWN_MIN     EQU 30
DANGER_ZONE   EQU 60
MAX_BRICKS    EQU 8
BRICK_H       EQU 12
BRICK_STRIDE  EQU 10

; Slab sizes (only these three widths exist)
SLAB_SMALL_W  EQU 60
SLAB_MED_W    EQU 100
SLAB_LARGE_W  EQU 140
SCORE_SMALL     EQU 100
SCORE_MED       EQU 50
SCORE_LARGE     EQU 20
SIZE_SMALL      EQU 0
SIZE_MED        EQU 1
SIZE_LARGE      EQU 2

; Difficulty / phase thresholds
DIFF_TICK_INTERVAL EQU 480    ; ~16s per tier at 30fps
HORIZ_PHASE_SCORE    EQU 500
FLASH_SPEED          EQU 1
FLASH_HORIZ          EQU 2
FLASH_FRAMES         EQU 12

; Ball state codes
STATE_FALLING  EQU 00h
STATE_RIDING   EQU 01h
STATE_LAUNCHED EQU 02h
STATE_DEAD     EQU 0FFh

; Brick struct byte offsets (10 bytes per brick)
BRICK_X       EQU 0    ; WORD — X position
BRICK_Y       EQU 2    ; WORD — Y position
BRICK_W       EQU 4    ; BYTE — width in pixels (from size tier)
BRICK_SPD     EQU 5    ; BYTE — upward speed per tick
BRICK_HASBALL EQU 6    ; BYTE — 1 if ball is riding this brick
BRICK_VX      EQU 7    ; BYTE — signed horizontal speed
BRICK_SIZE    EQU 8    ; BYTE — 0 small, 1 med, 2 large
BRICK_SCORED  EQU 9    ; BYTE — 1 if landing points already awarded

; Shared memory layout offsets (must match shared_memory.py)
OFF_BALL_X    EQU 0
OFF_BALL_Y    EQU 2
OFF_BALL_VX   EQU 4
OFF_BALL_VY   EQU 6
OFF_BALL_STATE EQU 8
OFF_SCORE     EQU 10
OFF_LEVEL     EQU 12
OFF_LIVES     EQU 13
OFF_BRICKS    EQU 16   ; 80 bytes (8 bricks x 10 bytes)
OFF_PLAY_TICKS EQU 96
OFF_DIFF_LEVEL EQU 98
OFF_HORIZ_PHASE EQU 99
OFF_FLASH_TYPE EQU 100
OFF_FLASH_TIMER EQU 101
OFF_GAME_PHASE EQU 102
OFF_GRAVITY   EQU 103
OFF_MAX_FALL  EQU 104
OFF_REG_AX    EQU 112
OFF_REG_BX    EQU 114
OFF_REG_CX    EQU 116
OFF_REG_DX    EQU 118
OFF_REG_SP    EQU 120
OFF_REG_FLAGS EQU 122

; Game phase codes (exported for Python menu / overlays)
PHASE_MENU     EQU 0
PHASE_PLAYING  EQU 1
PHASE_GAMEOVER EQU 2

; ── DATA SEGMENT ───────────────────────────────────────────────────────────────
.data
  ; Ball state
  ball_x        DW  512
  ball_y        DW  50
  ball_vx       DW  0
  ball_vy       DW  0
  ball_state    DB  STATE_FALLING
  ball_brick    DB  0FFh         ; 0FFh = not riding any brick

  ; Game state
  score         DW  0
  level         DB  1
  lives         DB  3
  game_over_flag DB  0
  game_phase    DB  PHASE_MENU
  tick_count    DW  1234         ; seed for pseudo-random
  play_ticks    DW  0
  diff_level    DB  0
  prev_diff     DB  0
  horiz_phase   DB  0
  gravity_curr  DB  GRAVITY_BASE
  max_fall_curr DB  MAX_FALL_BASE
  flash_type    DB  0
  flash_timer   DB  0
  spawn_cooldown DW 0

  slab_widths   DB  SLAB_SMALL_W, SLAB_MED_W, SLAB_LARGE_W
  slab_scores   DW  SCORE_SMALL, SCORE_MED, SCORE_LARGE

  ; Brick array — 10 bytes x 8 bricks = 80 bytes
  bricks        DB  80 DUP(0)

  ; Shared memory handles
  shm_name      DB  'GravFallSharedMem', 0
  shm_handle    DD  0
  shm_ptr       DD  0

; ── CODE SEGMENT ───────────────────────────────────────────────────────────────
.code

; ──────────────────────────────────────────────────────────────────────────────
main PROC
  ; Create named shared memory (512 bytes) — Python reads this
  invoke CreateFileMappingA, INVALID_HANDLE_VALUE, NULL, \
         PAGE_READWRITE, 0, 512, ADDR shm_name
  mov   [shm_handle], eax
  test  eax, eax
  jz    .shm_fail

  invoke MapViewOfFile, eax, FILE_MAP_ALL_ACCESS, 0, 0, 512
  mov   [shm_ptr], eax
  test  eax, eax
  jz    .shm_fail

  call  MENU_LOOP
  cmp   eax, 1
  je    .exit_clean

  call  INIT_GAME
  call  MAIN_LOOP

.exit_clean:
  invoke UnmapViewOfFile, [shm_ptr]
  invoke CloseHandle,     [shm_handle]
  exit

.shm_fail:
  mov eax, 1
  exit
main ENDP

; ──────────────────────────────────────────────────────────────────────────────
; INIT_GAME — Reset all state to starting values
INIT_GAME PROC
  mov  WORD PTR [ball_x],  512
  mov  WORD PTR [ball_y],  50
  mov  WORD PTR [ball_vx], 0
  mov  WORD PTR [ball_vy], 0
  mov  BYTE PTR [ball_state], STATE_FALLING
  mov  BYTE PTR [ball_brick], 0FFh
  mov  WORD PTR [score],   0
  mov  BYTE PTR [level],   1
  mov  BYTE PTR [lives],   3
  mov  BYTE PTR [game_over_flag], 0
  mov  BYTE PTR [game_phase], PHASE_PLAYING
  mov  WORD PTR [tick_count], 1234
  mov  WORD PTR [play_ticks], 0
  mov  BYTE PTR [diff_level], 0
  mov  BYTE PTR [prev_diff], 0
  mov  BYTE PTR [horiz_phase], 0
  mov  BYTE PTR [gravity_curr], GRAVITY_BASE
  mov  BYTE PTR [max_fall_curr], MAX_FALL_BASE
  mov  BYTE PTR [flash_type], 0
  mov  BYTE PTR [flash_timer], 0
  mov  WORD PTR [spawn_cooldown], 0

  ; Zero out brick array
  lea  edi, bricks
  mov  ecx, 80
  xor  eax, eax
  rep  stosb

  ; Spawn 3 starting bricks with vertical spacing
  call SPAWN_BRICK
  call SPAWN_BRICK
  call SPAWN_BRICK
  call SEPARATE_ALL_BRICKS
  ret
INIT_GAME ENDP

; ──────────────────────────────────────────────────────────────────────────────
; PSEUDO_RAND — Linear congruential generator
; Input:  CX = range (must be > 0)
; Output: AX = pseudo-random value, 0 .. range-1
; Trashes: AX, DX
PSEUDO_RAND PROC
  mov  ax, [tick_count]
  imul ax, 25173
  add  ax, 13849
  mov  [tick_count], ax
  xor  dx, dx
  div  cx
  mov  ax, dx
  ret
PSEUDO_RAND ENDP

; ──────────────────────────────────────────────────────────────────────────────
; BRICK_OVERLAPS — Check if brick at EBX overlaps any other active brick
; Output: AL = 1 if overlap, 0 if clear
BRICK_OVERLAPS PROC
  push ebx
  push ecx
  push edx
  push esi
  push edi

  mov  esi, ebx
  mov  ax, WORD PTR [esi + BRICK_Y]
  cmp  ax, 0
  je   .no

  xor  ecx, ecx
.olp:
  cmp  ecx, MAX_BRICKS
  jge  .no

  mov  eax, ecx
  imul eax, BRICK_STRIDE
  lea  ebx, bricks
  add  ebx, eax
  cmp  ebx, esi
  je   .onext

  mov  ax, WORD PTR [ebx + BRICK_Y]
  cmp  ax, 0
  je   .onext

  ; Vertical overlap test (with gap)
  mov  dx, WORD PTR [esi + BRICK_Y]
  mov  di, dx
  add  di, BRICK_H + MIN_VERT_GAP
  cmp  ax, di
  jge  .onext
  mov  di, ax
  add  di, BRICK_H + MIN_VERT_GAP
  cmp  dx, di
  jge  .onext

  ; Horizontal overlap test (with gap)
  mov  ax, WORD PTR [esi + BRICK_X]
  mov  di, ax
  movzx edx, BYTE PTR [esi + BRICK_W]
  add  di, dx
  add  di, MIN_HORIZ_GAP
  mov  dx, WORD PTR [ebx + BRICK_X]
  cmp  di, dx
  jle  .onext
  mov  di, dx
  movzx edx, BYTE PTR [ebx + BRICK_W]
  add  di, dx
  add  di, MIN_HORIZ_GAP
  mov  dx, WORD PTR [esi + BRICK_X]
  cmp  di, dx
  jle  .onext

  mov  al, 1
  jmp  .done

.onext:
  inc  ecx
  jmp  .olp

.no:
  xor  al, al
.done:
  pop  edi
  pop  esi
  pop  edx
  pop  ecx
  pop  ebx
  ret
BRICK_OVERLAPS ENDP

; ──────────────────────────────────────────────────────────────────────────────
; SEPARATE_ALL_BRICKS — Nudge overlapping slabs apart (called after moves/spawn)
SEPARATE_ALL_BRICKS PROC
  push ebx
  push ecx
  push edx
  push esi
  push edi
  mov  cl, 4
.sep_pass:
  xor  esi, esi
.pi:
  cmp  esi, MAX_BRICKS
  jge  .next_pass
  mov  eax, esi
  imul eax, BRICK_STRIDE
  lea  ebx, bricks
  add  ebx, eax
  mov  ax, WORD PTR [ebx + BRICK_Y]
  cmp  ax, 0
  je   .pi_next
  xor  edi, esi
  inc  edi
.pj:
  cmp  edi, MAX_BRICKS
  jge  .pi_next
  mov  eax, edi
  imul eax, BRICK_STRIDE
  lea  edx, bricks
  add  edx, eax
  mov  ax, WORD PTR [edx + BRICK_Y]
  cmp  ax, 0
  je   .pj_next
  ; if edx overlaps ebx, nudge edx to the right of ebx
  push ebx
  push edx
  mov  ebx, edx
  call BRICK_OVERLAPS
  pop  edx
  pop  ebx
  cmp  al, 0
  je   .pj_next
  mov  ax, WORD PTR [ebx + BRICK_X]
  movzx ecx, BYTE PTR [ebx + BRICK_W]
  add  ax, cx
  add  ax, MIN_HORIZ_GAP
  mov  WORD PTR [edx + BRICK_X], ax
  movzx ecx, BYTE PTR [edx + BRICK_W]
  add  ax, cx
  cmp  ax, SCREEN_W
  jle  .pj_next
  ; If off right edge, try placing to the left of ebx instead
  mov  ax, WORD PTR [ebx + BRICK_X]
  movzx ecx, BYTE PTR [edx + BRICK_W]
  sub  ax, cx
  sub  ax, MIN_HORIZ_GAP
  cmp  ax, 0
  jl   .pj_zero
  mov  WORD PTR [edx + BRICK_X], ax
  jmp  .pj_next
.pj_zero:
  mov  WORD PTR [edx + BRICK_X], 0
.pj_next:
  inc  edi
  jmp  .pj
.pi_next:
  inc  esi
  jmp  .pi
.next_pass:
  dec  cl
  jnz  .sep_pass
  pop  edi
  pop  esi
  pop  edx
  pop  ecx
  pop  ebx
  ret
SEPARATE_ALL_BRICKS ENDP

; ──────────────────────────────────────────────────────────────────────────────
; FIND_SPAWN_Y — Best Y for new slab (staggered below others)
; Output: AX = spawn Y
FIND_SPAWN_Y PROC
  push ebx
  push ecx
  xor  ax, ax
  xor  ecx, ecx
.fy:
  cmp  ecx, MAX_BRICKS
  jge  .done
  mov  edx, ecx
  imul edx, BRICK_STRIDE
  lea  ebx, bricks
  add  ebx, edx
  mov  dx, WORD PTR [ebx + BRICK_Y]
  cmp  dx, 0
  je   .fyn
  cmp  dx, ax
  jle  .fyn
  mov  ax, dx
.fyn:
  inc  ecx
  jmp  .fy
.done:
  cmp  ax, 0
  je   .at_bottom
  add  ax, MIN_VERT_GAP
  cmp  ax, SCREEN_H
  jle  .ok
  mov  ax, SCREEN_H
  jmp  .ok
.at_bottom:
  mov  ax, SCREEN_H
.ok:
  pop  ecx
  pop  ebx
  ret
FIND_SPAWN_Y ENDP

; ──────────────────────────────────────────────────────────────────────────────
; SPAWN_BRICK — Find an inactive slot and place a new brick at the bottom
SPAWN_BRICK PROC
  push ebx
  push edi

  xor  edi, edi            ; edi = brick index
.find:
  cmp  edi, MAX_BRICKS
  jge  .done               ; No free slot available
  mov  eax, edi
  imul eax, BRICK_STRIDE
  lea  ebx, bricks
  add  ebx, eax
  cmp  WORD PTR [ebx + BRICK_Y], 0
  je   .use_slot
  inc  edi
  jmp  .find

.use_slot:
  ; Size tier: 0=small, 1=med, 2=large (only three sizes)
  mov  cx, 3
  call PSEUDO_RAND
  mov  BYTE PTR [ebx + BRICK_SIZE], al
  movzx edi, al
  mov  al, BYTE PTR [slab_widths + edi]
  mov  BYTE PTR [ebx + BRICK_W], al

  ; Y position: stagger below highest active slab
  call FIND_SPAWN_Y
  mov  WORD PTR [ebx + BRICK_Y], ax

  ; X position: try random slots until no overlap (max 24 attempts)
  mov  edi, 24
.x_try:
  movzx ecx, BYTE PTR [ebx + BRICK_W]
  mov  eax, SCREEN_W
  sub  eax, ecx
  inc  eax
  mov  cx, ax
  jbe  .x_zero
  call PSEUDO_RAND
  jmp  .x_put
.x_zero:
  xor  eax, eax
.x_put:
  mov  WORD PTR [ebx + BRICK_X], ax
  push ebx
  call BRICK_OVERLAPS
  pop  ebx
  cmp  al, 0
  je   .x_ok
  dec  edi
  jnz  .x_try
.x_ok:

  ; Upward speed: base 2 + diff_level/2 + small rand
  movzx eax, BYTE PTR [diff_level]
  shr  eax, 1
  add  eax, 2
  mov  cx, 2
  push eax
  call PSEUDO_RAND
  pop  edx
  add  eax, edx
  cmp  al, 8
  jbe  .spd_ok
  mov  al, 8
.spd_ok:
  mov  BYTE PTR [ebx + BRICK_SPD], al

  mov  BYTE PTR [ebx + BRICK_HASBALL], 0
  mov  BYTE PTR [ebx + BRICK_SCORED], 0
  mov  BYTE PTR [ebx + BRICK_VX], 0

  cmp  BYTE PTR [horiz_phase], 1
  jne  .done
  ; Horizontal drift in advanced phase
  mov  cx, 5
  call PSEUDO_RAND
  sub  al, 2
  mov  BYTE PTR [ebx + BRICK_VX], al

.done:
  pop  edi
  pop  ebx
  ret
SPAWN_BRICK ENDP

; ──────────────────────────────────────────────────────────────────────────────
; TRACK_RIDING_BRICK — Snap ball position to ride on top of its brick
TRACK_RIDING_BRICK PROC
  push ebx

  movzx eax, BYTE PTR [ball_brick]
  cmp   al, 0FFh
  je    .lost

  imul  eax, BRICK_STRIDE
  lea   ebx, bricks
  add   ebx, eax

  cmp   WORD PTR [ebx + BRICK_Y], 0
  je    .lost              ; Brick was deactivated

  ; Ball Y = just above brick top surface (ball radius = 8)
  mov   ax, WORD PTR [ebx + BRICK_Y]
  sub   ax, 8
  mov   [ball_y], ax

  ; Drop off if the ball's horizontal span leaves the brick surface.
  mov   ax, [ball_x]
  sub   ax, 8                                ; ball left edge
  mov   dx, WORD PTR [ebx + BRICK_X]
  cmp   ax, dx
  jl    .drop
  mov   ax, [ball_x]
  add   ax, 8                                ; ball right edge
  mov   dx, WORD PTR [ebx + BRICK_X]
  movzx edi, BYTE PTR [ebx + BRICK_W]
  add   dx, edi
  cmp   ax, dx
  jg    .drop

  pop   ebx
  ret

.drop:
  mov   BYTE PTR [ebx + BRICK_HASBALL], 0
  mov   BYTE PTR [ball_state], STATE_FALLING
  mov   BYTE PTR [ball_brick], 0FFh
  pop   ebx
  ret

.lost:
  mov   BYTE PTR [ball_state], STATE_FALLING
  mov   BYTE PTR [ball_brick], 0FFh
  pop   ebx
  ret
TRACK_RIDING_BRICK ENDP

; ──────────────────────────────────────────────────────────────────────────────
; TRIGGER_GAME_OVER — Decrement lives; respawn ball or end game
TRIGGER_GAME_OVER PROC
  dec  BYTE PTR [lives]
  cmp  BYTE PTR [lives], 0
  je   .final_death

  ; Still have lives — respawn ball at top
  mov  WORD PTR [ball_x],  512
  mov  WORD PTR [ball_y],  50
  mov  WORD PTR [ball_vx], 0
  mov  WORD PTR [ball_vy], 0
  mov  BYTE PTR [ball_state], STATE_FALLING
  mov  BYTE PTR [ball_brick], 0FFh
  ret

.final_death:
  mov  BYTE PTR [ball_state], STATE_DEAD
  mov  BYTE PTR [game_over_flag], 1
  mov  BYTE PTR [game_phase], PHASE_GAMEOVER
  ret
TRIGGER_GAME_OVER ENDP

; ──────────────────────────────────────────────────────────────────────────────
; LAUNCH_BALL — Jump off the current brick (Space / Up while riding)
LAUNCH_BALL PROC
  cmp  BYTE PTR [ball_state], STATE_RIDING
  jne  .done

  movzx eax, BYTE PTR [ball_brick]
  cmp   al, 0FFh
  je    .launch
  imul  eax, BRICK_STRIDE
  lea   ebx, bricks
  add   ebx, eax
  mov   BYTE PTR [ebx + BRICK_HASBALL], 0

.launch:
  mov  BYTE PTR [ball_state], STATE_FALLING
  mov  BYTE PTR [ball_brick], 0FFh
  mov  WORD PTR [ball_vy], JUMP_FORCE
.done:
  ret
LAUNCH_BALL ENDP

; ──────────────────────────────────────────────────────────────────────────────
; CLAMP_VX — Keep horizontal speed within playable bounds
CLAMP_VX PROC
  mov  ax, [ball_vx]
  cmp  ax, MAX_VX
  jle  .check_min
  mov  ax, MAX_VX
  jmp  .save
.check_min:
  mov  dx, MAX_VX
  neg  dx
  cmp  ax, dx
  jge  .save
  mov  ax, dx
.save:
  mov  [ball_vx], ax
  ret
CLAMP_VX ENDP

; ──────────────────────────────────────────────────────────────────────────────
; UPDATE_BALL — Apply gravity, move ball, bounce off walls
UPDATE_BALL PROC
  mov  al, [ball_state]
  cmp  al, STATE_RIDING
  je   .riding

  ; Apply progressive gravity — cap at current terminal velocity
  movzx dx, BYTE PTR [gravity_curr]
  mov  ax, [ball_vy]
  add  ax, dx
  movzx dx, BYTE PTR [max_fall_curr]
  cmp  ax, dx
  jle  .no_cap
  mov  ax, dx
.no_cap:
  mov  [ball_vy], ax

  ; Move ball vertically
  mov  ax, [ball_y]
  add  ax, [ball_vy]
  mov  [ball_y], ax

  ; Move ball horizontally
  mov  ax, [ball_x]
  add  ax, [ball_vx]

  ; Bounce off left wall
  cmp  ax, 8
  jge  .check_right
  neg  WORD PTR [ball_vx]
  mov  ax, 8
.check_right:
  ; Bounce off right wall
  cmp  ax, SCREEN_W - 8
  jle  .save_x
  neg  WORD PTR [ball_vx]
  mov  ax, SCREEN_W - 8
.save_x:
  mov  [ball_x], ax

  ; Bottom boundary = game over condition
  mov  ax, [ball_y]
  cmp  ax, SCREEN_H
  jl   .friction
  mov  BYTE PTR [ball_state], STATE_DEAD
  call TRIGGER_GAME_OVER
  ret

.riding:
  ; While riding, apply horizontal movement only (Y synced after bricks move).
  mov  ax, [ball_x]
  add  ax, [ball_vx]

  ; Bounce off left wall (keep ball center inside playable area)
  cmp  ax, 8
  jge  .r_check_right
  neg  WORD PTR [ball_vx]
  mov  ax, 8
.r_check_right:
  cmp  ax, SCREEN_W - 8
  jle  .r_save_x
  neg  WORD PTR [ball_vx]
  mov  ax, SCREEN_W - 8
.r_save_x:
  mov  [ball_x], ax

  ; Friction only when the player is not actively pushing.
  invoke GetAsyncKeyState, VK_LEFT
  test  ax, 8000h
  jnz  .r_done
  invoke GetAsyncKeyState, VK_RIGHT
  test  ax, 8000h
  jnz  .r_done
  mov  ax, [ball_vx]
  imul ax, 88
  sar  ax, 7
  mov  [ball_vx], ax
.r_done:
  ret

.friction:
  ; Apply horizontal friction (multiply vx by ~0.85 each tick)
  mov  ax, [ball_vx]
  imul ax, 88
  sar  ax, 7
  mov  [ball_vx], ax
  ret
UPDATE_BALL ENDP

; ──────────────────────────────────────────────────────────────────────────────
; UPDATE_BRICKS — Move all active bricks upward each tick
UPDATE_BRICKS PROC
  push ebx
  xor  ecx, ecx

.loop:
  cmp  ecx, MAX_BRICKS
  jge  .done

  mov  eax, ecx
  imul eax, BRICK_STRIDE
  lea  ebx, bricks
  add  ebx, eax

  ; Skip inactive bricks (Y == 0)
  mov  ax, WORD PTR [ebx + BRICK_Y]
  cmp  ax, 0
  je   .next

  ; Move brick upward by its speed
  movzx edx, BYTE PTR [ebx + BRICK_SPD]
  sub  WORD PTR [ebx + BRICK_Y], dx

  ; Advanced phase: horizontal drift with wall bounce
  cmp  BYTE PTR [horiz_phase], 1
  jne  .after_horiz
  movsx eax, BYTE PTR [ebx + BRICK_VX]
  test  eax, eax
  jz   .after_horiz
  add  WORD PTR [ebx + BRICK_X], ax
  mov  ax, WORD PTR [ebx + BRICK_X]
  cmp  ax, 0
  jge  .h_chk_right
  mov  WORD PTR [ebx + BRICK_X], 0
  neg  BYTE PTR [ebx + BRICK_VX]
  jmp  .after_horiz
.h_chk_right:
  movzx edx, BYTE PTR [ebx + BRICK_W]
  add  dx, ax
  cmp  dx, SCREEN_W
  jle  .after_horiz
  mov  ax, SCREEN_W
  movzx edx, BYTE PTR [ebx + BRICK_W]
  sub  ax, dx
  mov  WORD PTR [ebx + BRICK_X], ax
  neg  BYTE PTR [ebx + BRICK_VX]
.after_horiz:

  mov  ax, WORD PTR [ebx + BRICK_Y]
  cmp  ax, 0
  jg   .check_danger

  ; Brick reached top — check if ball was on it
  cmp  BYTE PTR [ebx + BRICK_HASBALL], 1
  jne  .deactivate
  ; Ball was carried to top = game over
  mov  BYTE PTR [ball_state], STATE_DEAD
  call TRIGGER_GAME_OVER
  pop  ebx
  ret

.deactivate:
  mov  WORD PTR [ebx + BRICK_Y], 0  ; Mark slot inactive
  jmp  .next

.check_danger:
  ; Brick inside danger zone — Python shows red warning automatically
  cmp  ax, DANGER_ZONE

.next:
  inc  ecx
  jmp  .loop
  call SEPARATE_ALL_BRICKS
.done:
  pop  ebx
  ret
UPDATE_BRICKS ENDP

; ──────────────────────────────────────────────────────────────────────────────
; CHECK_COLLISION — Bounding-box collision between ball and each brick
CHECK_COLLISION PROC
  push ebx

  mov  al, [ball_state]
  cmp  al, STATE_RIDING
  je   .done               ; Already riding, skip

  ; Only land when falling downward onto a platform top.
  mov  ax, [ball_vy]
  cmp  ax, 0
  jl   .done

  xor  ecx, ecx
.loop:
  cmp  ecx, MAX_BRICKS
  jge  .done

  mov  eax, ecx
  imul eax, BRICK_STRIDE
  lea  ebx, bricks
  add  ebx, eax

  ; Skip inactive bricks
  mov  ax, WORD PTR [ebx + BRICK_Y]
  cmp  ax, 0
  je   .next

  ; ball bottom must overlap the brick top surface band.
  mov  ax, [ball_y]
  add  ax, 8
  mov  dx, WORD PTR [ebx + BRICK_Y]
  cmp  ax, dx
  jl   .next
  mov  si, dx
  add  si, BRICK_H + 8
  cmp  ax, si
  jg   .next

  ; Horizontal overlap using full ball width (radius 8).
  mov  ax, [ball_x]
  mov  si, ax
  sub  ax, 8
  add  si, 8
  mov  dx, WORD PTR [ebx + BRICK_X]
  cmp  si, dx
  jl   .next
  movzx edi, BYTE PTR [ebx + BRICK_W]
  add  dx, edi
  cmp  ax, dx
  jg   .next

  ; Collision! Snap onto the platform and ride.
  mov  BYTE PTR [ball_state], STATE_RIDING
  mov  WORD PTR [ball_vy], 0
  mov  ax, WORD PTR [ebx + BRICK_Y]
  sub  ax, 8
  mov  [ball_y], ax
  mov  BYTE PTR [ebx + BRICK_HASBALL], 1
  mov  BYTE PTR [ball_brick], cl

  ; Size-based score — once per slab until it despawns
  cmp  BYTE PTR [ebx + BRICK_SCORED], 0
  jne  .landed
  mov  BYTE PTR [ebx + BRICK_SCORED], 1
  movzx eax, BYTE PTR [ebx + BRICK_SIZE]
  shl  eax, 1
  add  ax, WORD PTR [slab_scores + eax]
  add  WORD PTR [score], ax
  ; Level tracks score bands (preserve ecx loop index)
  push ecx
  mov  ax, [score]
  mov  bx, 500
  xor  dx, dx
  div  bx
  inc  al
  mov  BYTE PTR [level], al
  pop  ecx

.landed:
  pop  ebx
  ret

.next:
  inc  ecx
  jmp  .loop
.done:
  pop  ebx
  ret
CHECK_COLLISION ENDP

; ──────────────────────────────────────────────────────────────────────────────
; CHECK_DANGER_ZONE — Ball reaching danger zone while not riding = lose life
CHECK_DANGER_ZONE PROC
  cmp  BYTE PTR [ball_state], STATE_RIDING
  je   .done
  mov  ax, [ball_y]
  cmp  ax, DANGER_ZONE
  jg   .done
  mov  BYTE PTR [ball_state], STATE_DEAD
  call TRIGGER_GAME_OVER
.done:
  ret
CHECK_DANGER_ZONE ENDP

; ──────────────────────────────────────────────────────────────────────────────
; UPDATE_DIFFICULTY — Progressive fall speed, horizontal phase, flash triggers
UPDATE_DIFFICULTY PROC
  inc  WORD PTR [play_ticks]

  ; Decay flash timer
  cmp  BYTE PTR [flash_timer], 0
  je   .no_flash_decay
  dec  BYTE PTR [flash_timer]
  jnz  .no_flash_decay
  mov  BYTE PTR [flash_type], 0
.no_flash_decay:

  ; Tier from elapsed play time (smooth steps every DIFF_TICK_INTERVAL)
  mov  ax, [play_ticks]
  mov  cx, DIFF_TICK_INTERVAL
  xor  dx, dx
  div  cx
  cmp  al, 12
  jbe  .tier_ok
  mov  al, 12
.tier_ok:
  mov  BYTE PTR [diff_level], al

  ; Gravity and terminal velocity scale with tier
  movzx eax, BYTE PTR [diff_level]
  shr  eax, 2
  add  eax, GRAVITY_BASE
  cmp  eax, 4
  jbe  .grav_ok
  mov  eax, 4
.grav_ok:
  mov  BYTE PTR [gravity_curr], al

  movzx eax, BYTE PTR [diff_level]
  add  eax, MAX_FALL_BASE
  cmp  eax, MAX_FALL_MAX
  jbe  .fall_ok
  mov  eax, MAX_FALL_MAX
.fall_ok:
  mov  BYTE PTR [max_fall_curr], al

  ; Speed-tier flash when difficulty increases
  mov  al, BYTE PTR [diff_level]
  cmp  al, BYTE PTR [prev_diff]
  je   .chk_horiz
  mov  BYTE PTR [prev_diff], al
  mov  BYTE PTR [flash_type], FLASH_SPEED
  mov  BYTE PTR [flash_timer], FLASH_FRAMES

.chk_horiz:
  cmp  BYTE PTR [horiz_phase], 1
  je   .done
  mov  ax, [score]
  cmp  ax, HORIZ_PHASE_SCORE
  jl   .done
  mov  BYTE PTR [horiz_phase], 1
  mov  BYTE PTR [flash_type], FLASH_HORIZ
  mov  BYTE PTR [flash_timer], FLASH_FRAMES + 4

.done:
  ret
UPDATE_DIFFICULTY ENDP

; ──────────────────────────────────────────────────────────────────────────────
; COUNT_ACTIVE_BRICKS — Returns AL = number of active slabs
COUNT_ACTIVE_BRICKS PROC
  push ebx
  push ecx
  xor  al, al
  xor  ecx, ecx
.ca:
  cmp  ecx, MAX_BRICKS
  jge  .cad
  mov  eax, ecx
  imul eax, BRICK_STRIDE
  lea  ebx, bricks
  add  ebx, eax
  cmp  WORD PTR [ebx + BRICK_Y], 0
  je   .can
  inc  al
.can:
  inc  ecx
  jmp  .ca
.cad:
  pop  ecx
  pop  ebx
  ret
COUNT_ACTIVE_BRICKS ENDP

; LOWEST_SLAB_Y — Returns AX = largest Y (closest to bottom), 0 if none
LOWEST_SLAB_Y PROC
  push ebx
  push ecx
  xor  ax, ax
  xor  ecx, ecx
.ly:
  cmp  ecx, MAX_BRICKS
  jge  .lyd
  mov  edx, ecx
  imul edx, BRICK_STRIDE
  lea  ebx, bricks
  add  ebx, edx
  mov  dx, WORD PTR [ebx + BRICK_Y]
  cmp  dx, 0
  je   .lyn
  cmp  dx, ax
  jle  .lyn
  mov  ax, dx
.lyn:
  inc  ecx
  jmp  .ly
.lyd:
  pop  ecx
  pop  ebx
  ret
LOWEST_SLAB_Y ENDP

; SPAWN_TIMER_TICK — Dynamic spawn interval based on difficulty and gaps
SPAWN_TIMER_TICK PROC
  inc  WORD PTR [tick_count]
  inc  WORD PTR [spawn_cooldown]

  ; Interval shrinks as difficulty rises (faster spawns at high speed)
  movzx eax, BYTE PTR [diff_level]
  shl  eax, 1
  mov  bx, SPAWN_BASE
  sub  bx, ax
  cmp  bx, SPAWN_MIN
  jge  .int_ok
  mov  bx, SPAWN_MIN
.int_ok:
  mov  ax, [spawn_cooldown]
  cmp  ax, bx
  jl   .done

  call COUNT_ACTIVE_BRICKS
  cmp  al, MAX_BRICKS
  jge  .reset_cd

  ; Always keep at least 4 slabs for continuous play
  cmp  al, 4
  jl   .do_spawn

  ; Spawn if bottom gap is too large (unfair empty space)
  call LOWEST_SLAB_Y
  cmp  ax, 0
  je   .do_spawn
  mov  bx, SCREEN_H
  sub  bx, 200
  cmp  ax, bx
  jl   .do_spawn
  jmp  .reset_cd

.do_spawn:
  call SPAWN_BRICK
  call SEPARATE_ALL_BRICKS

.reset_cd:
  mov  WORD PTR [spawn_cooldown], 0
.done:
  ret
SPAWN_TIMER_TICK ENDP

; ──────────────────────────────────────────────────────────────────────────────
; EXPORT_STATE — Write full game state to shared memory for Python to read
EXPORT_STATE PROC
  push edi
  push esi

  mov  edi, [shm_ptr]
  test edi, edi
  jz   .done

  ; Game state fields
  mov  ax, [ball_x]
  mov  WORD PTR [edi + OFF_BALL_X],     ax
  mov  ax, [ball_y]
  mov  WORD PTR [edi + OFF_BALL_Y],     ax
  mov  ax, [ball_vx]
  mov  WORD PTR [edi + OFF_BALL_VX],    ax
  mov  ax, [ball_vy]
  mov  WORD PTR [edi + OFF_BALL_VY],    ax
  mov  al, [ball_state]
  mov  BYTE PTR [edi + OFF_BALL_STATE], al
  mov  ax, [score]
  mov  WORD PTR [edi + OFF_SCORE],      ax
  mov  al, [level]
  mov  BYTE PTR [edi + OFF_LEVEL],      al
  mov  al, [lives]
  mov  BYTE PTR [edi + OFF_LIVES],      al
  mov  al, [game_phase]
  mov  BYTE PTR [edi + OFF_GAME_PHASE], al
  mov  ax, [play_ticks]
  mov  WORD PTR [edi + OFF_PLAY_TICKS], ax
  mov  al, [diff_level]
  mov  BYTE PTR [edi + OFF_DIFF_LEVEL], al
  mov  al, [horiz_phase]
  mov  BYTE PTR [edi + OFF_HORIZ_PHASE], al
  mov  al, [flash_type]
  mov  BYTE PTR [edi + OFF_FLASH_TYPE], al
  mov  al, [flash_timer]
  mov  BYTE PTR [edi + OFF_FLASH_TIMER], al
  mov  al, [gravity_curr]
  mov  BYTE PTR [edi + OFF_GRAVITY], al
  mov  al, [max_fall_curr]
  mov  BYTE PTR [edi + OFF_MAX_FALL], al

  ; Copy brick array (80 bytes)
  lea  esi, bricks
  push edi
  add  edi, OFF_BRICKS
  mov  ecx, 80
  rep  movsb
  pop  edi

  ; CPU register snapshot
  mov  WORD PTR [edi + OFF_REG_AX], ax
  mov  WORD PTR [edi + OFF_REG_BX], bx
  mov  WORD PTR [edi + OFF_REG_CX], cx
  mov  WORD PTR [edi + OFF_REG_DX], dx
  mov  WORD PTR [edi + OFF_REG_SP], sp
  pushfd
  pop  eax
  mov  WORD PTR [edi + OFF_REG_FLAGS], ax

.done:
  pop  esi
  pop  edi
  ret
EXPORT_STATE ENDP

; ──────────────────────────────────────────────────────────────────────────────
; HANDLE_INPUT — Poll keyboard with Win32 GetAsyncKeyState
; (Replaces INT 9h hook — hardware interrupts are not accessible in Win32)
HANDLE_INPUT PROC
  ; Smooth acceleration — gradual speed-up / slow-down (not instant snaps)
  invoke GetAsyncKeyState, VK_LEFT
  test  ax, 8000h
  jz    .check_right
  mov  ax, [ball_vx]
  sub  ax, ACCEL_FORCE
  mov  [ball_vx], ax
  jmp  .check_jump

.check_right:
  invoke GetAsyncKeyState, VK_RIGHT
  test  ax, 8000h
  jz    .apply_decel
  mov  ax, [ball_vx]
  add  ax, ACCEL_FORCE
  mov  [ball_vx], ax
  jmp  .check_jump

.apply_decel:
  mov  ax, [ball_vx]
  test ax, ax
  jz   .check_jump
  imul ax, 88
  sar  ax, 7
  mov  [ball_vx], ax

.check_jump:
  cmp   BYTE PTR [ball_state], STATE_RIDING
  jne   .clamp
  invoke GetAsyncKeyState, VK_SPACE
  test  ax, 1
  jnz   .do_jump
  invoke GetAsyncKeyState, VK_UP
  test  ax, 1
  jnz   .do_jump
  jmp   .clamp
.do_jump:
  call  LAUNCH_BALL

.clamp:
  call  CLAMP_VX
  ret
HANDLE_INPUT ENDP

; ──────────────────────────────────────────────────────────────────────────────
; MENU_LOOP — First screen: Start Game or Exit
; Returns EAX = 0 to start, 1 to exit the application
MENU_LOOP PROC
.menu_tick:
  mov   BYTE PTR [game_phase], PHASE_MENU
  mov   WORD PTR [ball_x],  512
  mov   WORD PTR [ball_y],  384
  mov   WORD PTR [ball_vx], 0
  mov   WORD PTR [ball_vy], 0
  mov   BYTE PTR [ball_state], STATE_FALLING
  call  EXPORT_STATE

  mov   eax, 32
  call  Delay

  ; Start Game — Enter, Space, or '1'
  invoke GetAsyncKeyState, VK_RETURN
  test  ax, 8000h
  jnz   .start
  invoke GetAsyncKeyState, VK_SPACE
  test  ax, 8000h
  jnz   .start
  invoke GetAsyncKeyState, 31h
  test  ax, 8000h
  jnz   .start

  ; Exit Game — Esc or '2'
  invoke GetAsyncKeyState, VK_ESCAPE
  test  ax, 8000h
  jnz   .exit
  invoke GetAsyncKeyState, 32h
  test  ax, 8000h
  jnz   .exit

  jmp   .menu_tick

.start:
  xor   eax, eax
  ret
.exit:
  mov   eax, 1
  ret
MENU_LOOP ENDP

; ──────────────────────────────────────────────────────────────────────────────
; MAIN_LOOP — ~30fps game loop (Sleep 32ms) for half real-time speed vs 16ms
; NOTE: Win32 user-mode cannot hook hardware INT 8h / INT 9h directly.
;       This loop plays the role of the timer ISR described in the guide.
MAIN_LOOP PROC
.tick:
  cmp  BYTE PTR [game_over_flag], 1
  je   .game_over_wait

  ; One game logic frame (bricks move before ball sync while riding)
  mov   BYTE PTR [game_phase], PHASE_PLAYING
  call  HANDLE_INPUT
  call  UPDATE_BRICKS
  call  UPDATE_BALL
  mov   al, BYTE PTR [ball_state]
  cmp   al, STATE_RIDING
  jne   .no_track
  call  TRACK_RIDING_BRICK
.no_track:
  call  CHECK_COLLISION
  call  CHECK_DANGER_ZONE
  call  UPDATE_DIFFICULTY
  call  SPAWN_TIMER_TICK
  call  EXPORT_STATE

  mov eax, 32
  call Delay                 ; Irvine32: milliseconds in EAX

  ; ESC to quit
  invoke GetAsyncKeyState, VK_ESCAPE
  test  ax, 8000h
  jnz   .quit

  jmp   .tick

.game_over_wait:
  mov   BYTE PTR [game_phase], PHASE_GAMEOVER
  call  EXPORT_STATE
  ; R key to restart
  invoke GetAsyncKeyState, 52h
  test  ax, 8000h
  jz    .check_esc_go
  call  INIT_GAME
  mov   BYTE PTR [game_over_flag], 0
  jmp   .tick

.check_esc_go:
  invoke GetAsyncKeyState, VK_ESCAPE
  test  ax, 8000h
  jz    .game_over_wait
  mov eax, 32
  call Delay
  jmp   .check_esc_go

.quit:
  ret
MAIN_LOOP ENDP

end main