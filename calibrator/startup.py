"""Shortcuts: the optional sign-in re-apply, and the Start menu / desktop entries the installer offers.

Windows forgets GPU color curves at every reboot. The sign-in shortcut runs
`calibrate.py --apply-saved` (no window) to put a kept calibration back. Turning
either off deletes its shortcut and nothing else.
"""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent.parent / "calibrate.py"
ICON = Path(__file__).resolve().parent / "icon.ico"
PROGRAMS_DIR = Path(os.environ.get("APPDATA", Path.home())) / "Microsoft" / "Windows" / "Start Menu" / "Programs"
STARTUP_DIR = PROGRAMS_DIR / "Startup"
LINK = STARTUP_DIR / "Monitor Calibrator - re-apply.lnk"
MENU_LINK = PROGRAMS_DIR / "Monitor Calibrator.lnk"
CREATE_NO_WINDOW = 0x08000000


def desktop_dir() -> Path:
    """当前用户的桌面文件夹（兼容被 OneDrive / 组策略改过位置的情况）。"""
    try:
        import winreg

        with winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                            r"Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders") as key:
            value, _ = winreg.QueryValueEx(key, "Desktop")
        return Path(os.path.expandvars(str(value)))
    except OSError:
        return Path(os.environ.get("USERPROFILE", Path.home())) / "Desktop"


DESKTOP_LINK = desktop_dir() / "显示器校准器.lnk"


def _pythonw() -> str:
    windowless = Path(sys.executable).with_name("pythonw.exe")
    return str(windowless if windowless.exists() else sys.executable)


def make_shortcut(link: Path, arguments: str, description: str, icon: Path | None = None) -> None:
    # Paths travel as environment variables, so spaces and quotes in them can't break the script.
    env = dict(os.environ, MC_LINK=str(link), MC_TARGET=_pythonw(), MC_ARGS=arguments,
               MC_DIR=str(SCRIPT.parent), MC_DESC=description)
    script = (
        "$s = (New-Object -ComObject WScript.Shell).CreateShortcut($env:MC_LINK); "
        "$s.TargetPath = $env:MC_TARGET; $s.Arguments = $env:MC_ARGS; $s.WorkingDirectory = $env:MC_DIR; "
        "$s.Description = $env:MC_DESC; "
    )
    if icon is not None and Path(icon).is_file():
        env["MC_ICON"] = str(icon)
        script += "$s.IconLocation = $env:MC_ICON + ',0'; "
    script += "$s.Save()"
    link.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", script],
        env=env, check=True, capture_output=True, timeout=30, creationflags=CREATE_NO_WINDOW,
    )


def is_enabled() -> bool:
    return LINK.exists()


def enable() -> None:
    make_shortcut(LINK, f'"{SCRIPT}" --apply-saved --delay 10', "Re-applies your kept monitor calibration", ICON)


def disable() -> None:
    LINK.unlink(missing_ok=True)


def has_menu_shortcut() -> bool:
    return MENU_LINK.exists()


def add_menu_shortcut() -> None:
    make_shortcut(MENU_LINK, f'"{SCRIPT}"', "调显示器颜色、匹配双屏（显示器校准器）", ICON)


def has_desktop_shortcut() -> bool:
    return DESKTOP_LINK.exists()


def add_desktop_shortcut() -> None:
    """在桌面上放一个「显示器校准器」图标，双击直接打开。"""
    make_shortcut(DESKTOP_LINK, f'"{SCRIPT}"', "显示器校准器：调显示器颜色、匹配双屏", ICON)


def remove_shortcuts() -> list[str]:
    removed = []
    for link in (MENU_LINK, DESKTOP_LINK, LINK):
        if link.exists():
            link.unlink()
            removed.append(link.name)
    return removed