# -*- coding: utf-8 -*-
"""
页面/导航模型：参照 iPod.js 的层级（主菜单 -> 子菜单 -> 正在播放），
数据来自本地库与播放器，菜单项可配置，便于后期扩展（如流媒体入口）。
"""

import os
import json

MENU_PAGE_SIZE = 6

# 渲染类型
RENDER_MENU = "menu"
RENDER_NOW_PLAYING = "now_playing"
RENDER_SETTINGS = "settings"


class LineItem:
    def __init__(self, title, line_type="normal", show_arrow=True):
        self.title = title
        self.line_type = line_type  # normal, highlight, title
        self.show_arrow = show_arrow


class MenuRendering:
    def __init__(self, header, lines, page_start=0, total_count=0):
        self.type = RENDER_MENU
        self.header = header
        self.lines = lines
        self.page_start = page_start
        self.total_count = total_count


class NowPlayingRendering:
    def __init__(self):
        self.type = RENDER_NOW_PLAYING


class SettingsRendering:
    def __init__(self, lines, page_start=0, total_count=0):
        self.type = RENDER_SETTINGS
        self.header = "Settings"
        self.lines = lines
        self.page_start = page_start
        self.total_count = total_count


class Page:
    """基类：带 header、是否有子页、返回上一页。"""

    def __init__(self, header, parent, has_sub_page=True):
        self.header = header
        self.parent = parent
        self.has_sub_page = has_sub_page

    def nav_up(self):
        return None

    def nav_down(self):
        return None

    def nav_select(self):
        return None

    def nav_back(self):
        return self.parent

    def nav_play(self):
        pass

    def nav_next(self):
        pass

    def nav_prev(self):
        pass

    def render(self):
        raise NotImplementedError


class MenuPage(Page):
    """列表页：index、page_start、total_size、page_at(index) -> Page。"""

    def __init__(self, header, parent, has_sub_page=True):
        super().__init__(header, parent, has_sub_page)
        self.index = 0
        self.page_start = 0

    def total_size(self):
        return 0

    def page_at(self, i):
        return None

    def nav_up(self):
        if self.index >= self.total_size() - 1:
            return
        if self.index >= self.page_start + MENU_PAGE_SIZE - 1:
            self.page_start += 1
        self.index += 1

    def nav_down(self):
        if self.index <= 0:
            return
        if self.index <= self.page_start:
            self.page_start = max(0, self.page_start - 1)
        self.index -= 1

    def nav_select(self):
        return self.page_at(self.index)

    def render(self):
        total = self.total_size()
        lines = []
        for i in range(self.page_start, self.page_start + MENU_PAGE_SIZE):
            if i < total:
                page = self.page_at(i)
                lt = "highlight" if i == self.index else "normal"
                title = getattr(page, "header", str(page)) if page else ""
                show_arrow = getattr(page, "has_sub_page", True) if page else False
                lines.append(LineItem(title, lt, show_arrow))
            else:
                lines.append(LineItem("", "normal", False))
        return MenuRendering(self.header, lines, self.index, total)


class RootPage(MenuPage):
    """根菜单：从 config 的 menu_items 与库状态生成子项。"""

    def __init__(self, parent, config, library, player):
        super().__init__("iPod", parent, has_sub_page=True)
        self.config = config
        self.library = library
        self.player = player
        self._menu_names = config.get("menu_items", ["Music", "Playlists", "Artists", "Albums", "Now Playing", "Settings"])
        self._pages = []

    def _visible_pages(self):
        out = []
        for name in self._menu_names:
            if name == "Music":
                out.append(("Music", lambda: MusicSubPage(self, self.config, self.library, self.player)))
            elif name == "Playlists" and self.library.get_playlists():
                out.append(("Playlists", lambda: PlaylistsListPage(self, self.library, self.player)))
            elif name == "Artists" and self.library.get_artists():
                out.append(("Artists", lambda: ArtistsListPage(self, self.library, self.player)))
            elif name == "Albums" and self.library.get_albums():
                out.append(("Albums", lambda: AlbumsListPage(self, self.library, self.player)))
            elif name == "Now Playing":
                out.append(("Now Playing", lambda: NowPlayingPage(self, self.player)))
            elif name == "Settings":
                out.append(("Settings", lambda: SettingsPage(self, self.config)))
        return out if out else [("Music", lambda: MusicSubPage(self, self.config, self.library, self.player))]

    def total_size(self):
        return len(self._visible_pages())

    def page_at(self, i):
        pages = self._visible_pages()
        if i < 0 or i >= len(pages):
            return pages[0][1]() if pages else self
        return pages[i][1]()


class MusicSubPage(MenuPage):
    """Music 子菜单：Songs, Playlists, Artists, Albums 等。"""

    def __init__(self, parent, config, library, player):
        super().__init__("Music", parent, has_sub_page=True)
        self.config = config
        self.library = library
        self.player = player

    def total_size(self):
        n = 0
        if self.library.get_playlists():
            n += 1
        if self.library.get_artists():
            n += 1
        if self.library.get_albums():
            n += 1
        if self.library.get_all_tracks():
            n += 1
        return max(n, 1)

    def page_at(self, i):
        idx = 0
        if self.library.get_playlists():
            if i == idx:
                return PlaylistsListPage(self, self.library, self.player)
            idx += 1
        if self.library.get_artists():
            if i == idx:
                return ArtistsListPage(self, self.library, self.player)
            idx += 1
        if self.library.get_albums():
            if i == idx:
                return AlbumsListPage(self, self.library, self.player)
            idx += 1
        if self.library.get_all_tracks():
            if i == idx:
                return SongsListPage(self, self.library, self.player)
            idx += 1
        return PlaylistsListPage(self, self.library, self.player) if self.library.get_playlists() else self


class PlaylistsListPage(MenuPage):
    def __init__(self, parent, library, player):
        super().__init__("Playlists", parent, has_sub_page=True)
        self.library = library
        self.player = player
        self.names = library.get_playlists()

    def total_size(self):
        return len(self.names)

    def page_at(self, i):
        if i < 0 or i >= len(self.names):
            return None
        return PlaylistDetailPage(self, self.names[i], self.library, self.player)


class ArtistsListPage(MenuPage):
    def __init__(self, parent, library, player):
        super().__init__("Artists", parent, has_sub_page=True)
        self.library = library
        self.player = player
        self.artists = library.get_artists()

    def total_size(self):
        return len(self.artists)

    def page_at(self, i):
        if i < 0 or i >= len(self.artists):
            return None
        return ArtistDetailPage(self, self.artists[i], self.library, self.player)


class AlbumsListPage(MenuPage):
    def __init__(self, parent, library, player):
        super().__init__("Albums", parent, has_sub_page=True)
        self.library = library
        self.player = player
        self.albums = library.get_albums()

    def total_size(self):
        return len(self.albums)

    def page_at(self, i):
        if i < 0 or i >= len(self.albums):
            return None
        artist, album = self.albums[i]
        return AlbumDetailPage(self, artist, album, self.library, self.player)


class SongsListPage(MenuPage):
    def __init__(self, parent, library, player):
        super().__init__("Songs", parent, has_sub_page=False)
        self.library = library
        self.player = player
        self.tracks = library.get_all_tracks()

    def total_size(self):
        return len(self.tracks)

    def page_at(self, i):
        if i < 0 or i >= len(self.tracks):
            return None
        return TrackLinePage(self, self.tracks[i], self.tracks, i, self.player)


class PlaylistDetailPage(MenuPage):
    def __init__(self, parent, name, library, player):
        super().__init__(name, parent, has_sub_page=False)
        self.library = library
        self.player = player
        self.tracks = library.get_playlist_tracks(name)

    def total_size(self):
        return len(self.tracks)

    def page_at(self, i):
        if i < 0 or i >= len(self.tracks):
            return None
        return TrackLinePage(self, self.tracks[i], self.tracks, i, self.player)


class ArtistDetailPage(MenuPage):
    def __init__(self, parent, artist, library, player):
        super().__init__(artist, parent, has_sub_page=False)
        self.library = library
        self.player = player
        self.tracks = library.get_artist_tracks(artist)

    def total_size(self):
        return len(self.tracks)

    def page_at(self, i):
        if i < 0 or i >= len(self.tracks):
            return None
        return TrackLinePage(self, self.tracks[i], self.tracks, i, self.player)


class AlbumDetailPage(MenuPage):
    def __init__(self, parent, artist, album, library, player):
        super().__init__(album, parent, has_sub_page=False)
        self.library = library
        self.player = player
        self.tracks = library.get_album_tracks(artist, album)

    def total_size(self):
        return len(self.tracks)

    def page_at(self, i):
        if i < 0 or i >= len(self.tracks):
            return None
        return TrackLinePage(self, self.tracks[i], self.tracks, i, self.player)


class TrackLinePage(Page):
    """列表中一行：显示歌曲标题，选择后进入正在播放。"""

    def __init__(self, parent, track, tracks, index, player):
        super().__init__(track.get("title", "Unknown"), parent, has_sub_page=False)
        self.track = track
        self.tracks = tracks
        self.index = index
        self.player = player

    def nav_select(self):
        self.player.set_playlist(self.tracks, self.index)
        return NowPlayingPage(self.parent, self.player)

    def render(self):
        # 返回菜单渲染，显示当前歌曲信息
        return MenuRendering(self.header, [LineItem(self.header, "highlight", False)], 0, 1)


class NowPlayingPage(Page):
    def __init__(self, parent, player):
        super().__init__("Now Playing", parent, has_sub_page=False)
        self.player = player
        self.now_playing_frame = None

    def set_frame(self, frame):
        """设置NowPlayingFrame引用"""
        self.now_playing_frame = frame

    def nav_play(self):
        self.player.toggle_play()

    def nav_next(self):
        self.player.next()

    def nav_prev(self):
        self.player.prev()

    def nav_up(self):
        if self.now_playing_frame:
            self.now_playing_frame.handle_up_down(-1)

    def nav_down(self):
        if self.now_playing_frame:
            self.now_playing_frame.handle_up_down(1)

    def nav_select(self):
        if self.now_playing_frame:
            self.now_playing_frame.handle_center_button()
        return self

    def render(self):
        return NowPlayingRendering()


class SettingsPage(MenuPage):
    def __init__(self, parent, config):
        super().__init__("Settings", parent, has_sub_page=True)
        self.config = config
        self.items = ["Theme", "Music path"]  # 可扩展

    def total_size(self):
        return len(self.items)

    def page_at(self, i):
        if i == 0:
            return ThemeSelectPage(self, self.config)
        if i == 1:
            return MusicPathPage(self, self.config)
        return None


class ThemeSelectPage(Page):
    def __init__(self, parent, config):
        super().__init__("Theme", parent, has_sub_page=False)

    def render(self):
        # 简化：仅显示当前主题，实际切换可在此扩展
        return SettingsRendering([LineItem("Theme (default)", "highlight", False)], 0, 1)


class MusicPathPage(Page):
    def __init__(self, parent, config):
        super().__init__("Music path", parent, has_sub_page=False)
        self.config = config

    def render(self):
        path = self.config.get("music_path", "")
        return SettingsRendering([LineItem(path[:20] + "..." if len(path) > 20 else path, "highlight", False)], 0, 1)
