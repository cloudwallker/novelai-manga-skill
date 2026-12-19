"""仅在当前格内寻找不挡住已标注区域、能完整显示原文的字框。"""
import math

from PIL import Image, ImageDraw, ImageStat

from check_pages import intersects, numbers
from manga_lettering import measure_inside


def _starts(limit, span, margin, obstacles, axis):
    # 常规网格加上紧靠保护区、既有字框的候选位置。
    last = limit - span - margin
    if last < margin:
        return []
    starts = {margin + round((last - margin) * n / 8) for n in range(9)}
    for rect in obstacles:
        starts.update((rect[axis] - span - margin, rect[axis + 2] + margin))
    return sorted(x for x in starts if margin <= x <= last)


def place_inside(clean, panel, entry, blocked, root, default_size, order):
    """画布、格框和 blocked 用整页坐标，输入尾尖与返回字框用格内坐标。"""
    l, t, r, b = panel["box"]
    w, h = r - l, b - t
    tag = f"第{entry.get('panel', '?')}格"
    tail = entry.get("tail")
    if tail is not None and (entry.get("kind", "dialogue") != "dialogue"
                             or not numbers(tail, 2) or not (0 <= tail[0] < w and 0 <= tail[1] < h)):
        raise ValueError(f"{tag} 请给对白提供格内有效尾尖")
    obstacles = [(a-l, c-t, x-l, y-t) for a, c, x, y in blocked if intersects((l, t, r, b), (a, c, x, y))]
    mask = None
    if panel.get("polygon"):
        mask = Image.new("L", (w, h), 0)
        ImageDraw.Draw(mask).polygon([(x-l, y-t) for x, y in panel["polygon"]], fill=255)
    gray = clean.crop((l, t, r, b)).convert("L")
    best, result, error = math.inf, None, None
    measured = False
    size = entry.get("size", default_size)
    if type(size) is not int or size < 1:
        raise ValueError(f"{tag} size 应为正整数")
    border = panel.get("border", 0)
    # 正常留白优先，拥挤时才靠近格线。不同框宽均重新实测，不用缩字或截断换取位置。
    for margin in (max(border + 1, min(16, round(min(w, h) * .035))), border):
        space = w - 2 * margin
        widths = {round(space * f) for f in (.16, .22, .30, .40, .52, .68, .84, 1)}
        widths.update(size * n for n in (2, 3, 4, 6, 8))
        # 两个保护区中间或保护区与格边之间可能只剩下一个窄栏。
        edges = sorted({0, w, *(v for area in obstacles for v in (area[0], area[2]) if 0 < v < w)})
        widths.update(end - start - 2 * margin for start, end in zip(edges, edges[1:]))
        widths.update(a - 2 * margin for a, _, _, _ in obstacles)
        widths.update(w - x - 2 * margin for _, _, x, _ in obstacles)
        for width in sorted(d for d in widths if 0 < d <= space):
            try:
                prepared, height = measure_inside(entry, width, root, default_size)
            except ValueError as exc:
                error = exc
                continue
            measured = True
            if height + 2 * margin > h:
                continue
            xs = _starts(w, width, margin, obstacles, 0)
            ys = _starts(h, height, margin, obstacles, 1)
            for y in ys:
                for x in xs:
                    box = (x, y, x + width, y + height)
                    footprint = box
                    if tail is not None:
                        tx, ty = tail
                        if x <= tx <= x + width and y <= ty <= y + height:
                            continue
                        pad = prepared.get("outline_width", 2)
                        footprint = (min(x, tx) - pad, min(y, ty) - pad,
                                     max(x + width, tx + 1) + pad, max(y + height, ty + 1) + pad)
                        if min(footprint[:2]) < 0 or footprint[2] > w or footprint[3] > h:
                            continue
                    if any(intersects(footprint, area) for area in obstacles):
                        continue
                    # 优先读序前方及画面边缘，避免过大、过窄和背景反差大的字框。
                    across = (x if order == "ltr" else w - x - width) / w
                    edge = min(x / w, y / h, (w - box[2]) / w, (h - box[3]) / h)
                    score = (14 * y / h + 6 * across + 16 * edge + 60 * width * height / (w * h)
                             + 3 * abs(math.log(width / height / 1.8)))
                    if tail is not None:
                        score += 20 * math.hypot((tx - x - width/2) / w, (ty - y - height/2) / h)
                    if score >= best or (mask is not None and mask.crop(footprint).getextrema()[0] == 0):
                        continue
                    score += ImageStat.Stat(gray.crop(box)).stddev[0]
                    if score < best:
                        best = score
                        result = dict(entry, **prepared, box=list(box))
        if result is not None:
            return result
    reason = f"。测量提示 {error}" if error and not measured else ""
    raise ValueError(f"{tag} 找不到可容纳完整原文并避开保护区和已有文字的位置，请为本条补充合适的格内 box{reason}")
