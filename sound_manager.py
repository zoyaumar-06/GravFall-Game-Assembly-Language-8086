"""
sound_manager.py — Audio for GravFall (pygame.mixer).
"""

import os

import pygame

# Ball state from gravfall.asm (STATE_RIDING)
STATE_RIDING = 0x01

_BG_VOLUME = 0.3
_BRICK_LAND_VOLUME = 0.5


class SoundManager:
    def __init__(self):
        pygame.mixer.init(frequency=44100, size=-16, channels=2, buffer=512)
        self._root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        self._sounds_dir = os.path.join(self._root, 'assets', 'sounds')
        self._master_volume = 1.0
        self._muted = False
        self._bg_loaded = False

        self._sounds = {}
        self._load_sound('game_start', 'game_start.ogg')
        self._load_sound('level_up', 'level_up.ogg')
        self._load_sound('life_lost', 'life_lost.ogg')
        self._load_sound('game_over', 'game_over.ogg')
        self._load_sound('brick_land', 'brick_land.ogg')

        self._bg_path = os.path.join(self._sounds_dir, 'bg_music.ogg')

    def _load_sound(self, key, filename):
        path = os.path.join(self._sounds_dir, filename)
        try:
            if os.path.isfile(path):
                self._sounds[key] = pygame.mixer.Sound(path)
            else:
                print(f"[WARN] Sound file missing: {path}")
        except pygame.error as e:
            print(f"[WARN] Failed to load sound {path}: {e}")

    @property
    def muted(self):
        return self._muted

    def _effective_volume(self, base):
        if self._muted:
            return 0.0
        return base * self._master_volume

    def _play_effect(self, key, volume=1.0):
        snd = self._sounds.get(key)
        if snd is None or self._muted:
            return
        snd.set_volume(self._effective_volume(volume))
        snd.play()

    def play_bg_music(self):
        if self._muted:
            return
        try:
            if os.path.isfile(self._bg_path):
                pygame.mixer.music.load(self._bg_path)
                self._bg_loaded = True
                pygame.mixer.music.set_volume(self._effective_volume(_BG_VOLUME))
                pygame.mixer.music.play(-1)
            else:
                print(f"[WARN] Background music missing: {self._bg_path}")
        except pygame.error as e:
            print(f"[WARN] Failed to play background music: {e}")

    def play_game_start(self):
        self._play_effect('game_start')

    def play_level_up(self):
        self._play_effect('level_up')

    def play_life_lost(self):
        self._play_effect('life_lost')

    def play_game_over(self):
        pygame.mixer.music.stop()
        self._play_effect('game_over')

    def play_brick_land(self):
        self._play_effect('brick_land', _BRICK_LAND_VOLUME)

    def stop_all(self):
        pygame.mixer.music.stop()
        pygame.mixer.stop()

    def set_master_volume(self, volume):
        self._master_volume = max(0.0, min(1.0, float(volume)))
        if self._bg_loaded:
            vol = 0.0 if self._muted else self._effective_volume(_BG_VOLUME)
            pygame.mixer.music.set_volume(vol)
        for snd in self._sounds.values():
            snd.set_volume(0.0 if self._muted else self._master_volume)

    def toggle_mute(self):
        self._muted = not self._muted
        self.set_master_volume(self._master_volume)
        return self._muted