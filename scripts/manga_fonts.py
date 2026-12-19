"""Resolve fonts locally. Never download fonts or bundle system files."""
import os
from pathlib import Path

from PIL import ImageFont


def _system_dirs():
    if os.environ.get("WINDIR"):
        yield Path(os.environ["WINDIR"]) / "Fonts"
    yield Path("/System/Library/Fonts")
    yield Path("/Library/Fonts")
    yield Path("/usr/share/fonts/opentype/noto")
    yield Path("/usr/share/fonts/truetype/noto")
    yield Path("/usr/local/share/fonts")


def system_font(name):
    return next((d / name for d in _system_dirs() if (d / name).is_file()), None)


def resolve_font(*, root=None, requested=None, serif=False, bold=False):
    """Per-entry path, environment override, then a local CJK font."""
    if requested:
        path = Path(requested)
        candidate = (root or Path.cwd()) / path
        if candidate.is_file():
            return candidate.resolve()
        if path.name == str(path):
            fallback = system_font(path.name)
            if fallback:
                return fallback
        raise ValueError(f"找不到指定字体 {requested}")
    for variable in (["MANGA_SERIF_FONT", "MANGA_FONT"] if serif else ["MANGA_FONT"]):
        if os.environ.get(variable):
            path = Path(os.environ[variable]).expanduser()
            if not path.is_file():
                raise ValueError(f"请检查 {variable} 指定的字体路径")
            return path.resolve()
    names = ["NotoSerifSC-VF.ttf", "NotoSerifCJK-Regular.ttc", "simsun.ttc"] if serif else []
    if bold:
        names += ["msyhbd.ttc", "NotoSansCJK-Bold.ttc"]
    names += ["NotoSansSC-VF.ttf", "msyh.ttc", "NotoSansCJKsc-Regular.otf",
              "NotoSansCJK-Regular.ttc", "PingFang.ttc"]
    for name in names:
        path = system_font(name)
        if path:
            return path
    raise ValueError("缺少中文字体，请将 MANGA_FONT 设为可显示原文的字体文件路径")


def load_font(size, *, weight=None, **options):
    path = resolve_font(**options)
    face = ImageFont.truetype(str(path), size)
    if weight and path.name in ("NotoSansSC-VF.ttf", "NotoSerifSC-VF.ttf"):
        face.set_variation_by_axes([weight])
    return face
