# -*- coding: utf-8 -*-
"""
iPod 本地音乐播放器：界面参照 https://www.tannerv.com/ipod 屏幕部分，
PC 键盘 / 树莓派 UDP（click.c）统一输入，本地多格式播放（含 FLAC），预留流媒体扩展。
"""

import os
import sys
import json
import tkinter as tk
from tkinter import font as tkfont

# 将 frontend 所在目录加入路径
FRONTEND_DIR = os.path.dirname(os.path.abspath(__file__))
if FRONTEND_DIR not in sys.path:
    sys.path.insert(0, FRONTEND_DIR)

from input_source import load_config, UDPInputSource, KeyboardInputSource
from view_model import (
    RENDER_MENU,
    RENDER_NOW_PLAYING,
    RENDER_SETTINGS,
    RootPage,
    MenuRendering,
    NowPlayingRendering,
    SettingsRendering,
    NowPlayingPage,
)
from music.library import LocalLibrary
from music.player import get_player
from ui import ScreenFrame, MenuFrame, NowPlayingFrame, SettingsFrame, load_theme, SCREEN_W, SCREEN_H


def main():
    root_dir = os.path.dirname(FRONTEND_DIR)
    config_path = os.path.join(root_dir, "config.json")
    with open(config_path, "r", encoding="utf-8") as f:
        config = json.load(f)

    music_path = config.get("music_path", "./music")
    if not os.path.isabs(music_path):
        music_path = os.path.join(root_dir, music_path)
    theme_name = config.get("theme", "default")
    udp_enabled = config.get("udp_enabled", True)
    udp_port = config.get("udp_port", 9090)

    library = LocalLibrary(music_path)
    library.scan()
    player = get_player()

    page = RootPage(None, config, library, player)

    app = tk.Tk()
    app.title("iPod")
    app.resizable(False, False)
    app.configure(bg="#FFFFFF")
    # 固定窗口大小为320x240
    app.geometry(f"{SCREEN_W}x{SCREEN_H}")

    # 屏幕外框（固定320*240分辨率）
    theme = load_theme(theme_name)
    screen = ScreenFrame(app, theme_name=theme_name)
    screen.pack(fill="both", expand=True)
    content = screen.get_content_frame()

    menu_frame = MenuFrame(content, theme)
    now_playing_frame = NowPlayingFrame(content, theme, player)
    settings_frame = SettingsFrame(content, theme)

    def show_menu():
        menu_frame.pack(fill="both", expand=True)
        now_playing_frame.pack_forget()
        settings_frame.pack_forget()

    def show_now_playing():
        now_playing_frame.pack(fill="both", expand=True)
        menu_frame.pack_forget()
        settings_frame.pack_forget()

    def show_settings():
        settings_frame.pack(fill="both", expand=True)
        menu_frame.pack_forget()
        now_playing_frame.pack_forget()

    def update_now_playing_ui():
        track = player.get_current_track()
        cur = player.get_position_ms()
        dur = player.get_duration_ms()
        idx = player.get_current_index()
        total = player.get_playlist_length()
        now_playing_frame.update_track(track, cur, dur, idx, total)

    def on_position(current_ms, duration_ms):
        track = player.get_current_track()
        idx = player.get_current_index()
        total = player.get_playlist_length()
        now_playing_frame.update_track(track, current_ms, duration_ms, idx, total)

    player.set_on_position(on_position)

    def render():
        r = page.render()
        if r.type == RENDER_MENU:
            show_menu()
            menu_frame.set_header(r.header)
            menu_frame.set_lines(r.lines)
            screen.set_page_title(r.header)
        elif r.type == RENDER_NOW_PLAYING:
            show_now_playing()
            # 设置NowPlayingPage的frame引用
            if isinstance(page, NowPlayingPage):
                page.set_frame(now_playing_frame)
            update_now_playing_ui()
            screen.set_page_title("Now Playing")
        elif r.type == RENDER_SETTINGS:
            show_settings()
            settings_frame.set_lines(r.lines)
            screen.set_page_title("Settings")

    def on_event(name):
        nonlocal page
        if name == "up":
            page.nav_up()
            render()
        elif name == "down":
            page.nav_down()
            render()
        elif name == "select":
            next_page = page.nav_select()
            if next_page and next_page != page:
                page = next_page
                render()
        elif name == "back":
            prev = page.nav_back()
            if prev is not None:
                page = prev
                render()
        elif name == "play":
            page.nav_play()
            render()
        elif name == "next":
            page.nav_next()
            render()
        elif name == "prev":
            page.nav_prev()
            render()

    udp = UDPInputSource(port=udp_port, on_event=on_event)
    if udp_enabled:
        try:
            udp.start()
        except OSError:
            pass
    kb = KeyboardInputSource(config, on_event=on_event)

    def on_key(e):
        if kb.handle_key(e):
            return "break"  # 拦截，不传给子控件

    # 用 bind_all：焦点在内部 Frame/Label 时根窗口收不到键，必须全局捕获
    app.bind_all("<KeyPress>", on_key)
    app.focus_set()
    app.after(100, app.focus_force)

    def poll_udp():
        udp.poll()
        if page.render().type == RENDER_NOW_PLAYING:
            update_now_playing_ui()
        app.after(50, poll_udp)

    render()
    app.after(50, poll_udp)

    app.mainloop()
    udp.stop()


if __name__ == "__main__":
    main()
