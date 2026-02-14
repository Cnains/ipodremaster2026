# -*- coding: utf-8 -*-
"""
iPod.js 风格屏幕界面：白底、黑边、圆角；列表页 + 正在播放页。
参照 https://www.tannerv.com/ipod 的屏幕部分，不沿用 Sample 绿黑风格。
"""

import io
import tkinter as tk
from tkinter import font as tkfont
import os
from .theme import load_theme, get_screen_theme, get_list_theme, get_now_playing_theme

# 屏幕尺寸（与网页版比例接近，可缩放）
SCREEN_W = 320
SCREEN_H = 240


def _truncate(s, max_len=18):
    if not s:
        return ""
    s = str(s).strip()
    return s if len(s) <= max_len else s[: max_len - 3] + "..."


class ScrollingLabel(tk.Canvas):
    """支持文本滚动的Canvas组件，实现真正的像素级滚动"""
    def __init__(self, parent, **kwargs):
        # 提取Canvas支持的参数
        canvas_kwargs = {}
        text_kwargs = {}
        
        # Canvas支持的参数
        canvas_params = ['width', 'height', 'bg', 'background', 'highlightthickness', 'bd', 'borderwidth', 'relief', 'cursor']
        
        for key, value in kwargs.items():
            if key in canvas_params:
                canvas_kwargs[key] = value
            elif key == 'fg':
                # 将fg映射为fill（Canvas的文本颜色）
                text_kwargs['fill'] = value
            else:
                # 保存为文本绘制参数
                text_kwargs[key] = value
        
        super().__init__(parent, **canvas_kwargs)
        self.original_text = ""
        self.pixel_offset = 0.0  # 像素偏移量（浮点数，支持高精度）
        self.scroll_interval = 33  # 30fps刷新率（约33ms）
        self.scroll_step = 0.5  # 每次滚动的像素数（浮点数）
        self.scroll_gap = 20  # 滚动时的间隙（像素）
        self.display_width = 0  # 显示宽度（像素）
        self.scroll_timer = None
        self.pause_timer = None  # 暂停计时器
        self.is_paused = False  # 是否处于暂停状态
        self.text_width = 0  # 文本宽度（像素）
        self.text_len = 0  # 原文长度
        self.char_width = 8.0  # 平均字符宽度（像素）
        self.text_id = None  # Canvas文本对象ID
        self.text_kwargs = text_kwargs  # 保存文本绘制参数
        self._pending_text = None  # 待处理的文本（防止无限递归）
        
        # 设置Canvas属性
        self.configure(highlightthickness=0, bd=0)
        
        # 确保Canvas有最小高度
        self.bind('<Configure>', self._on_resize)
        
        # 确保Canvas有初始高度
        self.update_idletasks()
        height = self.winfo_height()
        if height <= 1:
            self.configure(height=30)  # 增加最小高度到30
    
    def _on_resize(self, event):
        """处理Canvas大小变化"""
        if self.original_text:
            self._draw_text(self.original_text, 0)
    
    def set_text(self, text):
        """设置文本并自动处理滚动"""
        # 防止无限递归
        if text == self.original_text:
            return
        
        self.original_text = text
        self._pending_text = None
        self.pixel_offset = 0.0
        self.is_paused = False
        self.text_len = len(text)
        
        # 停止当前滚动和暂停
        if self.scroll_timer:
            self.after_cancel(self.scroll_timer)
            self.scroll_timer = None
        if self.pause_timer:
            self.after_cancel(self.pause_timer)
            self.pause_timer = None
        
        # 检查文本是否需要滚动
        self.update_idletasks()  # 确保获取正确的宽度
        self.text_width = self.font.measure(text) if hasattr(self, 'font') else len(text) * 8
        self.display_width = self.winfo_width()
        
        # 如果Canvas还没有完成布局，延迟检查（只延迟一次）
        if self.display_width <= 1:
            if self._pending_text is None:
                self._pending_text = text
                self.after(50, lambda: self.set_text(text))
            return
        
        # 计算平均字符宽度
        if self.text_len > 0:
            self.char_width = self.text_width / self.text_len
        else:
            self.char_width = 8.0
        
        # 计算滚动步长：一秒移动2个字符长度
        # 30fps，每帧移动 = (2 * char_width) / 30 = char_width / 15
        self.scroll_step = self.char_width / 15.0
        
        # 清除旧文本
        if self.text_id:
            self.delete(self.text_id)
            self.text_id = None
        
        if self.text_width > self.display_width - 20:  # 留有一些边距
            # 需要滚动，开始动画
            self._start_scrolling()
        else:
            # 不需要滚动，直接显示
            self.after(100, lambda: self._draw_text(text, 0))
    
    def _draw_text(self, text, x_offset):
        """在指定位置绘制文本"""
        font = self.text_kwargs.get('font')
        if font is None:
            # 如果没有字体，使用默认字体
            font = tkfont.Font(size=12)
        
        # 直接传递参数，避免**kwargs的问题
        text_color = self.text_kwargs.get('fill', 'black')
        
        # 计算y位置：根据Canvas高度和字体大小动态调整
        canvas_height = self.winfo_height()
        font_height = font.metrics("linespace")
        y_offset = max(0, (canvas_height - font_height) // 2)
        
        # 如果文本对象已存在，更新位置；否则创建新对象
        if self.text_id:
            # 更新文本位置和内容
            self.coords(self.text_id, x_offset, y_offset)
            self.itemconfigure(self.text_id, text=text)
        else:
            # 创建新文本对象
            self.text_id = self.create_text(x_offset, y_offset, text=text, fill=text_color, font=font, anchor="nw")
    
    def _calculate_scroll_params(self):
        """计算滚动参数，确保总宽度能被scroll_step整除"""
        # 计算需要的gap_width，使得（text_width + gap_width）能被scroll_step整除
        # 目标：找到最小的gap_width >= self.scroll_gap，使得（text_width + gap_width）是scroll_step的整数倍
        remainder = self.text_width % self.scroll_step
        if remainder == 0:
            # 已经能整除，使用原始gap
            gap_width = self.scroll_gap
        else:
            # 计算需要增加的宽度
            needed = self.scroll_step - remainder
            # 确保gap_width >= self.scroll_gap
            gap_width = max(self.scroll_gap, self.scroll_gap + needed)
        
        # 计算需要的空格数
        self.gap_chars = int(gap_width / self.char_width)
        
        # 重新计算实际的gap_width（使用整数个空格）
        actual_gap_width = self.gap_chars * self.char_width
        
        # 计算总宽度（确保能被scroll_step整除）
        total_width = self.text_width + actual_gap_width
        
        # 计算总帧数（整数）
        self.total_frames = int(total_width / self.scroll_step)
        
        # 构建滚动文本：原文 + 间隙 + 原文
        self.scroll_text = self.original_text + " " * self.gap_chars + self.original_text
        
        return total_width
    
    def _scroll_step(self):
        """执行一步滚动"""
        # 增加帧计数（整数）
        self.frame_count += 1
        
        # 计算当前偏移（浮点数）
        self.pixel_offset = -(self.frame_count * self.scroll_step)
        
        # 当完成一整圈时重置
        if self.frame_count >= self.total_frames:
            self._reset_scroll()
            return False
        
        # 在像素偏移位置绘制文本
        self._draw_text(self.scroll_text, self.pixel_offset)
        
        return True
    
    def _reset_scroll(self):
        """重置滚动状态"""
        self.frame_count = 0
        self.pixel_offset = 0.0
        self._pause_and_resume()
    
    def _scroll_loop(self):
        """滚动循环"""
        if self.is_paused:
            return
        
        # 执行一步滚动
        should_continue = self._scroll_step()
        
        if should_continue:
            # 继续滚动
            self.scroll_timer = self.after(self.scroll_interval, self._scroll_loop)
    
    def _start_scrolling(self):
        """开始滚动动画"""
        self.is_paused = False
        self.pixel_offset = 0.0
        
        # 计算滚动参数
        self._calculate_scroll_params()
        
        # 初始化帧计数器（整数）
        self.frame_count = 0
        
        # 先绘制第一次文本（在处理偏移前）
        self._draw_text(self.scroll_text, 0)
        
        # 开始滚动循环
        self._scroll_loop()
    
    def _pause_and_resume(self):
        """暂停一段时间后继续滚动"""
        self.is_paused = True
        pause_duration = 1000  # 暂停1秒
        
        def resume():
            self.is_paused = False
            self._start_scrolling()
        
        self.pause_timer = self.after(pause_duration, resume)
    
    def configure(self, **kwargs):
        """配置ScrollingLabel的属性"""
        canvas_kwargs = {}
        
        # Canvas支持的参数
        canvas_params = ['width', 'height', 'bg', 'background', 'highlightthickness', 'bd', 'borderwidth', 'relief', 'cursor']
        
        for key, value in kwargs.items():
            if key in canvas_params:
                canvas_kwargs[key] = value
            elif key == 'fg':
                # 将fg映射为fill（Canvas的文本颜色）
                self.text_kwargs['fill'] = value
            else:
                # 保存为文本绘制参数
                self.text_kwargs[key] = value
        
        # 调用Canvas的configure方法（包括bg）
        super().configure(**canvas_kwargs)
        
        # 如果设置了背景色，强制刷新Canvas
        if 'bg' in kwargs or 'background' in kwargs:
            self.update()
        
        # 重新绘制文本（如果存在）
        if self.original_text:
            if self.scroll_timer:
                # 如果正在滚动，更新当前文本的颜色
                if self.text_id:
                    text_color = self.text_kwargs.get('fill', 'black')
                    self.itemconfig(self.text_id, fill=text_color)
            else:
                # 如果没有滚动，重新绘制文本
                self._draw_text(self.original_text, self.pixel_offset)
        
        # 确保文字颜色立即更新
        if 'fg' in kwargs and self.text_id:
            self.itemconfig(self.text_id, fill=self.text_kwargs.get('fill', 'black'))


class ScreenFrame(tk.Frame):
    """外框：直接显示内容，无黑边圆角。"""

    def __init__(self, parent, theme_name="default", **kwargs):
        super().__init__(parent, **kwargs)
        self.theme = load_theme(theme_name)
        scr = get_screen_theme(self.theme)
        self.bg = scr.get("background", "#FFFFFF")
        self.configure(bg=self.bg)
        
        # 顶部灰色填充区域（16px高度）
        self.top_bar = tk.Frame(self, bg="#E1E1E2", height=16)
        self.top_bar.pack(fill="x", side="top")
        self.top_bar.pack_propagate(False)
        
        # 页面标题标签
        self.page_title = tk.Label(
            self.top_bar,
            text="",
            font=tkfont.Font(size=10),
            fg="#212426",
            bg="#E1E1E2",
            anchor="w"
        )
        self.page_title.pack(fill="x", padx=5)
        
        self.inner = tk.Frame(self, bg=self.bg, highlightthickness=0)
        self.inner.pack(fill="both", expand=True)

    def get_content_frame(self):
        return self.inner
    
    def set_page_title(self, text):
        """设置页面标题"""
        self.page_title.configure(text=text)


class MenuFrame(tk.Frame):
    """列表屏：标题栏 + 可滚动列表项（iPod 经典列表样式）。"""

    def __init__(self, parent, theme, **kwargs):
        super().__init__(parent, **kwargs)
        self.theme = theme
        lst = get_list_theme(theme)
        self.bg = get_screen_theme(theme).get("background", "#FFFFFF")
        self.configure(bg=self.bg)
        self.item_height = lst.get("item_height", 32)
        self.header_height = lst.get("header_height", 28)
        font_family = lst.get("font_family", "Helvetica")
        font_size = lst.get("font_size", 14)
        header_size = lst.get("header_font_size", 14)
        self.text_color = lst.get("text_color", "#212426")
        self.header_color = lst.get("header_color", "#212426")
        self.highlight_bg = lst.get("highlight_bg", "#5CA4E0")
        self.highlight_text = lst.get("highlight_text", "#FFFFFF")

        self.font = tkfont.Font(family=font_family, size=font_size)
        self.header_font = tkfont.Font(family=font_family, size=header_size)

        self.header_label = ScrollingLabel(
            self,
            text="",
            font=self.header_font,
            fg=self.header_color,
            bg=self.bg,
            anchor="w"
        )
        self.header_label.font = self.header_font
        self.header_label.pack(fill="x", padx=(10, 8), pady=(6, 2))

        self.list_container = tk.Frame(self, bg=self.bg)
        self.list_container.pack(fill="both", expand=True, padx=(8, 0))
        self.labels = []
        for _ in range(6):
            lb = ScrollingLabel(
                self.list_container,
                text="",
                font=self.font,
                fg=self.text_color,
                bg=self.bg,
                anchor="w"
            )
            lb.font = self.font
            self.labels.append(lb)

    def set_header(self, text):
        self.header_label.set_text(text)

    def set_lines(self, lines):
        # 先重置所有标签的状态
        for lb in self.labels:
            lb.configure(fg=self.text_color, bg=self.bg)
        
        # 然后设置新的文本和状态
        for i, lb in enumerate(self.labels):
            if i < len(lines):
                line = lines[i]
                if line.line_type == "highlight":
                    lb.configure(fg=self.highlight_text, bg=self.highlight_bg)
                else:
                    lb.configure(fg=self.text_color, bg=self.bg)
                lb.set_text(line.title)
                lb.pack(fill="x", padx=(10, 8), pady=(0, 2))
            else:
                lb.set_text("")
                lb.pack(fill="x", padx=(10, 8), pady=(0, 2))


class NowPlayingFrame(tk.Frame):
    """正在播放屏：封面区 + 标题/艺术家/专辑 + 进度条/音量条/选择进度（iPod.js now_playing 风格）。"""

    # 状态常量
    STATE_PROGRESS_DISPLAY = "progress_display"
    STATE_VOLUME_CONTROL = "volume_control"
    STATE_SEEK_PROGRESS = "seek_progress"

    def __init__(self, parent, theme, player=None, **kwargs):
        super().__init__(parent, **kwargs)
        self.theme = theme
        self.player = player
        np = get_now_playing_theme(theme)
        self.bg = get_screen_theme(theme).get("background", "#FFFFFF")
        self.configure(bg=self.bg)
        self.title_size = np.get("title_size", 15)
        self.subtitle_size = np.get("subtitle_size", 13)
        self.subtitle_color = np.get("subtitle_color", "#757778")
        self.progress_height = np.get("progress_height", 12)
        self.progress_color = np.get("progress_color", "#5CA4E0")
        self.time_font_size = np.get("time_font_size", 12)

        self.title_font = tkfont.Font(size=self.title_size, weight="bold")
        self.subtitle_font = tkfont.Font(size=self.subtitle_size)
        self.time_font = tkfont.Font(size=self.time_font_size)

        # 状态管理
        self.current_state = self.STATE_PROGRESS_DISPLAY
        self.volume = player.get_volume() if player else 50  # 音量 0-100
        self.seek_position = 0  # 选择进度的位置（百分比）
        self.seek_modified = False  # 是否修改过seek位置
        self.current_progress_pct = 0.0  # 当前播放进度百分比
        self.idle_timer = None  # 3秒无操作定时器
        self.last_action_time = None  # 最后操作时间

        # 使用Canvas绘制NowPlaying页面内容
        self.content_canvas = tk.Canvas(self, bg=self.bg, highlightthickness=0)
        self.content_canvas.pack(fill="both", expand=True)
        
        # 专辑封面显示
        self._artwork_photo = None
        self._current_artwork_path = None
        self.artwork_label = tk.Label(
            self.content_canvas, 
            text="♪", 
            font=tkfont.Font(size=48),
            fg="#636567", 
            bg=self.bg
        )
        self.artwork_label.place(x=15, y=35, width=130, height=130)
        
        # 使用ScrollingLabel显示文本
        self.track_label = ScrollingLabel(
            self.content_canvas, text="", font=tkfont.Font(size=12, weight="bold"), fg="#212426", bg=self.bg, anchor="w"
        )
        self.track_label.font = tkfont.Font(size=12, weight="bold")
        self.track_label.place(x=160, y=37, width=160, height=18)
        
        self.artist_label = ScrollingLabel(
            self.content_canvas, text="", font=tkfont.Font(size=11), fg="#757778", bg=self.bg, anchor="w"
        )
        self.artist_label.font = tkfont.Font(size=11)
        self.artist_label.place(x=160, y=55, width=160, height=18)
        
        self.album_label = ScrollingLabel(
            self.content_canvas, text="", font=tkfont.Font(size=11), fg="#757778", bg=self.bg, anchor="w"
        )
        self.album_label.font = tkfont.Font(size=11)
        self.album_label.place(x=160, y=73, width=160, height=18)
        
        # X of Y信息文本ID
        self.context_text_id = None
        
        # 底部容器（用于切换不同状态）
        self.bottom_container = tk.Frame(self.content_canvas, bg=self.bg)
        self.bottom_container.place(x=0, y=140, relwidth=1, relheight=1)

        # 创建三个状态的组件
        self._create_progress_display()
        self._create_volume_control()
        self._create_seek_progress()

        # 初始显示进度条
        self._show_state(self.STATE_PROGRESS_DISPLAY, animate=False)

    def _create_progress_display(self):
        """创建进度条显示组件"""
        # 进度条（左上角在58,205，大小204x15）
        self.progress_bg = tk.Canvas(
            self.content_canvas,
            bg="#E1E1E2",
            highlightthickness=0,
            height=15,
        )
        self.progress_bg.place(x=58, y=190, width=204, height=15)
        self.progress_fill_id = self.progress_bg.create_rectangle(
            0, 0, 0, 15, fill=self.progress_color, outline=""
        )

        # 时间显示（左侧x=20，右侧x=270）
        self.elapsed_label = tk.Label(
            self.content_canvas, text="0:00", font=tkfont.Font(size=10), fg="#636567", bg=self.bg
        )
        self.elapsed_label.place(x=20, y=190)
        
        self.remaining_label = tk.Label(
            self.content_canvas, text="-0:00", font=tkfont.Font(size=10), fg="#636567", bg=self.bg
        )
        self.remaining_label.place(x=270, y=190)

    def _create_volume_control(self):
        """创建音量控制组件"""
        # 音量条（左上角在58,205，大小204x15）
        self.volume_bg = tk.Canvas(
            self.content_canvas,
            bg="#E1E1E2",
            highlightthickness=0,
            height=15,
        )
        self.volume_bg.place(x=58, y=190, width=204, height=15)
        self.volume_fill_id = self.volume_bg.create_rectangle(
            0, 0, 0, 15, fill=self.progress_color, outline=""
        )

    def _create_seek_progress(self):
        """创建选择进度组件"""
        # 进度条（左上角在58,205，大小204x15）
        self.seek_bg = tk.Canvas(
            self.content_canvas,
            bg="#E1E1E2",
            highlightthickness=0,
            height=15,
        )
        self.seek_bg.place(x=58, y=190, width=204, height=15)
        
        # 灰色进度条（显示当前播放进度）
        self.seek_fill_id = self.seek_bg.create_rectangle(
            0, 0, 0, 15, fill="#B0B0B0", outline=""
        )
        
        # 指针（圆形指示器）
        self.seek_indicator_id = self.seek_bg.create_oval(
            0, 0, 0, 0, fill="#FFFFFF", outline="#5CA4E0", width=2
        )
        
        # 时间显示（左侧x=20，右侧x=270）
        self.seek_elapsed_label = tk.Label(
            self.content_canvas,
            text="0:00",
            font=tkfont.Font(size=10),
            fg="#636567",
            bg=self.bg
        )
        self.seek_elapsed_label.place(x=20, y=190)
        
        self.seek_remaining_label = tk.Label(
            self.content_canvas,
            text="-0:00",
            font=tkfont.Font(size=10),
            fg="#636567",
            bg=self.bg
        )
        self.seek_remaining_label.place(x=270, y=190)

    def _show_state(self, state, animate=True):
        """显示指定状态的组件"""
        if state == self.current_state and animate:
            return
        
        old_state = self.current_state
        self.current_state = state
        
        if not animate:
            # 不需要动画，直接切换
            self._switch_state(state)
            return
        
        # 需要动画，执行滑入滑出效果
        self._animate_state_transition(old_state, state)
    
    def _switch_state(self, state):
        """直接切换状态（无动画）"""
        # 隐藏所有组件
        self.progress_bg.place_forget()
        self.elapsed_label.place_forget()
        self.remaining_label.place_forget()
        self.volume_bg.place_forget()
        self.seek_bg.place_forget()
        self.seek_elapsed_label.place_forget()
        self.seek_remaining_label.place_forget()
        
        # 显示新组件
        if state == self.STATE_PROGRESS_DISPLAY:
            self.progress_bg.place(x=58, y=190, width=204, height=15)
            self.elapsed_label.place(x=20, y=190)
            self.remaining_label.place(x=270, y=190)
            # 更新进度条显示
            if hasattr(self, '_current_duration_ms') and self._current_duration_ms:
                w = self.progress_bg.winfo_width()
                if w > 1:
                    self.progress_bg.coords(self.progress_fill_id, 0, 0, int(w * self.current_progress_pct), 15)
        elif state == self.STATE_VOLUME_CONTROL:
            self.volume_bg.place(x=58, y=190, width=204, height=15)
            self._update_volume_display()
        elif state == self.STATE_SEEK_PROGRESS:
            self.seek_bg.place(x=58, y=190, width=204, height=15)
            self.seek_elapsed_label.place(x=20, y=190)
            self.seek_remaining_label.place(x=270, y=190)
            self._update_seek_display()
        
        # 重置3秒无操作定时器
        self._reset_idle_timer()
    
    def _animate_state_transition(self, old_state, new_state):
        """执行状态切换的过渡动画"""
        # 获取旧组件和新组件
        old_components = self._get_state_components(old_state)
        new_components = self._get_state_components(new_state)
        
        if not old_components or not new_components:
            self._switch_state(new_state)
            return
        
        # 获取容器宽度
        container_width = self.content_canvas.winfo_width()
        if container_width <= 1:
            self.content_canvas.update_idletasks()
            container_width = self.content_canvas.winfo_width()
        
        # 执行滑入滑出动画
        self._slide_animation(old_components, new_components, container_width)
    
    def _get_state_components(self, state):
        """获取指定状态对应的所有组件"""
        if state == self.STATE_PROGRESS_DISPLAY:
            return {
                'bg': self.progress_bg,
                'elapsed': self.elapsed_label,
                'remaining': self.remaining_label
            }
        elif state == self.STATE_VOLUME_CONTROL:
            return {
                'bg': self.volume_bg
            }
        elif state == self.STATE_SEEK_PROGRESS:
            return {
                'bg': self.seek_bg,
                'elapsed': self.seek_elapsed_label,
                'remaining': self.seek_remaining_label
            }
        return None
    
    def _slide_animation(self, old_components, new_components, container_width):
        """执行滑入滑出动画"""
        animation_steps = 10
        step_delay = 20
        step_size = container_width / animation_steps
        
        def animate_step(step):
            if step >= animation_steps:
                # 动画完成，切换到新状态
                self._switch_state(self.current_state)
                return
            
            # 计算当前位置
            old_x = -step * step_size
            new_x = container_width - step * step_size
            
            # 更新旧组件位置（向左滑动）
            for component in old_components.values():
                if hasattr(component, 'place_info'):
                    info = component.place_info()
                    if 'x' in info and 'y' in info:
                        original_x = int(info['x'])
                        original_y = int(info['y'])
                        component.place(x=original_x + old_x, y=original_y)
            
            # 更新新组件位置（从右边滑入）
            for component in new_components.values():
                if hasattr(component, 'place_info'):
                    info = component.place_info()
                    if 'x' in info and 'y' in info:
                        original_x = int(info['x'])
                        original_y = int(info['y'])
                        component.place(x=original_x + new_x, y=original_y)
            
            # 继续动画
            self.after(step_delay, lambda: animate_step(step + 1))
        
        # 开始动画
        animate_step(0)

    def _reset_idle_timer(self):
        """重置3秒无操作定时器"""
        if self.idle_timer:
            self.after_cancel(self.idle_timer)
            self.idle_timer = None
        
        if self.current_state != self.STATE_PROGRESS_DISPLAY:
            self.idle_timer = self.after(3000, self._on_idle_timeout)

    def _on_idle_timeout(self):
        """3秒无操作超时，切换回进度条显示"""
        self.idle_timer = None
        self._show_state(self.STATE_PROGRESS_DISPLAY, animate=True)

    def handle_center_button(self):
        """处理centerbutton按下，切换状态"""
        if self.current_state == self.STATE_PROGRESS_DISPLAY:
            # 进度条显示状态下，centerbutton切换到seek
            self.seek_modified = False
            self._show_state(self.STATE_SEEK_PROGRESS)
        elif self.current_state == self.STATE_VOLUME_CONTROL:
            # 音量控制状态下，centerbutton回到进度条
            self._show_state(self.STATE_PROGRESS_DISPLAY)
        elif self.current_state == self.STATE_SEEK_PROGRESS:
            # seek状态下，centerbutton确认跳转
            self.confirm_seek()

    def handle_up_down(self, direction):
        """处理up/down按键"""
        self._reset_idle_timer()
        
        if self.current_state == self.STATE_PROGRESS_DISPLAY:
            # 进度条显示状态下，up/down进入音量控制
            self._show_state(self.STATE_VOLUME_CONTROL)
        elif self.current_state == self.STATE_VOLUME_CONTROL:
            # 音量控制状态下，调整音量（1%）
            self.volume = max(0, min(100, self.volume + direction * 1))
            if self.player:
                self.player.set_volume(self.volume)
            self._update_volume_display()
        elif self.current_state == self.STATE_SEEK_PROGRESS:
            # seek状态下，调整进度
            self.seek_position = max(0, min(100, self.seek_position + direction * 5))
            self.seek_modified = True
            self._update_seek_display()

    def _update_volume_display(self):
        """更新音量显示"""
        w = self.volume_bg.winfo_width()
        if w > 1:
            pct = self.volume / 100.0
            self.volume_bg.coords(self.volume_fill_id, 0, 0, int(w * pct), 15)

    def _update_seek_display(self):
        """更新选择进度显示"""
        w = self.seek_bg.winfo_width()
        if w > 1:
            # 灰色进度条显示当前播放进度
            current_fill_width = int(w * self.current_progress_pct)
            self.seek_bg.coords(self.seek_fill_id, 0, 0, current_fill_width, 15)
            
            # 指针显示选择进度的位置
            seek_fill_width = int(w * (self.seek_position / 100.0))
            indicator_size = 8
            indicator_x = seek_fill_width - indicator_size // 2
            self.seek_bg.coords(self.seek_indicator_id, indicator_x, 0, indicator_x + indicator_size, 15)
        
        # 更新时间显示
        if hasattr(self, '_current_duration_ms') and self._current_duration_ms:
            if self.seek_modified:
                current_ms = int(self.seek_position / 100.0 * self._current_duration_ms)
            else:
                current_ms = int(self.current_progress_pct * self._current_duration_ms)
            self.seek_elapsed_label.configure(text=self._format_time(current_ms))
            self.seek_remaining_label.configure(text="-" + self._format_time(max(0, self._current_duration_ms - current_ms)))

    def confirm_seek(self):
        """确认选择进度，跳转到指定位置"""
        if self.seek_modified and hasattr(self, '_current_duration_ms') and self._current_duration_ms and self.player:
            current_ms = int(self.seek_position / 100.0 * self._current_duration_ms)
            self.player.seek(current_ms)
        self._show_state(self.STATE_PROGRESS_DISPLAY)

    def _format_time(self, ms):
        if ms is None or ms < 0:
            return "0:00"
        s = int(ms / 1000)
        m, s = divmod(s, 60)
        return "%d:%02d" % (m, s)

    def _set_artwork(self, path):
        """从 path 读取封面并显示，无封面则显示占位符。"""
        if not path:
            self._artwork_photo = None
            self.artwork_label.configure(image="", text="♪")
            self._current_artwork_path = None
            return
        # 如果路径相同，不重复加载
        if path == self._current_artwork_path:
            return
        self._current_artwork_path = path
        self._artwork_photo = None
        self.artwork_label.configure(image="", text="♪")
        try:
            import sys
            frontend_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
            if frontend_dir not in sys.path:
                sys.path.insert(0, frontend_dir)
            from music.library import get_artwork
            art = get_artwork(path)
            if not art:
                return
            data, mime = art
            from PIL import Image
            from PIL import ImageTk
            img = Image.open(io.BytesIO(data)).convert("RGB")
            resample = getattr(Image, "Resampling", Image).LANCZOS if hasattr(Image, "Resampling") else Image.LANCZOS
            # 按最长边缩放到130，不拉伸非正方形图片
            max_size = 130
            w, h = img.size
            if w > h:
                new_w = max_size
                new_h = int(h * max_size / w)
            else:
                new_h = max_size
                new_w = int(w * max_size / h)
            img = img.resize((new_w, new_h), resample)
            self._artwork_photo = ImageTk.PhotoImage(img)
            self.artwork_label.configure(image=self._artwork_photo, text="")
        except Exception:
            pass

    def update_track(self, track, current_ms, duration_ms, index, total):
        # 保存当前duration_ms用于seek功能
        self._current_duration_ms = duration_ms
        
        # 计算当前播放进度百分比
        if duration_ms and duration_ms > 0:
            self.current_progress_pct = min(1.0, (current_ms or 0) / duration_ms)
        else:
            self.current_progress_pct = 0.0
        
        # 清除旧的context文本
        if self.context_text_id:
            self.content_canvas.delete(self.context_text_id)
        
        if track:
            # 使用ScrollingLabel显示标题
            self.track_label.set_text(track.get("title", ""))
            
            # 使用ScrollingLabel显示作者
            self.artist_label.set_text(track.get("artist", ""))
            
            # 使用ScrollingLabel显示专辑
            self.album_label.set_text(track.get("album", ""))
            
            # 加载专辑封面
            artwork_path = track.get("path") or track.get("file_path") or track.get("file")
            self._set_artwork(artwork_path)
            
            # 绘制X of Y信息（灰色）
            context_font = tkfont.Font(size=11)
            context = ""
            if total and total > 0 and index is not None:
                context = "%d of %d" % (index + 1, total)
            self.context_text_id = self.content_canvas.create_text(
                160, 91,
                text=context,
                font=context_font,
                fill="#757778",
                anchor="nw"
            )
        
        self.elapsed_label.configure(text=self._format_time(current_ms))
        self.remaining_label.configure(text="-" + self._format_time(max(0, (duration_ms or 0) - (current_ms or 0))))
        
        # 只在进度条显示状态下更新进度条
        if self.current_state == self.STATE_PROGRESS_DISPLAY:
            w = self.progress_bg.winfo_width()
            if w > 1 and duration_ms and duration_ms > 0:
                pct = min(1.0, (current_ms or 0) / duration_ms)
                self.progress_bg.coords(self.progress_fill_id, 0, 0, int(w * pct), 15)
        elif self.current_state == self.STATE_SEEK_PROGRESS:
            # 在seek状态下，更新灰色进度条和指针
            self._update_seek_display()
    
class SettingsFrame(tk.Frame):
    """设置页：简单列表展示。"""

    def __init__(self, parent, theme, **kwargs):
        super().__init__(parent, **kwargs)
        self.theme = theme
        self.bg = get_screen_theme(theme).get("background", "#FFFFFF")
        self.configure(bg=self.bg)
        lst = get_list_theme(theme)
        self.font = tkfont.Font(size=lst.get("font_size", 14))
        self.header_label = tk.Label(
            self, text="Settings", font=self.font, fg=lst.get("text_color", "#212426"), bg=self.bg
        )
        self.header_label.pack(fill="x", padx=10, pady=(8, 4))
        self.labels = []
        for _ in range(4):
            lb = tk.Label(self, text="", font=self.font, fg=lst.get("text_color"), bg=self.bg, anchor="w")
            self.labels.append(lb)
        for lb in self.labels:
            lb.pack(fill="x", padx=10, pady=2)

    def set_lines(self, lines):
        for i, lb in enumerate(self.labels):
            if i < len(lines):
                lb.configure(text=_truncate(lines[i].title, 24))
            else:
                lb.configure(text="")
