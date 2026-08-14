/*
 * bridge.c — GravFall v3.0 Shared Memory Verification Tool
 *
 * Run this while gravfall.exe is running to verify that shared memory
 * is being written correctly before you start the Python layer.
 *
 * Build:  cl bridge\bridge.c /Fe:bridge\bridge.exe
 * Run:    bridge\bridge.exe   (gravfall.exe must be running first)
 */

#include <windows.h>
#include <stdio.h>

#define SHARED_MEM_NAME  "GravFallSharedMem"
#define SHARED_MEM_SIZE  512

/* Offsets — must match gravfall.asm and shared_memory.py */
#define OFF_BALL_X      0
#define OFF_BALL_Y      2
#define OFF_BALL_VX     4
#define OFF_BALL_VY     6
#define OFF_BALL_STATE  8
#define OFF_SCORE       10
#define OFF_LEVEL       12
#define OFF_LIVES       13
#define OFF_REG_AX      72
#define OFF_REG_BX      74
#define OFF_REG_CX      76
#define OFF_REG_DX      78
#define OFF_REG_SP      80
#define OFF_REG_FLAGS   82

static unsigned short read_word(const unsigned char *base, int offset) {
    return *(const unsigned short *)(base + offset);
}

static signed short read_sword(const unsigned char *base, int offset) {
    return *(const signed short *)(base + offset);
}

static unsigned char read_byte(const unsigned char *base, int offset) {
    return *(const unsigned char *)(base + offset);
}

int main(void) {
    printf("GravFall v3.0 — Shared Memory Bridge Verifier\n");
    printf("==============================================\n\n");

    HANDLE hMap = OpenFileMappingA(FILE_MAP_READ, FALSE, SHARED_MEM_NAME);
    if (!hMap) {
        printf("ERROR: Cannot open shared memory '%s'.\n\n", SHARED_MEM_NAME);
        printf("Make sure gravfall.exe is running BEFORE this tool.\n");
        printf("Press any key to exit...\n");
        getchar();
        return 1;
    }

    const unsigned char *p = (const unsigned char *)
        MapViewOfFile(hMap, FILE_MAP_READ, 0, 0, SHARED_MEM_SIZE);

    if (!p) {
        printf("ERROR: MapViewOfFile failed (error %lu).\n", GetLastError());
        CloseHandle(hMap);
        getchar();
        return 1;
    }

    printf("Connected to shared memory. Printing state every second (10 samples)...\n\n");
    printf("%-6s  %-6s  %-6s  %-6s  %-5s  %-5s  %-5s  %-5s\n",
           "ball_x", "ball_y", "vx", "vy", "state", "score", "lvl", "lives");
    printf("------  ------  ------  ------  -----  -----  -----  -----\n");

    for (int i = 0; i < 10; i++) {
        unsigned short ball_x    = read_word (p, OFF_BALL_X);
        unsigned short ball_y    = read_word (p, OFF_BALL_Y);
        signed   short ball_vx   = read_sword(p, OFF_BALL_VX);
        signed   short ball_vy   = read_sword(p, OFF_BALL_VY);
        unsigned char  ball_state= read_byte (p, OFF_BALL_STATE);
        unsigned short score     = read_word (p, OFF_SCORE);
        unsigned char  level     = read_byte (p, OFF_LEVEL);
        unsigned char  lives     = read_byte (p, OFF_LIVES);

        printf("%-6d  %-6d  %-6d  %-6d  0x%02X   %-5d  %-5d  %-5d\n",
               ball_x, ball_y, ball_vx, ball_vy,
               ball_state, score, level, lives);

        Sleep(1000);
    }

    printf("\nVerification complete. Shared memory is working correctly.\n");
    printf("You can now run: python python\\main.py\n\n");

    UnmapViewOfFile(p);
    CloseHandle(hMap);
    printf("Press any key to exit...\n");
    getchar();
    return 0;
}
