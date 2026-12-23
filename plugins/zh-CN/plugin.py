# -*- coding: utf-8 -*-
"""简体中文插件（zh-CN）入口。

做两件事：
  1. 装上 PC 端的运行时中文界面层（zh.py / zh_text.py）：窗口、按钮、菜单、
     对话框、提示文字都在进入 Tk 控件的那一刻被替换成中文，原程序逻辑一行不改。
  2. 给手机拍照页换中文版：把 server.py 里的 PAGE 指向本目录的 page.html，
     BUSY_PAGE 换成中文版（“另一台设备已连接”那张提示页）。

想临时回到英文：启动前设环境变量 MC_LANG=en（或 MC_PLUGINS= 不加载任何插件）。
"""
from __future__ import annotations

import os
from pathlib import Path

HERE = Path(__file__).resolve().parent

# server.py 里“一台设备占用中”的提示页（409）中文版
BUSY_PAGE_ZH = """<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>拍照检查被占用</title><body style="font:17px/1.5 system-ui,sans-serif;max-width:32em;margin:15vh auto;padding:0 20px">
<h2>Another device is connected<br>另一台设备已连接</h2><p>手机拍照检查一次只能连接一台设备。请在电脑的“手机拍照校准”页面点
<b>“断开手机”</b>，然后用手机扫描电脑上新出现的二维码。</p></body>"""

_installed = False


def _patch_camera() -> None:
    """把手机拍照页服务端改成使用中文页面。"""
    try:
        from calibrator.camera import server
    except Exception:  # 没有摄像头模块的环境（如部分测试）直接跳过
        return
    page = HERE / "page.html"
    if page.is_file():
        server.PAGE = page
    server.BUSY_PAGE = BUSY_PAGE_ZH


def install() -> bool:
    """由 calibrator.plugins 调用。返回 True 表示中文插件已生效。"""
    global _installed
    if _installed:
        return True
    if os.environ.get("MC_LANG", "").strip().lower() in ("en", "english"):
        return False  # 用户要求英文
    from . import zh
    zh.install()
    _patch_camera()
    _installed = True
    return True