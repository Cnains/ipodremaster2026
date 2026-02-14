# -*- coding: utf-8 -*-
"""
本地音乐库：扫描目录，支持多种格式（mp3, flac, wav, ogg, m4a, aac 等），
使用 mutagen 读取标签。结构便于后续扩展流媒体（如统一 Track 接口）。
"""

import os
import re
from collections import defaultdict

# 常见无损/有损格式
AUDIO_EXT = (".mp3", ".flac", ".wav", ".ogg", ".m4a", ".aac", ".opus", ".wma", ".ape")


def _safe_string(s, default="Unknown"):
    if s is None or (isinstance(s, str) and not s.strip()):
        return default
    if isinstance(s, bytes):
        try:
            return s.decode("utf-8", errors="replace").strip() or default
        except Exception:
            return default
    return str(s).strip() or default


def _get_tag(m, *keys):
    for k in keys:
        try:
            v = m.get(k)
            if v is not None and len(v):
                return v[0]
        except Exception:
            pass
    return None


def get_artwork(path):
    """从音频文件中读取内嵌封面，返回 (bytes, mime) 或 None。"""
    if not path or not os.path.isfile(path):
        return None
    try:
        import mutagen
        # ID3 (MP3)
        try:
            from mutagen.id3 import ID3
            id3 = ID3(path)
            for frame in id3.getall("APIC"):
                return (bytes(frame.data), (frame.mime or "image/jpeg").strip())
        except Exception:
            pass
        # FLAC
        try:
            from mutagen.flac import FLAC
            flac = FLAC(path)
            if flac.pictures:
                p = flac.pictures[0]
                return (bytes(p.data), (p.mime or "image/jpeg").strip())
        except Exception:
            pass
        # MP4/M4A
        m = mutagen.File(path)
        if m is not None and hasattr(m, "get"):
            covr = m.get("\xa9covr") or (m.get("covr") if hasattr(m, "get") else None)
            if covr and len(covr):
                return (bytes(covr[0]), "image/jpeg")
    except Exception:
        pass
    return None


def read_track(path):
    """用 mutagen 读取一条音轨的元数据，失败则返回仅含 path 和文件名的 Track。"""
    name = os.path.splitext(os.path.basename(path))[0]
    track = {
        "path": path,
        "title": name,
        "artist": "Unknown",
        "album": "Unknown",
        "album_artist": None,
        "duration_sec": 0,
    }
    try:
        import mutagen
        m = mutagen.File(path, easy=True)
        if m is None:
            return track
        track["title"] = _safe_string(_get_tag(m, "title", "TIT2"), name)
        track["artist"] = _safe_string(_get_tag(m, "artist", "TPE1", "TPE2"))
        track["album"] = _safe_string(_get_tag(m, "album", "TALB"))
        track["album_artist"] = _safe_string(_get_tag(m, "albumartist", "TPE2")) or None
        if hasattr(m, "info") and m.info and getattr(m.info, "length", None) is not None:
            track["duration_sec"] = int(m.info.length)
    except Exception:
        pass
    return track


def _strip_emojis(s):
    if not s:
        return s
    pattern = re.compile(
        "["
        "\U0001F600-\U0001F64F"
        "\U0001F300-\U0001F5FF"
        "\U0001F680-\U0001F6FF"
        "\U0001F1E0-\U0001F1FF"
        "]+",
        flags=re.UNICODE,
    )
    return pattern.sub("", s).strip() or "Unknown"


class LocalLibrary:
    """本地文件音乐库：扫描目录，按艺术家、专辑、播放列表（文件夹）组织。"""

    def __init__(self, music_path):
        self.music_path = os.path.abspath(music_path)
        self._tracks = []           # 所有曲目
        self._artists = []         # 艺术家名列表
        self._albums = []         # (artist, album) 或 (None, album)
        self._playlists = []      # 按文件夹名的“播放列表”
        self._artist_to_tracks = defaultdict(list)
        self._album_to_tracks = defaultdict(list)
        self._playlist_to_tracks = defaultdict(list)

    def scan(self):
        self._tracks.clear()
        self._artists.clear()
        self._albums.clear()
        self._playlists.clear()
        self._artist_to_tracks.clear()
        self._album_to_tracks.clear()
        self._playlist_to_tracks.clear()

        if not os.path.isdir(self.music_path):
            return

        seen_paths = set()
        for root, _, files in os.walk(self.music_path, followlinks=False):
            rel = os.path.relpath(root, self.music_path)
            playlist_name = rel if rel != "." else os.path.basename(self.music_path)
            if playlist_name not in self._playlists:
                self._playlists.append(playlist_name)

            for f in files:
                low = f.lower()
                if not any(low.endswith(ext) for ext in AUDIO_EXT):
                    continue
                path = os.path.join(root, f)
                if path in seen_paths:
                    continue
                seen_paths.add(path)
                track = read_track(path)
                track["title"] = _strip_emojis(track["title"])
                track["artist"] = _strip_emojis(track["artist"])
                track["album"] = _strip_emojis(track["album"])

                self._tracks.append(track)
                artist = track["artist"]
                album = track["album"]
                key_album = (artist, album)
                if artist not in self._artist_to_tracks:
                    self._artists.append(artist)
                self._artist_to_tracks[artist].append(track)
                if key_album not in self._album_to_tracks:
                    self._albums.append(key_album)
                self._album_to_tracks[key_album].append(track)
                self._playlist_to_tracks[playlist_name].append(track)

        self._artists.sort(key=lambda x: x.lower())
        self._albums.sort(key=lambda x: (x[0] or "").lower() + "\t" + (x[1] or "").lower())
        self._playlists.sort(key=lambda x: x.lower())

    def get_all_tracks(self):
        return self._tracks

    def get_artists(self):
        return self._artists

    def get_artist_tracks(self, artist):
        return self._artist_to_tracks.get(artist, [])

    def get_albums(self):
        return self._albums

    def get_album_tracks(self, artist, album):
        return self._album_to_tracks.get((artist, album), [])

    def get_playlists(self):
        return self._playlists

    def get_playlist_tracks(self, name):
        return self._playlist_to_tracks.get(name, [])
