# -*- coding: utf-8 -*-
"""为戴尔 E2417H 生成几份“偏暖/偏红修正”用的显示器 ICC 校色文件（带 vcgt 校准曲线）。

说明：
- 网上找不到这台型号的实机校色 ICC。这份脚本用戴尔官方 E2417H.icm 的色彩骨架（原厂
  rXYZ/gXYZ/bXYZ/曲线/chad）做底，再把“把白点从 6500K 往冷处推”的显卡校准曲线写进
  ICC 的 vcgt 标签。monitor-calibrator 的“ICC 配置文件”候选会读取 vcgt 直接套到显卡 LUT，
  对所有程序生效。
- 生成的文件放在 profiles/ 目录，文件名含 E2417H，工具会自动识别给戴尔屏。
- 用法： python make_e2417h_profiles.py
"""
from __future__ import annotations

import datetime
import struct
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent
sys.path.insert(0, str(REPO))

from calibrator import colormath, gamma  # noqa: E402

OFFICIAL = Path(r"C:\Windows\System32\spool\drivers\color\E2417H.icm")
OUT_DIR = REPO / "profiles"

# (文件名, 曲线目标的色温 K, 界面显示的名字)
VARIANTS = [
    ("E2417H-cool-6800K.icc", 6800.0, "DELL E2417H 偏暖修正·轻（目标 6800K）"),
    ("E2417H-cool-7100K.icc", 7100.0, "DELL E2417H 偏暖修正·中（目标 7100K）"),
    ("E2417H-cool-7400K.icc", 7400.0, "DELL E2417H 偏暖修正·强（目标 7400K）"),
    ("E2417H-cool-7800K.icc", 7800.0, "DELL E2417H 偏暖修正·更强（目标 7800K）"),
    ("E2417H-cool-8200K.icc", 8200.0, "DELL E2417H 偏暖修正·极强（目标 8200K）"),
]


def _official_tags(data: bytes) -> dict[bytes, bytes]:
    (count,) = struct.unpack_from(">I", data, 128)
    tags = {}
    for i in range(count):
        sig, off, size = struct.unpack_from(">4sII", data, 132 + 12 * i)
        tags[sig] = data[off:off + size]
    return tags


def _mluc(text: str) -> bytes:
    payload = text.encode("utf-16-be")
    return (
        b"mluc" + b"\0\0\0\0"
        + struct.pack(">II", 1, 12)
        + b"zhCN" + struct.pack(">II", len(payload), 28)
        + payload
    )


def _vcgt(ramp: list[list[int]]) -> bytes:
    out = b"vcgt\0\0\0\0" + struct.pack(">I", 0) + struct.pack(">HHH", len(ramp), len(ramp[0]), 2)
    for channel in ramp:
        out += struct.pack(f">{len(channel)}H", *[max(0, min(65535, int(v))) for v in channel])
    return out


def _header(total: int) -> bytes:
    now = datetime.datetime.now()
    h = bytearray(128)
    struct.pack_into(">I", h, 0, total)
    h[4:8] = b"lcms"
    struct.pack_into(">I", h, 8, 0x02100000)  # ICC v2.1
    h[12:16] = b"mntr"
    h[16:20] = b"RGB "
    h[20:24] = b"XYZ "
    struct.pack_into(">6H", h, 24, now.year, now.month, now.day, now.hour, now.minute, now.second)
    h[36:40] = b"acsp"
    h[40:44] = b"MSFT"
    struct.pack_into(">3i", h, 68, 0x0000F6D6, 0x00010000, 0x0000D32D)  # D50 PCS 照度
    h[80:84] = b"lcms"
    return bytes(h)


def build_profile(desc: str, ramp: list[list[int]], official: bytes) -> bytes:
    tags = _official_tags(official)
    keep = {k: tags[k] for k in (b"cprt", b"wtpt", b"rXYZ", b"gXYZ", b"bXYZ", b"rTRC", b"gTRC", b"bTRC", b"chad") if k in tags}
    keep[b"desc"] = _mluc(desc)
    keep[b"vcgt"] = _vcgt(ramp)
    order = sorted(keep)
    offset = 128 + 4 + 12 * len(order)
    table, body = b"", b""
    for sig in order:
        payload = keep[sig]
        table += struct.pack(">4sII", sig, offset, len(payload))
        pad = (-len(payload)) % 4
        body += payload + b"\0" * pad
        offset += len(payload) + pad
    total = 128 + 4 + 12 * len(order) + len(body)
    return _header(total) + struct.pack(">I", len(order)) + table + body


def main() -> None:
    official = OFFICIAL.read_bytes()
    OUT_DIR.mkdir(exist_ok=True)
    for filename, kelvin, desc in VARIANTS:
        gains = colormath.kelvin_gains(kelvin)
        ramp = gamma.build(gains, (1.0, 1.0, 1.0))
        target = OUT_DIR / filename
        target.write_bytes(build_profile(desc, ramp, official))
        tops = [round(c[-1] / 65535, 4) for c in ramp]
        print(f"{filename}: K={kelvin:.0f} signal gains={tops} -> {target.stat().st_size} bytes")


if __name__ == "__main__":
    main()