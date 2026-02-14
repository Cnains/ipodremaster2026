# -*- coding: utf-8 -*-
"""从 themes/*.json 加载主题，供界面使用。"""

import os
import json


def load_theme(name="default"):
    root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    path = os.path.join(root, "themes", name + ".json")
    if not os.path.isfile(path):
        path = os.path.join(root, "themes", "default.json")
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def get_screen_theme(theme):
    return theme.get("screen", {})


def get_list_theme(theme):
    return theme.get("list", {})


def get_now_playing_theme(theme):
    return theme.get("now_playing", {})
