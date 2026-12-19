"""按整页像素坐标排字。保留底页和原句，在独立图层上绘制气泡与文字。"""
import math
from pathlib import Path

from PIL import Image, ImageColor, ImageDraw

from manga_fonts import load_font


_SCALE = 2
_INK = "#0B0E13"
_SIZES = {"dialogue": 25, "caption": 25, "sfx": 35, "title": 60, "plain": 25}
_OPEN = "（〔［《〈“‘「『【([{"
_CLOSE = "，。、？！：；）〕］》〉”’」』】,.?!:;)]}"


def _integer(entry, key, default, low=0):
    value = entry.get(key, default)
    if type(value) is not int or value < low:
        raise ValueError(f"{key} 应为不小于 {low} 的整数")
    return value


def _color(value):
    if value is None or value == "transparent":
        return (0, 0, 0, 0)
    if not isinstance(value, str):
        raise ValueError("颜色应为颜色名或 #RRGGBB、#RRGGBBAA 色值")
    return ImageColor.getcolor(value, "RGBA")


def _font(entry, root, kind, size):
    return load_font(size * _SCALE, root=root, requested=entry.get("font_path"),
                     bold=kind in ("sfx", "title"), weight=480)


def _wrap(text, font, limit):
    """保留用户断行。能换行时优先避开行尾开符、行首标点和成对省略号。"""
    lines = []
    for paragraph in text.replace("\r\n", "\n").replace("\r", "\n").split("\n"):
        start = 0
        for end in range(1, len(paragraph) + 1):
            if font.getlength(paragraph[start:end]) <= limit:
                continue
            split = end - 1
            while split > start:
                pair = paragraph[split-1:split+1]
                if pair[0] not in _OPEN and pair[1] not in _CLOSE and pair not in ("……", "——"):
                    break
                split -= 1
            if split == start or font.getlength(paragraph[split:end]) > limit:
                split = end - 1
            if split == start:
                raise ValueError("单个字符已超出字框宽度，请扩大字框或调整字号")
            lines.append(paragraph[start:split])
            start = split
        lines.append(paragraph[start:])
    return lines


def _balloon(draw, bounds, tail, fill, outline, width):
    if tail is None:
        draw.ellipse(bounds, fill=fill, outline=outline, width=width)
        return
    left, top, right, bottom = bounds
    cx, cy = (left + right) / 2, (top + bottom) / 2
    rx, ry = (right - left) / 2, (bottom - top) / 2
    dx, dy = (tail[0] - cx) / rx, (tail[1] - cy) / ry
    distance = math.hypot(dx, dy)
    if distance <= 1:
        raise ValueError("尾尖应落在气泡轮廓外")
    angle = math.atan2(dy, dx)
    gap = min(0.20, math.acos(1 / distance) / 2)
    points = [tail]
    for index in range(145):
        theta = angle + gap + (math.tau - 2 * gap) * index / 144
        points.append((round(cx + rx * math.cos(theta)), round(cy + ry * math.sin(theta))))
    draw.polygon(points, fill=fill)
    if width:
        draw.line(points + [tail], fill=outline, width=width, joint="curve")


def _draw_entry(page, entry, root):
    kind = entry.get("kind", "dialogue")
    text = entry.get("text")
    if kind not in _SIZES or not isinstance(text, str) or not text.strip():
        raise ValueError("需要有效的 kind 和非空 text")
    left, top, right, bottom = entry["box"]
    if (any(type(v) is not int for v in entry["box"])
            or not (0 <= left < right <= page.width and 0 <= top < bottom <= page.height)):
        raise ValueError("box 必须为画布内的整数像素矩形")
    tail = entry.get("tail")
    if tail is not None:
        tx, ty = tail
        if (kind != "dialogue" or type(tx) is not int or type(ty) is not int
                or not (0 <= tx < page.width and 0 <= ty < page.height)):
            raise ValueError("仅对白气泡允许尾尖，tail 必须位于画布内")
    if entry.get("style") == "framed":
        from manga_framed import draw_entry
        return draw_entry(page, entry)
    size = _integer(entry, "size", _SIZES[kind], 1)
    stroke = _integer(entry, "stroke", 2)
    spacing = _integer(entry, "spacing", 3)
    framed = kind in ("dialogue", "caption")
    outline = _integer(entry, "outline_width", 2) if framed else 0
    pad = max(outline, _integer(entry, "padding", 12 if framed else 0))
    align = entry.get("align", "center")
    if align not in ("left", "center", "right"):
        raise ValueError("align 应为 left、center 或 right")
    # 椭圆内使用内接矩形，留出框线和描边的空间。
    w, h = right-left, bottom-top
    inner_w, inner_h = w - 2 * pad, h - 2 * pad
    if kind == "dialogue":
        inner_w = min(inner_w, int((w - 2 * outline) * .75))
        inner_h = min(inner_h, int((h - 2 * outline) * .65))
    if min(inner_w, inner_h) <= 2 * stroke or size > 4 * h:
        raise ValueError("字框过小，请扩大字框或调整字号、间距与描边")
    font = _font(entry, root, kind, size)
    scale = _SCALE
    lines = _wrap(text, font, (inner_w - 2 * stroke) * scale)
    block = "\n".join(lines)
    style = dict(font=font, spacing=spacing * scale, align=align, stroke_width=stroke * scale)
    # 仅为当前文字分配局部图层。尾尖越过框线的部分须参与实际占用区检测。
    x0, y0, x1, y1 = left, top, right, bottom
    if tail is not None:
        x0, y0 = max(0, min(left, tx) - outline), max(0, min(top, ty) - outline)
        x1, y1 = min(page.width, max(right, tx + 1) + outline), min(page.height, max(bottom, ty + 1) + outline)
    layer = Image.new("RGBA", ((x1 - x0) * scale, (y1 - y0) * scale))
    draw = ImageDraw.Draw(layer)
    a, b, c, d = draw.multiline_textbbox((0, 0), block, **style)
    if c - a > inner_w * scale or d - b > inner_h * scale:
        raise ValueError(f"文字溢出，需 {(c-a)/scale:g}×{(d-b)/scale:g}，可用 {inner_w}×{inner_h}，请调整字框或字号")
    l, t = (left - x0) * scale, (top - y0) * scale
    bounds = (l, t, l + w * scale - 1, t + h * scale - 1)
    if framed:
        fill = _color(entry.get("balloon_fill", "#FFF9ED" if kind == "caption" else None))
        border = _color(entry.get("outline_color", _INK))
        if kind == "caption":
            draw.rectangle(bounds, fill=fill, outline=border, width=outline * scale)
        else:
            tip = ((tx - x0) * scale, (ty - y0) * scale) if tail is not None else None
            _balloon(draw, bounds, tip, fill, border, outline * scale)
    color = _color(entry.get("color", _INK))
    if not color[3]:
        raise ValueError("文字颜色完全透明")
    base_x = l + (w - inner_w) * scale // 2
    offset = {"left": 0, "center": .5, "right": 1}[align]
    x = base_x + round((inner_w * scale - (c - a)) * offset) - a
    y = t + (h * scale - (d - b)) // 2 - b
    draw.multiline_text((x, y), block, fill=color, stroke_fill=_color(entry.get("stroke_color", "white")), **style)
    tile = layer.resize((x1 - x0, y1 - y0), Image.Resampling.LANCZOS)
    ink = tile.getchannel("A").getbbox()
    if not ink:
        raise ValueError("嵌字层没有可见像素")
    page.alpha_composite(tile, dest=(x0, y0))
    details = dict(entry, kind=kind, size=size, resolved_font=str(font.path), lines=lines,
                   ink_box=[ink[0] + x0, ink[1] + y0, ink[2] + x0, ink[3] + y0])
    details.setdefault("font_path", str(font.path))
    return details


def render_lettering(clean, entries, font_root):
    """返回叠字后的独立 RGBA 整页和按原顺序记录的逐条排字数据。"""
    if not isinstance(entries, list):
        raise ValueError("lettering 必须为数组")
    page = clean.copy() if clean.mode == "RGBA" else clean.convert("RGBA")
    details = []
    for index, entry in enumerate(entries, 1):
        try:
            if not isinstance(entry, dict):
                raise ValueError("文字条目必须是对象")
            details.append(_draw_entry(page, entry, Path(font_root)))
        except (ValueError, KeyError, OSError, TypeError, OverflowError) as exc:
            raise ValueError(f"第 {index} 条嵌字 {exc}") from exc
    return page, details


def measure_outside(entry, available_width, font_root, default_size):
    """按格外栏宽实测所需高度。返回新条目和含上下内边距的像素高度。"""
    if not isinstance(entry, dict) or type(available_width) is not int or available_width <= 0:
        raise ValueError("格外排字需要文字对象和正整数栏宽")
    kind = entry.get("kind", "dialogue")
    text = entry.get("text")
    if kind not in _SIZES or not isinstance(text, str) or not text.strip():
        raise ValueError("格外排字需要有效的 kind 和非空 text")
    if kind in ("dialogue", "caption"):
        kind = "plain"
    size = _integer(entry, "size", default_size, 1)
    stroke = _integer(entry, "stroke", 0)
    spacing = _integer(entry, "spacing", 3)
    pad = _integer(entry, "padding", max(2, round(size * .12)))
    align = entry.get("align", "center" if kind == "title" else "left")
    if align not in ("left", "center", "right"):
        raise ValueError("align 应为 left、center 或 right")
    prepared = dict(entry, kind=kind, size=size, stroke=stroke, spacing=spacing,
                    padding=pad, align=align)
    prepared.pop("box", None)
    prepared.pop("tail", None)
    inner_w = available_width - 2 * pad
    if inner_w <= 2 * stroke:
        raise ValueError("格外栏宽不足，请加宽栏位或调整描边和内边距")
    font = _font(prepared, Path(font_root), kind, size)
    lines = _wrap(text, font, (inner_w - 2 * stroke) * _SCALE)
    # 与 _draw_entry 使用完全相同的多行字框度量，包括显式空行、描边和行距。
    draw = ImageDraw.Draw(Image.new("RGBA", (1, 1)))
    l, t, r, b = draw.multiline_textbbox((0, 0), "\n".join(lines), font=font,
                                         spacing=spacing * _SCALE, align=align,
                                         stroke_width=stroke * _SCALE)
    if r - l > inner_w * _SCALE:
        raise ValueError("格外文字字形超出栏宽，请加宽栏位或调整字号")
    height = 2 * pad + max(size, 2 * stroke + 1, math.ceil((b - t) / _SCALE))
    return prepared, height


def measure_inside(entry, available_width, font_root, default_size):
    """按格内字框宽度测高，保留气泡、旁白和原有字样，尾尖由定位步骤设置。"""
    if not isinstance(entry, dict) or type(available_width) is not int or available_width <= 0:
        raise ValueError("格内排字需要文字对象和正整数框宽")
    kind = entry.get("kind", "dialogue")
    if kind not in _SIZES:
        raise ValueError("格内文字类型无效")
    framed = kind in ("dialogue", "caption")
    outline = _integer(entry, "outline_width", 2) if framed else 0
    padding = _integer(entry, "padding", 12 if framed else 0)
    pad = max(padding, outline)
    inner_w = available_width - 2 * pad
    if kind == "dialogue":
        inner_w = min(inner_w, int((available_width - 2 * outline) * .75))
    if inner_w <= 0:
        raise ValueError("格内字框太窄，请加宽字框或减小内边距")
    # 先用与实际渲染相同的字体、描边、行距测量无边框的内接文字区。
    probe = dict(entry, padding=0, stroke=entry.get("stroke", 2), align=entry.get("align", "center"))
    try:
        prepared, inner_h = measure_outside(probe, inner_w, font_root, default_size)
    except ValueError as exc:
        raise ValueError(str(exc).replace("格外", "格内").replace("栏宽", "框宽")) from exc
    prepared.update(kind=kind, padding=padding)
    height = inner_h + 2 * pad
    if kind == "dialogue":
        height = max(height, 2 * outline + math.ceil(inner_h / .65))
    return prepared, height
