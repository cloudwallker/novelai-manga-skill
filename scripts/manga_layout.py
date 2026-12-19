"""按漫画页记录合成 RGBA 底页。支持模板、裁切、旋转和多边形蒙版。"""
import hashlib
from pathlib import Path

from PIL import Image, ImageColor, ImageDraw

from check_pages import fits, numbers
import manga_composer as composer
from manga_opening import TITLE_PAGES, OPENINGS, PRESETS, SIZE, title_page_info, title_page_rules, opening_frames
from manga_story import STORY, CUTOUTS, native_size, story_geometry, story_layouts, expand_story


def layouts():
    return [{"id": t["id"], "label": t["label"], "count": len(composer.panel_boxes(t, "ltr"))}
            for t in composer.LAYOUTS] + [
                {"id": key, "label": name, "count": len(rects)}
                for key, (name, rects) in OPENINGS.items()] + story_layouts()


def _template(layout_id):
    for t in composer.LAYOUTS:
        if t["id"] == layout_id:
            return t
    raise ValueError(f"未知漫画模板 {layout_id!r}")


def _size(size):
    if isinstance(size, tuple):
        size = list(size)
    if not numbers(size, 2) or min(size) <= 0 or size[0] * size[1] > Image.MAX_IMAGE_PIXELS * 2:
        raise ValueError("page_size 应为两个正整数，且不超过 Pillow 图像像素安全上限")
    return tuple(size)


def _template_frames(layout_id, size, order):
    if order not in ("ltr", "rtl"):
        raise ValueError("reading_order 应为 ltr 或 rtl")
    if layout_id in OPENINGS:
        size = _size(SIZE if size is None else size)
        return size, opening_frames(layout_id, size, order)
    t = _template(layout_id)
    if size is None:
        size = (composer.PAGE_WIDTH, composer.PAGE_HEIGHT)
    size = _size(size)
    if t.get("original_size"):
        frames = [((0, 0, *size), None)]
    else:
        frames = [(box, None) for box in composer.panel_boxes(t, order, size)]
    if not all(fits(list(box), size) for box, _ in frames):
        raise ValueError(f"画布 {size} 无法容纳模板 {layout_id} 的格框和留白")

    return size, frames


def story_info(layout_id, size=None, reading_order="ltr"):
    if layout_id == "S1":
        return {"id": "S1", "pages": [story_info(k, size, reading_order) for k in ("S1a", "S1b")]}
    size = _size(native_size(layout_id) if size is None else size)
    spec = story_geometry(layout_id, size, reading_order)
    spec["boxes"] = [list(_custom_frame(p, size)[0]) for p in spec["panels"]]
    return spec


def template_boxes(layout_id, size, reading_order="ltr"):
    """按最终读序返回模板占用的绝对像素矩形，右、下边界不含。"""
    if layout_id in STORY:
        return story_info(layout_id, size, reading_order)["boxes"]
    _, frames = _template_frames(layout_id, size, reading_order)
    return [list(box) for box, _ in frames]


def _custom_frame(item, size):
    if ("box" in item) == ("polygon" in item):
        raise ValueError("自定义区域须且只能提供 box 或 polygon 之一")
    if "box" in item:
        if not fits(item["box"], size):
            raise ValueError(f"box 超出画布或格式错误 {item['box']}")
        return tuple(item["box"]), None
    points = item["polygon"]
    if not isinstance(points, list) or not all(numbers(p, 2) for p in points):
        raise ValueError("polygon 应由整页像素坐标点 [x,y] 组成")
    return composer.polygon_frame(points, size)


def _source(item, root):
    name = item.get("source")
    if not isinstance(name, str) or not name.strip():
        raise ValueError("缺少源图路径 source")
    path = (root / name).resolve()
    if not path.is_file():
        raise ValueError(f"源图不存在 {path}")
    return path


def _metadata(path):
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1 << 20), b""):
            digest.update(chunk)
        stream.seek(0)
        with Image.open(stream) as original:
            # 校验器对照文件原始宽高，渲染时按 EXIF 校正方向。
            return {"path": str(path), "width": original.width, "height": original.height}, digest.hexdigest()


def _color(value):
    if not isinstance(value, str):
        raise ValueError("颜色应为颜色名称、#RRGGBB 或 #RRGGBBAA")
    return ImageColor.getcolor(value, "RGBA")


def _draw(canvas, frame, item, pixels, floating):
    box, shape = frame
    l, t, r, b = box
    width, height = r - l, b - t
    border = item.get("border", 0)
    if type(border) is not int or not 0 <= border <= min(width, height):
        raise ValueError("border 应为不超过格框短边的非负整数")
    angle = item.get("rotation", 0)
    if type(angle) not in (int, float) or not -180 <= angle <= 180:
        raise ValueError("旋转角度应在 -180 到 180 度之间")
    fit = item.get("fit", "cover")
    if fit not in ("contain", "cover"):
        raise ValueError("fit 应为 contain 或 cover")
    focus = item.get("focus", [0.5, 0.5])
    if not isinstance(focus, list) or len(focus) != 2 or not all(
            type(n) in (int, float) and 0 <= n <= 1 for n in focus):
        raise ValueError("focus 应为 0 到 1 之间的两个数")
    if "trim" in item:
        if not fits(item["trim"], pixels.size):
            raise ValueError("trim 超出源图范围或格式错误")
        pixels = pixels.crop(item["trim"])

    def paste(dst, local):
        composer.paste_image(dst, local, pixels, fit, focus)

    def paint(dst, local):
        composer.paint_fixed_frame(dst, local, shape, 0 if floating else angle, paste)
        if border:
            x, y, right, bottom = local
            draw = ImageDraw.Draw(dst)
            ink = _color(item.get("border_color", "#0B0E13"))
            if shape:
                points = [(x + round(u * (width - 1)), y + round(v * (height - 1))) for u, v in shape]
                draw.line(points + points[:1], fill=ink, width=border, joint="curve")
            else:
                draw.rectangle((x, y, right - 1, bottom - 1), outline=ink, width=border)

    if floating and angle:
        composer.paint_rotated_group(canvas, box, angle, paint)
    else:
        paint(canvas, box)


def render_layout(page, root, reading_order="ltr"):
    """返回 (无嵌字 RGBA 整页, 可合并至 check_pages 制作记录的字段)。"""
    if not isinstance(page, dict) or reading_order not in ("ltr", "rtl"):
        raise ValueError("页面须为对象，读序须为 ltr 或 rtl")
    root = Path(root)
    panels, layers = page.get("panels"), page.get("layers", [])
    if not isinstance(panels, list) or not panels or not isinstance(layers, list):
        raise ValueError("panels 须为非空数组，layers 须为数组")
    if not all(isinstance(item, dict) for item in panels + layers):
        raise ValueError("每个分格或图层都须为对象")
    has_coords = any("box" in p or "polygon" in p for p in panels)
    layout = page.get("layout", "custom" if has_coords else "original")
    size = page.get("page_size")
    if layout == "S1":
        raise ValueError("S1 须拆为相邻的 S1a、S1b 两页")
    if layout in STORY:
        size = _size(native_size(layout) if size is None else size)
        geometry = story_geometry(layout, size, reading_order)
        page = expand_story(page, geometry)
        panels, layers = page["panels"], page["layers"]
    if layout == "custom" or layout in STORY:
        size = _size((composer.PAGE_WIDTH, composer.PAGE_HEIGHT) if size is None else size)
        frames = [_custom_frame(item, size) for item in panels]
    else:
        if has_coords:
            raise ValueError("使用模板时不能重复指定格位，按绝对坐标排版请选 custom")
        if layout == "original" and size is None:
            try:
                with composer.read_pixels(_source(panels[0], root)) as first:
                    size = first.size
            except (OSError, SyntaxError, Image.DecompressionBombError) as error:
                raise ValueError(f"无法读取原尺寸底页 {error}") from error
        size, frames = _template_frames(layout, size, reading_order)
        if len(frames) != len(panels):
            raise ValueError(f"模板 {layout} 要求 {len(frames)} 格，收到 {len(panels)} 格")
    alpha_layers = CUTOUTS.get(layout, ())
    if layout in TITLE_PAGES:
        defaults = title_page_info(layout, size, reading_order)
        alpha_layers = defaults["alpha_layers"]
        if len(layers) < len(alpha_layers):
            raise ValueError("T1 需要在 layers 首层放置透明跨格人物")
        page = {"background": defaults["background"], **page}
    background = page.get("background", "#00000000" if layout == "original" else "white")
    clean = Image.new("RGBA", size, _color(background))
    info = {"page_size": list(size), "reading_order": reading_order, "layout": layout,
            "panels": [], "images": [], "panel_sha256": [], "layers": []}
    if layout in STORY:
        info["shots"] = geometry["shots"]
        if "fold" in geometry:
            info["fold"] = geometry["fold"]
    for i, item in enumerate(panels + layers):
        floating = i >= len(panels)
        if not floating and layout in PRESETS:
            item = {"border": max(1, round(size[0]/320)), "border_color": "#2e1d2a", **item}
        label = f"自由图层 {i + 1 - len(panels)}" if floating else f"格 {i + 1}"
        try:
            frame = _custom_frame(item, size) if floating else frames[i]
            (l, t, r, b), shape = frame
            protected = item.get("protect_boxes", [])
            if not isinstance(protected, list) or not all(fits(p, (r - l, b - t)) for p in protected):
                raise ValueError("protect_boxes 必须为格框内的局部矩形数组")
            path = _source(item, root)
            source, digest = _metadata(path)
            with composer.read_pixels(path) as pixels:
                if floating and i+1-len(panels) in alpha_layers:
                    alpha = pixels.convert("RGBA").getchannel("A")
                    if "trim" in item and fits(item["trim"], pixels.size):
                        alpha = alpha.crop(item["trim"])
                    low, high = alpha.getextrema()
                    if low > 0 or high == 0:
                        raise ValueError("此位置需要有可见内容和透明留白的图层，请检查 Alpha")
                _draw(clean, frame, item, pixels, floating)
                if i + 1 == len(panels) and layout in TITLE_PAGES:
                    title_page_rules(clean, layout, reading_order)
            record = {**item, "source": str(path), "box": [l, t, r, b]}
            if shape:
                record["polygon"] = [[l + round(u * (r - l)), t + round(v * (b - t))] for u, v in shape]
            if floating:
                info["layers"].append({**record, "image": source, "sha256": digest})
            else:
                info["panels"].append(record)
                info["images"].append(source)
                info["panel_sha256"].append(digest)
        except (OSError, ValueError, SyntaxError, Image.DecompressionBombError) as error:
            clean.close()
            raise ValueError(f"{label} {error}") from error
    return clean, info
