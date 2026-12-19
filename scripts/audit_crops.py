"""只读核算 render_manga.py 正式导出的各格原画保留面积，依赖 Pillow。"""
import argparse
import hashlib
import json
from functools import lru_cache
from pathlib import Path
from statistics import mean

from PIL import Image


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


@lru_cache(None)
def original(path):
    """按渲染器顺序，核实源图后先校正 EXIF 方向，再应用 trim。"""
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1 << 20), b""):
            digest.update(block)
        stream.seek(0)
        with Image.open(stream, formats=("PNG", "JPEG", "WEBP")) as im:
            swap = im.getexif().get(274) in (5, 6, 7, 8)
            return digest.hexdigest(), im.size, im.size[::-1] if swap else im.size


def rect(box, size):
    x, y, r, b = box
    if not (all(type(v) is int for v in box) and 0 <= x < r <= size[0] and 0 <= y < b <= size[1]):
        raise ValueError("矩形无效或越界")
    return r - x, b - y


def area(points, box):
    xs, ys = zip(*points)
    if [min(xs), min(ys), max(xs), max(ys)] != box or not 3 <= len(points) <= 64:
        raise ValueError("多边形与格框不符")
    # 每条有向边的其余顶点必须严格位于同侧，避免自交或退化时误算。
    signs, twice = set(), 0
    for (x, y), (u, v) in zip(points, points[1:] + points[:1]):
        twice += x * v - y * u
        for a, b in points:
            if (a, b) not in ((x, y), (u, v)):
                cross = (u - x) * (b - y) - (v - y) * (a - x)
                signs.add((cross > 0) - (cross < 0))
    if len(signs) != 1 or 0 in signs:
        raise ValueError("仅支持严格凸多边形")
    return abs(twice) / 2


def measure(panel, image, sha, page_size):
    if panel.get("fit", "cover") != "cover" or panel.get("rotation", 0) != 0:
        raise ValueError("仅支持无旋转的 cover")
    path = Path(panel["source"])
    if not path.is_absolute() or path != Path(image["path"]):
        raise ValueError("源图路径不符")
    digest, raw, (w, h) = original(path)
    if digest != sha or raw != (image["width"], image["height"]):
        raise ValueError("源图哈希或尺寸不符")
    tw, th = rect(panel.get("trim", [0, 0, w, h]), (w, h))
    bw, bh = rect(panel["box"], page_size)
    mask = area(panel["polygon"], panel["box"]) if "polygon" in panel else bw * bh
    # focus 只移动裁切窗。格框内的面积除以缩放倍数平方，映回原图坐标。
    scale = max(bw / tw, bh / th)
    return digest, (w, h), (tw, th), (bw, bh), mask / (bw * bh), mask / scale**2 / (w * h)


def load(path):
    doc = read(path)
    data = doc.get("result", doc)
    if doc.get("ok") is False or data.get("check_only") is not False or not data.get("pages"):
        raise ValueError(f"{path} 需要正式导出记录或清单")
    rows = {}
    for page in data["pages"]:
        n = page["page"]
        rec = read(path.parent / page["record"])
        if (rec["page"] != n or rec["spec_sha256"] != data["spec_sha256"] or (n, 1) in rows
                or rec["page_size"] != page["size"] or page["panels"] < 1
                or any(len(rec[k]) != page["panels"] for k in ("panels", "images", "panel_sha256"))):
            raise ValueError(f"{path} 第 {n} 页记录与清单不一致或重复")
        for i, panel in enumerate(rec["panels"]):
            try:
                row = measure(panel, rec["images"][i], rec["panel_sha256"][i], rec["page_size"])
            except (OSError, ValueError, KeyError, TypeError, SyntaxError, Image.DecompressionBombError) as e:
                row = f"跳过 {e}"
            rows[n, i + 1] = row
    return rows


def report(now, old=None):
    print("页-格\t原画\t裁后\t格框\t蒙版占框\t保留" + ("\t旧版\t变化(百分点)" if old else ""))
    values, pairs = [], []
    for key in sorted(now.keys() | (old or {}).keys()):
        item = now.get(key, "新版无此格")
        prev = (old or {}).get(key, "旧版无此格")
        label = "%02d-%02d" % key
        if isinstance(item, str):
            print(label, item, sep="\t")
            continue
        values.append(item[-1])
        dims = ["%dx%d" % size for size in item[1:4]]
        cells = [label, *dims, f"{item[-2]:.1%}", f"{item[-1]:.2%}"]
        if old:
            if isinstance(prev, str):
                cells.append(prev)
            elif item[0] != prev[0]:
                cells.append("不同源，跳过对比")
            else:
                pairs.append((prev[-1], item[-1]))
                cells.extend([f"{prev[-1]:.2%}", f"{100 * (item[-1] - prev[-1]):+.2f}"])
        print(*cells, sep="\t")
    print(f"本版 {len(values)}/{len(now)} 格可算", end=" ")
    print(f"逐格平均 {mean(values):.2%}，最低 {min(values):.2%}" if values else "")
    if old:
        print(f"同页同序同源 {len(pairs)} 格可比", end=" ")
        if pairs:
            before, after = map(mean, zip(*pairs))
            print(f"平均 {before:.2%} → {after:.2%}，变化 {100 * (after-before):+.2f} 个百分点")
        else:
            print()
    print("仅估算原画几何面积，不计像素取整、透明度、框线、叠格或文字遮挡。动作与构图需目检。")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("export", type=Path, help="导出.json 或清单.json")
    cli.add_argument("--before", type=Path, help="旧版导出.json 或清单.json")
    args = cli.parse_args()
    try:
        report(load(args.export), load(args.before) if args.before else None)
    except (OSError, ValueError, KeyError, IndexError, TypeError, AttributeError) as error:
        cli.error(str(error))
