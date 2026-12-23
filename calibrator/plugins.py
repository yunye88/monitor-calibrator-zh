# -*- coding: utf-8 -*-
"""插件加载器：启动时扫描仓库里的 plugins/ 目录，加载每个带 plugin.json 的插件。

插件放在 plugins/<插件目录>/ 下，至少包含两个文件：
    plugin.json  —— 清单：id、name、version、description、entry 等
    plugin.py    —— 入口模块（文件名取自清单的 entry），需提供 install()

调用 install() 即可在程序启动时挂钩子（例如：替换界面文字、翻译手机页面……）。

环境变量：
    MC_PLUGINS=zh-CN,other   只加载列出的插件（逗号分隔；设为空字符串 = 不加载任何插件）
    MC_NO_PLUGINS=1          不加载任何插件
    MC_LANG=en               （约定）语言类插件看到它时退回英文原文
"""
from __future__ import annotations

import importlib.util
import json
import os
import sys
import types
from pathlib import Path

PLUGIN_DIR = Path(__file__).resolve().parent.parent / "plugins"
_PACKAGE = "mc_plugins"


def _wanted(plugin_id: str) -> bool:
    if os.environ.get("MC_NO_PLUGINS", "").strip() not in ("", "0"):
        return False
    only = os.environ.get("MC_PLUGINS")
    if only is None:
        return True
    return plugin_id in [name.strip() for name in only.split(",") if name.strip()]


def iter_plugins(folder: Path | None = None):
    """列出 plugins/ 下所有带 plugin.json 的插件目录，按目录名排序。"""
    root = folder or PLUGIN_DIR
    if not root.is_dir():
        return []
    found = []
    for child in sorted(root.iterdir(), key=lambda p: p.name.lower()):
        if not child.is_dir() or child.name.startswith((".", "_")):
            continue
        manifest_path = child / "plugin.json"
        if not manifest_path.is_file():
            continue
        try:
            manifest = json.loads(manifest_path.read_text(encoding="utf-8-sig"))
        except (OSError, ValueError) as exc:
            print(f"[plugins] 跳过 {child.name}：plugin.json 无法解析（{exc}）", file=sys.stderr)
            continue
        if not isinstance(manifest, dict):
            continue
        found.append((child, manifest))
    return found


def _module_name(plugin_id: str) -> str:
    safe = "".join(ch if (ch.isalnum() or ch == "_") else "_" for ch in plugin_id)
    return f"{_PACKAGE}.{safe or 'plugin'}"


def load_plugin(folder: Path, manifest: dict):
    """把插件目录当作一个子包导入，并调用它的 install()。成功返回模块，失败返回 None。"""
    plugin_id = str(manifest.get("id") or folder.name)
    entry = folder / str(manifest.get("entry") or "plugin.py")
    if not entry.is_file():
        print(f"[plugins] 跳过 {plugin_id}：找不到入口文件 {entry.name}", file=sys.stderr)
        return None
    if _PACKAGE not in sys.modules:
        package = types.ModuleType(_PACKAGE)
        package.__path__ = [str(folder.parent)]
        sys.modules[_PACKAGE] = package
    name = _module_name(plugin_id)
    try:
        spec = importlib.util.spec_from_file_location(name, entry, submodule_search_locations=[str(folder)])
        if spec is None or spec.loader is None:
            raise ImportError(f"无法为 {entry} 创建模块规格")
        module = importlib.util.module_from_spec(spec)
        module.__package__ = name
        sys.modules[name] = module
        spec.loader.exec_module(module)
        install = getattr(module, "install", None)
        if callable(install):
            install()
    except Exception as exc:  # 一个插件出错不应影响主程序
        sys.modules.pop(name, None)
        print(f"[plugins] 插件 {plugin_id} 加载失败：{exc}", file=sys.stderr)
        return None
    return module


def load_all(folder: Path | None = None) -> list:
    """加载全部启用的插件，返回成功加载的模块列表。"""
    loaded = []
    for path, manifest in iter_plugins(folder):
        plugin_id = str(manifest.get("id") or path.name)
        if not _wanted(plugin_id):
            continue
        module = load_plugin(path, manifest)
        if module is not None:
            loaded.append(module)
    return loaded