# -*- coding: utf-8 -*-
"""中文界面层（简体中文插件 plugins/zh-CN 的核心实现）：
在 Tk 控件写入文字时，把英文原文替换成中文译文。

设计原则：
  * 不改原作者的逻辑与日志文件；只在“文字进入控件/对话框”的边界做替换。
  * 中文里已含中文时直接放行（幂等），所以重复包裹不会出问题。
  * 想回到英文：禁用本插件即可（启动时设环境变量 MC_LANG=en，或 MC_PLUGINS=）。
  * 排查漏翻：设环境变量 MC_I18N_LOG=1，未命中的英文会追加到
    %LOCALAPPDATA%\\MonitorCalibrator\\i18n_missing.log。
"""
from __future__ import annotations

import functools
import os
import re
from pathlib import Path

from . import zh_text

_CJK = re.compile(r"[\u4e00-\u9fff]")
_ASCII_WORD = re.compile(r"[A-Za-z]")
_TIMESTAMP = re.compile(r"^(\d{2}:\d{2}:\d{2}  )(.*)$", re.S)
_YOURS = re.compile(r"^(.+?)  \(yours\)$", re.S)
_TINTED = re.compile(r"^tinted (.+?) \(R (\d+%), G (\d+%), B (\d+%)\)(.*)$", re.S)
_COMPARE = re.compile(
    r"^White has red (.+?), green (.+?) and blue (.+?), so it looks (.+?) next to the other screen\.(?: (.+))?$", re.S)
_READY = re.compile(r"^Ready\. (\d+) calibrations? found for (.+)\.$", re.S)
_GAMMA_LINE = re.compile(r"^Gamma\s{2,}(.*)$", re.S)
_NEEDS = re.compile(r"^(.+?) \(for (.+)\)$")

_BLACKS_INFO_ZH = (
    "液晶屏无法为黑色像素关掉背光，所以总有一点光漏出来，任何软件都消除不了。这个选项会尽力接近纯黑：\n\n"
    "•  它把紧挨着纯黑的那段亮度压暗，漏光就不那么显眼，暗场景看起来更深邃；但最暗的阴影细节也会稍微更早沉入黑色。\n\n"
    "•  如果显示器允许软件改它的黑电平且当前设得偏高，会把它调回量程中间——通常那里黑色最深又不丢细节。\n\n"
    "•  在你确认之前不会保存任何更改，随时可以还原。\n\n"
    "其他有帮助的做法：把亮度降到适合你房间的水平（背光越亮，漏光越明显）。用“屏幕匹配”里的“黑位”步骤配合测试图检查。"
    "如果黑色仍然发深灰，可能是电脑输出的是“有限范围”视频信号，请在英特尔显卡控制中心、NVIDIA 控制面板或 AMD Software 里改为“完全（Full）”。"
)

_CHANGE_LABELS = {
    "brightness": "亮度", "contrast": "对比度", "color mode": "色彩模式",
    "red": "红增益", "green": "绿增益", "blue": "蓝增益",
    "red black level": "红黑电平", "green black level": "绿黑电平", "blue black level": "蓝黑电平",
}
_CHANNEL_WORDS = {"gray": "灰阶", "red": "红", "green": "绿", "blue": "蓝",
                  "GRAY": "灰阶", "RED": "红", "GREEN": "绿", "BLUE": "蓝"}

_EXACT = dict(zh_text.EXACT)
_EXACT.update(_CHANNEL_WORDS)
_EXACT.setdefault("red", "红")
_EXACT.setdefault("green", "绿")
_EXACT.setdefault("blue", "蓝")
try:  # 黑位说明长文用函数原文当键，避免手抄出错
    from calibrator import blacks as _blacks

    _EXACT.setdefault(_blacks.info_text(), _BLACKS_INFO_ZH)
except Exception:  # pragma: no cover
    pass

_UPPER = {k.upper(): v for k, v in _EXACT.items() if k.upper() != k}

# 预编译模板
_COMPILED = []
for _en, _zh in zh_text.TEMPLATES:
    _parts = re.split(r"(\{\}|\{d\})", _en)
    _rx = "".join("(.+?)" if p == "{}" else r"(\d+)" if p == "{d}" else re.escape(p) for p in _parts)
    _COMPILED.append((re.compile("^" + _rx + "$", re.S), _zh))

_installed = False
_MISSING: set[str] = set()
_LOG_PATH = None
_LOG_ON = os.environ.get("MC_I18N_LOG") == "1"


def _log_missing(text: str) -> None:
    global _LOG_PATH
    if not _LOG_ON or text in _MISSING:
        return
    _MISSING.add(text)
    try:
        if _LOG_PATH is None:
            base = os.environ.get("LOCALAPPDATA") or str(Path.home())
            _LOG_PATH = Path(base) / "MonitorCalibrator" / "i18n_missing.log"
        _LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
        with _LOG_PATH.open("a", encoding="utf-8") as fh:
            fh.write(text.replace("\n", "\\n") + "\n")
    except OSError:
        pass


def _tr_changes(text: str):
    parts = text.split("; ")
    if not parts or len(parts) > 6:
        return None
    out = []
    for part in parts:
        if part in ("colors", "screen brightness", "nothing"):
            out.append(_EXACT[part])
            continue
        if part.startswith("monitor "):
            labels = part[len("monitor "):].split(", ")
            if labels and all(lbl in _CHANGE_LABELS for lbl in labels):
                out.append("显示器" + "、".join(_CHANGE_LABELS[lbl] for lbl in labels))
                continue
        return None
    return "；".join(out)


def _tr_gamma(text: str):
    m = _TINTED.match(text)
    if not m:
        return None
    tint, r, g, b, rest = m.groups()
    if tint == "custom color":
        tint = "自定义颜色"
    tail = []
    rest = rest.strip()
    if rest:
        for piece in rest.lstrip(", ").split(", "):
            if piece.startswith("gamma ≈"):
                tail.append("伽马 ≈" + piece[len("gamma ≈"):])
            elif piece == "dimmed":
                tail.append("已调暗")
            elif piece:
                return None
    zh = f"偏色 {tint}（红 {r}，绿 {g}，蓝 {b}）"
    if tail:
        zh += "，" + "，".join(tail)
    return zh


def _tr_compare(text: str):
    m = _COMPARE.match(text)
    if not m:
        return None
    r, g, b, tint, tail = m.groups()
    zh = f"白色红 {r}、绿 {g}、蓝 {b}，和另一块屏相比{_tr(tint)}。"
    if tail:
        zh += _tr(tail)
    return zh


def _tr_gamma_line(text: str):
    m = _GAMMA_LINE.match(text)
    if not m:
        return None
    items = re.split(r"\s{2,}", m.group(1).strip())
    out = []
    for item in items:
        bits = item.split(" ")
        if len(bits) == 2 and bits[0] in _CHANNEL_WORDS:
            out.append(_CHANNEL_WORDS[bits[0]] + " " + bits[1])
        else:
            return None
    return "伽马  " + "  ".join(out)


def _tr_joined(text: str, sep: str, depth: int):
    """把用固定分隔符拼起来的短句逐段翻译（如 “A · B · C” 或双空格分隔的多条状态）。"""
    if sep not in text:
        return None
    parts = text.split(sep)
    if len(parts) < 2:
        return None
    out, changed = [], False
    for part in parts:
        m = re.match(r"^(\s*)(.*?)(\s*)$", part, re.S)
        core = m.group(2)
        zh = _tr(core, depth + 1) if core else core
        if zh != core:
            changed = True
        out.append(m.group(1) + zh + m.group(3))
    return sep.join(out) if changed else None


def _tr(text: str, depth: int = 0) -> str:
    """把一段英文界面文字译成中文；不认识的原文原样返回。"""
    if not isinstance(text, str) or not text:
        return text
    if _CJK.search(text) or not _ASCII_WORD.search(text):
        return text
    if depth > 4:
        return text
    # 带时间戳的日志行：只翻后面的正文
    m = _TIMESTAMP.match(text)
    if m:
        return m.group(1) + _tr(text[len(m.group(1)):], depth + 1)
    # 前导空白（如列表缩进）：保留空白，翻正文
    m = re.match(r"^(\s+)(\S.*)$", text, re.S)
    if m:
        core = _tr(m.group(2), depth + 1)
        return m.group(1) + core if core != m.group(2) else text
    hit = _EXACT.get(text)
    if hit is not None:
        return hit
    if text == text.upper():
        hit = _UPPER.get(text)
        if hit is not None:
            return hit
    m = _YOURS.match(text)
    if m:
        return _tr(m.group(1), depth + 1) + "（我的）"
    for fn in (_tr_changes, _tr_gamma, _tr_compare, _tr_gamma_line):
        hit = fn(text)
        if hit is not None:
            return hit
    m = _READY.match(text)
    if m:
        return f"就绪。为 {m.group(2)} 找到 {m.group(1)} 份可用校准。"
    if text.startswith("Ready. ") and text.endswith("."):
        # 兜底：Ready. 0 calibrations found for X.
        m2 = re.match(r"^Ready\. (\d+) .* found for (.+)\.$", text, re.S)
        if m2:
            return f"就绪。为 {m2.group(2)} 找到 {m2.group(1)} 份可用校准。"
    # 双空格拼起来的状态句：先逐段翻，避免被整句模板误吞
    joined = _tr_joined(text, "  ", depth)
    if joined is not None:
        return joined
    for rx, zh in _COMPILED:
        m = rx.match(text)
        if m:
            return zh.format(*[_tr(g, depth + 1) if g else g for g in m.groups()])
    # “ · ” 拼起来的组合文本（如屏幕详情、来源 · 置信度）
    joined = _tr_joined(text, " · ", depth)
    if joined is not None:
        return joined
    # 日志里的 "... Problems: ..." / "(problems: ...)" 尾巴
    if " Problems: " in text:
        head, _, tail = text.partition(" Problems: ")
        return _tr(head, depth + 1) + " 问题：" + tail
    if text.startswith("Problems: "):
        return "问题：" + text[len("Problems: "):]
    # 多行文本（多屏改动摘要、要点列表）
    joined = _tr_joined(text, "\n", depth)
    if joined is not None:
        return joined
    _log_missing(text)
    return text


def tr(text):
    return _tr(text)


def translate_tree(widget) -> None:
    """把已经建好的控件树里的文字再翻一遍（一般用不到，install 已覆盖）。"""
    try:
        widget.configure(text=tr(widget.cget("text")))
    except Exception:
        pass
    for child in widget.winfo_children():
        translate_tree(child)


def install() -> None:
    """给 tkinter 控件包上中文翻译。可重复调用。"""
    global _installed
    if _installed:
        return
    _installed = True
    if os.environ.get("MC_LANG", "").lower() in ("en", "english"):
        return

    import tkinter as tk
    from tkinter import filedialog, messagebox, simpledialog, ttk

    # ---- 控件构造：text= ----
    def wrap_init(cls):
        orig = cls.__init__
        if getattr(orig, "_zh_wrapped", False):
            return

        @functools.wraps(orig)
        def __init__(self, *args, **kw):
            val = kw.get("text")
            if isinstance(val, str):
                kw["text"] = _tr(val)
            orig(self, *args, **kw)

        __init__._zh_wrapped = True
        cls.__init__ = __init__

    for cls in (tk.Label, ttk.Label, tk.Button, ttk.Button, tk.Checkbutton, ttk.Checkbutton,
                tk.Radiobutton, ttk.Radiobutton, tk.Message, tk.Menubutton, ttk.Menubutton):
        wrap_init(cls)

    # ---- configure(text=...) ----
    def wrap_configure(cls):
        orig = cls.configure
        if getattr(orig, "_zh_wrapped", False):
            return

        @functools.wraps(orig)
        def configure(self, cnf=None, **kw):
            if isinstance(cnf, dict) and isinstance(cnf.get("text"), str):
                cnf = dict(cnf)
                cnf["text"] = _tr(cnf["text"])
            if isinstance(kw.get("text"), str):
                kw["text"] = _tr(kw["text"])
            return orig(self, cnf, **kw)

        configure._zh_wrapped = True
        cls.configure = configure
        cls.config = configure

    wrap_configure(tk.Misc)
    wrap_configure(ttk.Widget)

    # ---- Canvas 文字 ----
    orig_create_text = tk.Canvas.create_text

    @functools.wraps(orig_create_text)
    def create_text(self, *args, **kw):
        if isinstance(kw.get("text"), str):
            kw["text"] = _tr(kw["text"])
        return orig_create_text(self, *args, **kw)

    tk.Canvas.create_text = create_text

    orig_itemconfigure = tk.Canvas.itemconfigure

    @functools.wraps(orig_itemconfigure)
    def itemconfigure(self, *args, **kw):
        if isinstance(kw.get("text"), str):
            kw["text"] = _tr(kw["text"])
        return orig_itemconfigure(self, *args, **kw)

    tk.Canvas.itemconfigure = itemconfigure
    tk.Canvas.itemconfig = itemconfigure

    # ---- Menu ----
    for name in ("add_command", "add_checkbutton", "add_radiobutton", "add_cascade"):
        orig = getattr(tk.Menu, name)
        if getattr(orig, "_zh_wrapped", False):
            continue

        def make(orig=orig):
            @functools.wraps(orig)
            def fn(self, *args, **kw):
                if isinstance(kw.get("label"), str):
                    kw["label"] = _tr(kw["label"])
                return orig(self, *args, **kw)

            fn._zh_wrapped = True
            return fn

        setattr(tk.Menu, name, make())

    # ---- 窗口标题 ----
    orig_title = tk.Wm.wm_title

    @functools.wraps(orig_title)
    def wm_title(self, string=None):
        if isinstance(string, str):
            string = _tr(string)
        return orig_title(self, string)

    tk.Wm.wm_title = wm_title
    tk.Wm.title = wm_title

    # ---- Text 控件插入（操作记录按行翻译）----
    orig_insert = tk.Text.insert

    @functools.wraps(orig_insert)
    def insert(self, index, chars, *args):
        if isinstance(chars, str):
            chars = "\n".join(_tr(line) if line.strip() else line for line in chars.split("\n"))
        return orig_insert(self, index, chars, *args)

    tk.Text.insert = insert

    # ---- 对话框 ----
    for name in ("showinfo", "showwarning", "showerror", "askyesno", "askokcancel", "askquestion",
                 "askretrycancel", "askyesnocancel"):
        orig = getattr(messagebox, name)

        def make_mb(orig=orig):
            @functools.wraps(orig)
            def fn(title=None, message=None, **kw):
                if isinstance(title, str):
                    title = _tr(title)
                if isinstance(message, str):
                    message = _tr(message)
                return orig(title, message, **kw)

            return fn

        setattr(messagebox, name, make_mb())

    orig_askstring = simpledialog.askstring

    @functools.wraps(orig_askstring)
    def askstring(title, prompt=None, **kw):
        return orig_askstring(_tr(title), _tr(prompt) if isinstance(prompt, str) else prompt, **kw)

    simpledialog.askstring = askstring

    orig_askopen = filedialog.askopenfilename

    @functools.wraps(orig_askopen)
    def askopenfilename(**kw):
        if isinstance(kw.get("title"), str):
            kw["title"] = _tr(kw["title"])
        types = kw.get("filetypes")
        if isinstance(types, (list, tuple)):
            kw["filetypes"] = [(_tr(label), pattern) if isinstance(label, str) else (label, pattern)
                               for label, pattern in types]
        return orig_askopen(**kw)

    filedialog.askopenfilename = askopenfilename