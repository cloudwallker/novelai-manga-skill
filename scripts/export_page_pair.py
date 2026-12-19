"""保存同一页的两个 PNG，并返回可直接合入页记录的路径。"""
from hashlib import sha256
from pathlib import Path

from PIL import Image


def _pixels(image):
    return sha256(image.convert("RGBA").tobytes()).digest()


def export_page_pair(directory, stem, clean, lettered=None, *, silent=False):
    """clean 为完整底页，lettered 为由该底页排字后的成品，均为 Pillow 图像。"""
    if not stem or Path(stem).name != stem:
        raise ValueError("请给出不含目录的页名")
    if silent:
        if lettered is not None:
            raise ValueError("无嵌字内容的页面仅传底页和 silent=True")
        lettered = clean
    if lettered is None or clean.size != lettered.size:
        raise ValueError("缺少嵌字成品或两版画布尺寸不一致")
    clean_hash = _pixels(clean)
    final_hash = clean_hash if silent else _pixels(lettered)
    if not silent and clean_hash == final_hash:
        raise ValueError("两版像素相同，请检查嵌字图层是否已显示")

    directory = Path(directory).resolve()
    directory.mkdir(parents=True, exist_ok=True)
    version = 1
    while True:
        name = stem if version == 1 else f"{stem}_{version}"
        base = directory / f"{name}_无嵌字版.png"
        final = directory / f"{name}_嵌字版.png"
        if not base.exists() and not final.exists():
            break
        version += 1

    created = []
    try:
        for path, image, digest in ((base, clean, clean_hash), (final, lettered, final_hash)):
            with path.open("xb") as stream:
                created.append(path)
                image.save(stream, format="PNG")
            with Image.open(path) as saved:
                if saved.size != clean.size or _pixels(saved) != digest:
                    raise ValueError(f"导出后尺寸或像素不符，{path}")
    except Exception:
        for path in created:
            path.unlink(missing_ok=True)
        raise
    return {"page_path": str(final), "unlettered_page_path": str(base)}
