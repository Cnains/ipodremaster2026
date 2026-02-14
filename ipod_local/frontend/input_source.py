# -*- coding: utf-8 -*-
"""
统一输入层：PC 上键盘映射，树莓派上 UDP（与 Sample/clickwheel/click.c 协议一致）。
输出统一事件：up, down, select, back, play, next, prev
"""

import socket
import json
import os
from select import select

# click.c 协议常量（与 Sample/clickwheel/click.c 一致）
CENTER_BUTTON_BIT = 7   # Select
LEFT_BUTTON_BIT = 9     # Prev
RIGHT_BUTTON_BIT = 8    # Next
UP_BUTTON_BIT = 11      # Back
DOWN_BUTTON_BIT = 10    # Play
WHEEL_TOUCH_BIT = 29
BUFFER_SIZE = 3
BUTTON_INDEX = 0
BUTTON_STATE_INDEX = 1
WHEEL_POSITION_INDEX = 2


def load_config():
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    path = os.path.join(root, "config.json")
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


# 键盘键名 -> 事件名（与 Tk keysym 对应）
def get_key_to_action(config):
    kb = config.get("keyboard", {})
    return {
        kb.get("up", "Up"): "up",
        kb.get("down", "Down"): "down",
        kb.get("select", "Right"): "select",
        kb.get("back", "Left"): "back",
        kb.get("play", "space"): "play",
        kb.get("next", "Control-Right"): "next",
        kb.get("prev", "Control-Left"): "prev",
    }


def keysym_from_event(event):
    """从 Tk 事件得到 keysym 字符串，用于与 config 匹配。"""
    keysym = getattr(event, "keysym", None) or ""
    state = getattr(event, "state", 0)
    # Control-Left -> Control+Left
    if state & 0x4:  # Control
        return "Control-" + keysym
    return keysym


class UDPInputSource:
    """从 UDP 读取 click.c 发出的 3 字节包，解析为统一事件并回调。"""

    def __init__(self, port=9090, on_event=None):
        self.port = port
        self.on_event = on_event or (lambda name: None)
        self._sock = None
        self._wheel_position = -1
        self._last_position = -1
        self._last_button = -1

    def start(self):
        if self._sock is not None:
            return
        self._sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self._sock.bind(("127.0.0.1", self.port))
        self._sock.setblocking(False)

    def stop(self):
        if self._sock:
            try:
                self._sock.close()
            except Exception:
                pass
            self._sock = None

    def _wheel_to_up_down(self, position):
        if self._wheel_position == -1:
            self._wheel_position = position
            return
        if position == -1 or position == 255:
            self._wheel_position = -1
            return
        # 与 Sample spotifypod.py 类似：每 2 格算一次，避免过于灵敏
        if position % 2 != 0:
            return
        if self._wheel_position <= 1 and position > 44:
            self.on_event("down")
            self._wheel_position = position
        elif self._wheel_position >= 44 and position < 1:
            self.on_event("up")
            self._wheel_position = position
        elif abs(self._wheel_position - position) > 6:
            self._wheel_position = -1
        elif self._wheel_position > position:
            self.on_event("down")
            self._wheel_position = position
        elif self._wheel_position < position:
            self.on_event("up")
            self._wheel_position = position

    def _on_button(self, button, state):
        if state == 0:
            self._last_button = -1
            return
        if button == self._last_button:
            return
        self._last_button = button
        if button == CENTER_BUTTON_BIT:
            self.on_event("select")
        elif button == UP_BUTTON_BIT:
            self.on_event("back")
        elif button == DOWN_BUTTON_BIT:
            self.on_event("play")
        elif button == RIGHT_BUTTON_BIT:
            self.on_event("next")
        elif button == LEFT_BUTTON_BIT:
            self.on_event("prev")

    def poll(self):
        if not self._sock:
            return
        try:
            readable, _, _ = select([self._sock], [], [], 0)
            for s in readable:
                data = s.recv(128)
                if len(data) < BUFFER_SIZE:
                    continue
                # buffer: [button_index, button_state, wheel_position]
                button = data[BUTTON_INDEX] if isinstance(data[BUTTON_INDEX], int) else ord(data[BUTTON_INDEX])
                btn_state = data[BUTTON_STATE_INDEX] if isinstance(data[BUTTON_STATE_INDEX], int) else ord(data[BUTTON_STATE_INDEX])
                position = data[WHEEL_POSITION_INDEX] if isinstance(data[WHEEL_POSITION_INDEX], int) else ord(data[WHEEL_POSITION_INDEX])

                if button == WHEEL_TOUCH_BIT and btn_state == 0:
                    self._wheel_position = -1
                else:
                    self._wheel_to_up_down(position)
                self._on_button(button, btn_state)
        except (socket.error, OSError):
            pass


class KeyboardInputSource:
    """将 Tk 键盘事件映射为统一事件。"""

    def __init__(self, config, on_event=None):
        self._key_to_action = get_key_to_action(config)
        self.on_event = on_event or (lambda name: None)

    def handle_key(self, event):
        keysym = keysym_from_event(event)
        action = self._key_to_action.get(keysym)
        if action:
            self.on_event(action)
            return True
        return False
