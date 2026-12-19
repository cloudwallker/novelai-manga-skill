"""Grid presets, polygon masks and tiled RGBA compositing for manga pages."""
from contextlib import ExitStack, contextmanager
import math

from PIL import Image, ImageChops, ImageDraw, ImageOps


PAGE_WIDTH = 1600
PAGE_HEIGHT = 2260
MARGIN = 48
GAP = 16


def layout(key, label, *rows):
    return {"id": key, "label": label,
            "rows": [{"weight": height, "panels": widths} for height, widths in rows]}


LAYOUTS = [
    layout("splash", "1 格 · 整页", (1, [1])),
    layout("two-rows", "2 格 · 上下分镜", (1, [1]), (1, [1])),
    layout("two-columns", "2 格 · 左右对开", (1, [1, 1])),
    layout("three-lead", "3 格 · 开场大格", (3, [1]), (2, [1, 1])),
    layout("three-rows", "3 格 · 三段横格", (1, [1]), (1, [1]), (1, [1])),
    layout("four-grid", "4 格 · 田字格", (1, [1, 1]), (1, [1, 1])),
    layout("four-strip", "4 格 · 竖排四格", (1, [1]), (1, [1]), (1, [1]), (1, [1])),
    layout("five-lead", "5 格 · 开场大格", (3, [1]), (2, [1, 1]), (2, [1, 1])),
    layout("five-finale", "5 格 · 收尾大格", (2, [1, 1]), (2, [1, 1]), (3, [1])),
    layout("six-grid", "6 格 · 两列三行", (1, [1, 1]), (1, [1, 1]), (1, [1, 1])),
    layout("seven-lead", "7 格 · 大格起页", (3, [1]), (2, [1, 1, 1]), (2, [1, 1, 1])),
    layout("eight-grid", "8 格 · 两列四行", (1, [1, 1]), (1, [1, 1]), (1, [1, 1]), (1, [1, 1])),
    layout("nine-grid", "9 格 · 九宫格", (1, [1, 1, 1]), (1, [1, 1, 1]), (1, [1, 1, 1])),
    dict(layout("original", "原尺寸叠图", (1, [1])), original_size=True),
]


def spans(extent, weights):
    """Split the available pixels proportionally, keeping both outside margins exact."""
    available = extent - 2 * MARGIN - GAP * (len(weights) - 1)
    total = sum(weights)
    accumulated = 0
    for index, weight in enumerate(weights):
        origin = MARGIN + index * GAP
        start = origin + round(available * accumulated / total)
        accumulated += weight
        yield start, origin + round(available * accumulated / total)


def panel_boxes(template, direction, page_size=(PAGE_WIDTH, PAGE_HEIGHT)):
    rows = template["rows"]
    page_width, page_height = page_size
    boxes = []
    for row, (top, bottom) in zip(rows, spans(page_height, [r["weight"] for r in rows])):
        for left, right in spans(page_width, row["panels"]):
            if direction == "rtl":
                left, right = page_width - right, page_width - left
            boxes.append((left, top, right, bottom))
    return boxes


def polygon_frame(points, size):
    """Validate absolute page coordinates and normalize within the bounding box."""
    if not 3 <= len(points) <= 64:
        raise ValueError("每个分格需要 3 到 64 个多边形顶点")
    if any(not (0 <= x <= size[0] and 0 <= y <= size[1]) for x, y in points):
        raise ValueError("多边形顶点超出画布")
    if points[0] == points[-1]:
        points = points[:-1]
    if len(set(map(tuple, points))) != len(points):
        raise ValueError("分格含重复顶点")
    area = sum(a[0] * b[1] - a[1] * b[0] for a, b in zip(points, points[1:] + points[:1]))
    if not area:
        raise ValueError("分格面积为零")
    xs, ys = zip(*points)
    box = min(xs), min(ys), max(xs), max(ys)
    # Normalize via page coordinates to keep subpixel coverage stable across page sizes.
    w, h = size
    l, t, r, b = box[0] / w, box[1] / h, box[2] / w, box[3] / h
    shape = [((x / w - l) / (r - l), (y / h - t) / (b - t)) for x, y in points]
    if len(shape) == 4 and set(shape) == {(0, 0), (0, 1), (1, 0), (1, 1)}:
        shape = None
    return box, shape


@contextmanager
def read_pixels(image_path):
    with ExitStack() as images:
        image = images.enter_context(Image.open(image_path, formats=("PNG", "JPEG", "WEBP")))
        if image.width * image.height > 100_000_000:
            raise ValueError("原图超过一亿像素")
        if image.getexif().get(274, 1) != 1:
            image = images.enter_context(ImageOps.exif_transpose(image))
        # Convert palette, CMYK and grayscale sources before resampling.
        transparent = "A" in image.getbands() or "transparency" in image.info
        mode = "RGBA" if transparent else "RGB"
        if image.mode != mode:
            image = images.enter_context(image.convert(mode))
        yield image


def rotation_parts(angle):
    radians = math.radians(angle)
    return round(math.cos(radians), 14), round(math.sin(radians), 14)


def rotated_bounds(rect, pivot, angle):
    c, s = rotation_parts(angle)
    px, py = pivot
    corners = [(px + c * (x - px) - s * (y - py), py + s * (x - px) + c * (y - py))
               for x in (rect[0], rect[2]) for y in (rect[1], rect[3])]
    xs, ys = zip(*corners)
    return math.floor(min(xs)), math.floor(min(ys)), math.ceil(max(xs)), math.ceil(max(ys))


def intersection(a, b):
    return max(a[0], b[0]), max(a[1], b[1]), min(a[2], b[2]), min(a[3], b[3])


def tiles(rect, side):
    left, top, right, bottom = rect
    for y in range(top, bottom, side):
        for x in range(left, right, side):
            yield x, y, min(right, x + side), min(bottom, y + side)


def paste_rotation(page, image, bounds, angle, pivot, origin):
    """Inverse-map visible output tiles to premultiplied source pixels."""
    c, s = rotation_parts(angle)
    px, py = pivot
    samples = 1 if angle % 90 == 0 else 3
    with ExitStack() as images:
        ox = px - origin[0] - c * px - s * py
        oy = py - origin[1] + s * px - c * py
        aligned = samples == 1 and float(ox).is_integer() and float(oy).is_integer()
        source = image if aligned else images.enter_context(image.convert("RGBa"))
        for x, y, right, bottom in tiles(bounds, 384):
            w, h = right - x, bottom - y
            ax = px - origin[0] + c * (x - px) + s * (y - py)
            ay = py - origin[1] - s * (x - px) + c * (y - py)
            matrix = (c / samples, s / samples, ax,
                      -s / samples, c / samples, ay)
            with ExitStack() as buffers:
                method = Image.Resampling.NEAREST if aligned else Image.Resampling.BICUBIC
                tile = buffers.enter_context(source.transform(
                    (w * samples, h * samples), Image.Transform.AFFINE, matrix, resample=method))
                if samples > 1:
                    tile = buffers.enter_context(tile.resize((w, h), Image.Resampling.BOX))
                if tile.mode != "RGBA":
                    tile = buffers.enter_context(tile.convert("RGBA"))
                page.alpha_composite(tile, dest=(x, y))


def clip_polygon(image, box, shape):
    left, top, right, bottom = box
    scale = 3
    points = [((left + u * (right - left)) * scale, (top + v * (bottom - top)) * scale) for u, v in shape]
    with Image.new("L", (image.width * scale, image.height * scale), 0) as mask:
        ImageDraw.Draw(mask).polygon(points, fill=255)
        with mask.resize(image.size, Image.Resampling.BOX) as coverage, image.getchannel("A") as alpha:
            with ImageChops.multiply(coverage, alpha) as clipped:
                image.putalpha(clipped)


def paint_rotated_group(page, box, angle, paint):
    pivot = ((box[0] + box[2]) / 2, (box[1] + box[3]) / 2)
    visible = intersection(rotated_bounds(box, pivot, angle), (0, 0, page.width, page.height))
    for region in tiles(visible, 1024):
        # Work backwards from each visible output tile. The two source pixels
        # around each side are needed by bicubic filtering across tile seams.
        x, y, r, b = rotated_bounds(region, pivot, -angle)
        x, y, r, b = intersection((x - 2, y - 2, r + 2, b + 2), box)
        if r <= x or b <= y:
            continue
        with Image.new("RGBA", (r - x, b - y)) as group:
            local = (box[0] - x, box[1] - y, box[2] - x, box[3] - y)
            paint(group, local)
            paste_rotation(page, group, region, angle, pivot, (x, y))


def paint_fixed_frame(page, box, shape, angle, paint):
    """Rotate the panel image while keeping the frame stationary."""
    if not shape and not angle:
        paint(page, box)
        return
    visible = intersection(box, (0, 0, page.width, page.height))
    for x, y, right, bottom in tiles(visible, 1024):
        with Image.new("RGBA", (right - x, bottom - y)) as inside:
            local = (box[0] - x, box[1] - y, box[2] - x, box[3] - y)
            if angle:
                paint_rotated_group(inside, local, angle, paint)
            else:
                paint(inside, local)
            if shape:
                clip_polygon(inside, (box[0] - x, box[1] - y, box[2] - x, box[3] - y), shape)
            page.alpha_composite(inside, dest=(x, y))


def paste_image(page, box, image, fit, focus):
    """Map only the visible tile back onto the source image."""
    left, top, right, bottom = box
    width, height = right - left, bottom - top
    if fit == "cover":
        scale = max(width / image.width, height / image.height)
        crop_width, crop_height = width / scale, height / scale
        sx = (image.width - crop_width) * focus[0]
        sy = (image.height - crop_height) * focus[1]
        x, y, sw, sh = left, top, width, height
    else:
        sx, sy, crop_width, crop_height = 0, 0, image.width, image.height
        scale = min(width / image.width, height / image.height)
        sw, sh = max(1, round(image.width * scale)), max(1, round(image.height * scale))
        if focus == [0.5, 0.5]:
            x, y = left + (width - sw) // 2, top + (height - sh) // 2
        else:
            x = left + round((width - sw) * focus[0])
            y = top + round((height - sh) * focus[1])
    x0, y0 = max(0, x), max(0, y)
    x1, y1 = min(page.width, x + sw), min(page.height, y + sh)
    if x0 >= x1 or y0 >= y1:
        return
    source_box = (max(0, sx + (x0 - x) * crop_width / sw),
                  max(0, sy + (y0 - y) * crop_height / sh),
                  min(image.width, sx + (x1 - x) * crop_width / sw),
                  min(image.height, sy + (y1 - y) * crop_height / sh))
    with image.resize((x1 - x0, y1 - y0), Image.Resampling.LANCZOS, box=source_box) as tile:
        if tile.mode == "RGBA":
            page.alpha_composite(tile, dest=(x0, y0))
        else:
            page.paste(tile, (x0, y0))
