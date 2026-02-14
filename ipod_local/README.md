Special thanks to Guy Dupont for the sparking idea and the sample project I could refer to. 
Special thanks to Jason for the click wheel breakout. 

# iPod 本地音乐播放器

可通过pc执行，调试完成可烧录到树莓派 Zero，配合实体点击轮（使用 `Sample/clickwheel/click.c` 的 UDP 协议）。

## 功能

- **输入**：PC 上键盘映射；树莓派上通过 UDP 接收 click.c 的按键/滚轮数据，与 Sample 协议兼容。
- **界面**：iPod 经典屏幕风格，支持主题（`themes/*.json`），菜单项可在 `config.json` 中配置、扩展。
- **音乐**：当前为**本地文件**，支持多种格式（如 MP3、FLAC、WAV、OGG、M4A、AAC、OPUS 等）。
- **扩展**：数据与播放接口预留，便于日后接入流媒体（如在线服务）。

## 环境

- Python 3.7+
- 播放依赖 **VLC**：需安装 [VLC](https://www.videolan.org/vlc/) 或系统 libvlc，以便支持 FLAC 等无损格式。
- 元数据：`mutagen`（标签读取）。

## 配置

编辑项目根目录下的 `config.json`：

- `music_path`：本地音乐根目录（相对路径相对于项目根目录）。
- `theme`：主题名，对应 `themes/<theme>.json`。
- `udp_enabled`：是否监听 UDP（PC 可设为 `false` 仅用键盘）。
- `udp_port`：与 click.c 一致，默认 9090。
- `keyboard`：键盘映射（键名与 Tk 的 keysym 一致）。
- `menu_items`：主菜单项列表，可增删改。

## 运行

```bash
cd ipod_local
pip install -r requirements.txt
# 将音乐文件放入 music/ 或修改 config.json 中的 music_path
python frontend/main.py
```

### 键盘（PC）

- **上下**：菜单光标上下 / 滚轮。
- **右 / Enter**：选择（Select）。
- **左**：返回（Back）。
- **空格**：播放/暂停。
- **Ctrl+左 / Ctrl+右**：上一曲 / 下一曲。

### 树莓派

1. 编译并运行点击轮程序（见 `Sample/clickwheel/click.c` 及 Sample 的 README）。
2. 在本项目中设置 `config.json` 中 `udp_enabled: true`，运行 `python frontend/main.py`。
3. 点击轮发送的 UDP 包会被自动解析为相同操作。

## 目录结构

```
ipod_local/
├── config.json          # 音乐路径、主题、UDP、键盘、菜单项
├── requirements.txt
├── themes/
│   └── default.json     # iPod 风格主题
├── clickwheel/          # 树莓派点击轮说明（实际用 Sample/clickwheel/click.c）
├── frontend/
│   ├── main.py          # 入口
│   ├── input_source.py  # 键盘 + UDP 统一输入
│   ├── view_model.py    # 菜单/正在播放/设置 页面逻辑
│   ├── music/
│   │   ├── library.py   # 本地扫描（多格式）
│   │   └── player.py    # 播放（VLC，预留流媒体）
│   └── ui/
│       ├── theme.py     # 主题加载
│       └── frames.py    # 屏幕、列表、正在播放、设置
└── music/               # 默认音乐目录（可改）
```

## 主题

在 `themes/` 下新增或修改 JSON，例如：

- `screen`：背景色、边框、圆角、边距。
- `list`：列表字体、颜色、高亮。
- `now_playing`：标题/副标题字号与颜色、进度条样式。

在 `config.json` 中设置 `"theme": "主题名"` 即可切换。

## 后续扩展（流媒体）

- 在 `music/` 层增加“来源”抽象（本地 / 流媒体），播放器已支持 `path` 与预留 `url`。
- 在 `view_model` 中增加流媒体入口页（如“在线服务”），从配置或插件加载菜单项即可。
