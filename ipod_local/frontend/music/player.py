# -*- coding: utf-8 -*-
"""
播放器：多格式支持（mp3, flac, wav, ogg, m4a, aac 等），基于 python-vlc。
接口预留：当前为本地文件，后续可扩展流媒体（传入 URL 或流来源）。
Windows 上需先安装 VLC 并将安装目录加入系统 PATH（如 C:\\Program Files\\VideoLAN\\VLC）。
"""

import os
import sys
import threading

# 不在导入时加载 vlc，避免启动就报 FileNotFoundError（找不到 libvlc.dll）
_vlc_module = None
_vlc_loaded = False


def _add_vlc_to_path():
    """将VLC安装目录添加到PATH，确保能找到libvlc.dll"""
    vlc_paths = [
        r"C:\Program Files\VideoLAN\VLC",
        r"C:\Program Files (x86)\VideoLAN\VLC",
        r"C:\Program Files\VLC",
        r"C:\Program Files (x86)\VLC",
    ]
    
    for vlc_path in vlc_paths:
        if os.path.isdir(vlc_path):
            if vlc_path not in os.environ.get('PATH', ''):
                os.environ['PATH'] = vlc_path + os.pathsep + os.environ.get('PATH', '')
            return vlc_path
    return None


def _load_vlc():
    global _vlc_module, _vlc_loaded
    if _vlc_loaded:
        return _vlc_module
    _vlc_loaded = True
    
    # 尝试添加VLC路径
    vlc_path = _add_vlc_to_path()
    
    try:
        import vlc
        _vlc_module = vlc
        return vlc
    except (ImportError, FileNotFoundError, OSError) as e:
        # 如果VLC未安装，提供友好的错误提示
        if vlc_path is None:
            print("警告：未找到VLC播放器。请从 https://www.videolan.org/vlc/ 下载并安装VLC。")
        else:
            error_msg = str(e)
            if "193" in error_msg:
                print(f"警告：Python和VLC的位数不匹配！")
                print(f"  您的Python是64位的，但安装了32位VLC。")
                print(f"  请卸载32位VLC，然后安装64位VLC：")
                print(f"  下载地址：https://www.videolan.org/vlc/")
                print(f"  选择 'Installer for 64bit version'")
            else:
                print(f"警告：VLC路径 {vlc_path} 存在，但加载失败: {e}")
        return None


class Player:
    """单例播放器：播放列表 + 当前曲目 + 进度。支持本地路径，后续可支持 URL。"""

    def __init__(self):
        self._instance = None
        self._media_player = None
        self._playlist = []
        self._current_index = 0
        self._current_track = None
        self._on_position = None
        self._position_timer = None
        self._lock = threading.Lock()
        self._vlc_tried = False
        self._volume = 100  # 音量 0-100

    def _ensure_vlc(self):
        if self._vlc_tried:
            return self._media_player is not None
        self._vlc_tried = True
        vlc = _load_vlc()
        if vlc is None:
            return False
        try:
            self._instance = vlc.Instance("--no-video")
            self._media_player = self._instance.media_player_new()
            return True
        except Exception:
            return False

    def is_available(self):
        if not self._vlc_tried:
            self._ensure_vlc()
        return self._media_player is not None

    def set_playlist(self, tracks, start_index=0):
        """tracks: list of dict with 'path' (or 'url' 预留)."""
        with self._lock:
            # 检查是否是相同的播放列表和相同的索引
            is_same_playlist = (self._playlist == list(tracks))
            is_same_index = (self._current_index == start_index)
            
            self._playlist = list(tracks)
            self._current_index = max(0, min(start_index, len(self._playlist) - 1)) if self._playlist else 0
            self._current_track = self._playlist[self._current_index] if self._playlist else None
            
            # 如果是相同的播放列表和相同的索引，并且当前正在播放这首歌，则不做任何操作
            if is_same_playlist and is_same_index and self.is_playing():
                return
            
            # 如果是相同的播放列表但不同的索引，则只切换到新的索引而不重新加载
            if is_same_playlist and not is_same_index:
                self.stop()
                self.load_current()
                self.play()
                return
        
        # 停止当前播放，加载并播放新选择的曲目
        self.stop()
        self.load_current()
        self.play()

    def get_playlist(self):
        return self._playlist

    def get_current_index(self):
        return self._current_index

    def get_current_track(self):
        return self._current_track

    def get_playlist_length(self):
        return len(self._playlist)

    def _get_uri(self, track):
        if not track:
            return None
        path = track.get("path")
        if path and os.path.isfile(path):
            return path
        return track.get("url")

    def load_current(self):
        if not self._ensure_vlc():
            return
        track = self._current_track
        uri = self._get_uri(track)
        if not uri:
            return
        try:
            media = self._instance.media_new(uri)
            self._media_player.set_media(media)
            self._start_position_callback()
        except Exception:
            pass

    def play(self):
        if not self._ensure_vlc():
            return
        if self._media_player.get_media() is None and self._current_track:
            self.load_current()
        try:
            self._media_player.play()
        except Exception:
            pass

    def pause(self):
        if self._ensure_vlc() and self._media_player:
            try:
                self._media_player.pause()
            except Exception:
                pass

    def toggle_play(self):
        if not self._ensure_vlc():
            return
        try:
            if self._media_player.is_playing():
                self._media_player.pause()
            else:
                self._media_player.play()
        except Exception:
            pass

    def stop(self):
        if self._media_player:
            try:
                self._media_player.stop()
            except Exception:
                pass
        self._stop_position_callback()

    def is_playing(self):
        return self._ensure_vlc() and self._media_player and self._media_player.is_playing()

    def next(self):
        with self._lock:
            if not self._playlist:
                return
            self._current_index = (self._current_index + 1) % len(self._playlist)
            self._current_track = self._playlist[self._current_index]
        self.stop()
        self.load_current()
        self.play()

    def prev(self):
        with self._lock:
            if not self._playlist:
                return
            # 若播放超过 3 秒则回到当前曲目开头，否则上一曲
            try:
                pos = self._media_player.get_time() if (self._ensure_vlc() and self._media_player) else 0
                if pos is not None and pos > 3000:
                    self._media_player.set_time(0)
                    return
            except Exception:
                pass
            self._current_index = (self._current_index - 1) % len(self._playlist)
            self._current_track = self._playlist[self._current_index]
        self.stop()
        self.load_current()
        self.play()

    def play_index(self, index):
        if index < 0 or index >= len(self._playlist):
            return
        with self._lock:
            self._current_index = index
            self._current_track = self._playlist[index]
        self.stop()
        self.load_current()
        self.play()

    def get_position_ms(self):
        if not self._media_player:
            return 0
        try:
            t = self._media_player.get_time()
            return t or 0
        except Exception:
            return 0

    def get_duration_ms(self):
        if not self._media_player:
            track = self._current_track
            if track and track.get("duration_sec"):
                return track["duration_sec"] * 1000
            return 0
        try:
            t = self._media_player.get_length()
            return t or 0
        except Exception:
            return self._current_track.get("duration_sec", 0) * 1000 if self._current_track else 0

    def set_on_position(self, callback):
        """callback(current_ms, duration_ms) 用于更新进度条。"""
        self._on_position = callback

    def _start_position_callback(self):
        self._stop_position_callback()
        if not self._on_position:
            return

        def tick():
            if not self._media_player or not self._on_position:
                return
            try:
                cur = self._media_player.get_time() or 0
                length = self._media_player.get_length() or 0
                if length <= 0 and self._current_track and self._current_track.get("duration_sec"):
                    length = self._current_track["duration_sec"] * 1000
                self._on_position(cur, length)
            except Exception:
                pass
            self._position_timer = threading.Timer(0.25, tick)
            self._position_timer.daemon = True
            self._position_timer.start()

        self._position_timer = threading.Timer(0.25, tick)
        self._position_timer.daemon = True
        self._position_timer.start()

    def _stop_position_callback(self):
        if self._position_timer:
            try:
                self._position_timer.cancel()
            except Exception:
                pass
            self._position_timer = None

    def seek(self, position_ms):
        """跳转到指定位置（毫秒）"""
        if not self._media_player:
            return
        try:
            self._media_player.set_time(position_ms)
        except Exception:
            pass

    def get_volume(self):
        """获取当前音量（0-100）"""
        return self._volume

    def set_volume(self, volume):
        """设置音量（0-100）"""
        volume = max(0, min(100, volume))
        self._volume = volume
        if self._ensure_vlc() and self._media_player:
            try:
                self._media_player.audio_set_volume(volume)
            except Exception:
                pass


# 全局单例，供 UI 与 view_model 使用
_player = Player()


def get_player():
    return _player
