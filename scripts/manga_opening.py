"""全彩扉页的格位、透明破框人物、竖排气泡和独立嵌字层。仅做本地排版。"""
from hashlib import sha256
from pathlib import Path
import math

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageOps

from check_pages import fits, odd_breaks
from manga_fonts import load_font

SIZE = (1920, 2710)
# 每行按阅读顺序。右、下为开区间。RTL 仅改变格位，不翻转人物或文字。
PRESETS = {
    "color-opening": ("全彩扉页 · 双通栏和左大右二", [
        (0, 0, 1920, 824),
        (0, 856, 1920, 1678),
        (0, 1712, 1208, 2710),
        (1236, 1712, 1920, 2192),
        (1236, 2222, 1920, 2710)]),
    "color-opening-side": ("全彩扉页 · 右侧留窄白栏", [
        (0, 0, 1920, 803),
        (0, 840, 1920, 1694),
        (0, 1731, 1258, 2710),
        (1271, 1731, 1826, 2162),
        (1271, 2199, 1826, 2710)]),
    "color-opening-pair": ("全彩扉页 · 左二右大双人场面", [
        (0, 0, 1920, 786),
        (0, 818, 1920, 1674),
        (0, 1708, 674, 2254),
        (0, 2282, 674, 2710),
        (700, 1708, 1920, 2710)]),
    "color-opening-portrait": ("全彩扉页 · 左竖右二反转", [
        (0, 0, 1920, 740),
        (0, 772, 1920, 1676),
        (0, 1708, 724, 2710),
        (750, 1708, 1920, 2166),
        (750, 2194, 1920, 2710)]),
    "color-opening-close": ("全彩扉页 · 下排近景和两拍反应", [
        (0, 0, 1920, 780),
        (0, 812, 1920, 1688),
        (0, 1722, 1118, 2710),
        (1144, 1722, 1920, 2186),
        (1144, 2214, 1920, 2710)]),
    "color-opening-dialogue": ("全彩扉页 · 下排双人对话接两件物证", [
        (0, 0, 1920, 810),
        (0, 842, 1920, 1694),
        (0, 1730, 1230, 2710),
        (1258, 1730, 1920, 2198),
        (1258, 2226, 1920, 2710)]),
}


# T 系列扉页共六种。T1 与通用侧栏共用几何，单幅页的区别在取景和留题方式。
_FULL = [(0, 0, *SIZE)]
TITLE_PAGES = {
    "T1": ("扉页 · 五格破框与侧栏", PRESETS["color-opening-side"][1]),
    "T2": ("扉页 · 双人对望与弧线", _FULL),
    "T3": ("扉页 · 中轴三人群像", _FULL),
    "T4": ("扉页 · 大场景与两格细节", [
        (0, 0, 1920, 1934), (0, 1960, 794, 2710), (819, 1960, 1920, 2710)]),
    "T5": ("扉页 · 俯拍静物与斜题签", _FULL),
    "T6": ("扉页 · 双人交接与上下白栏", _FULL),
}
OPENINGS = {**PRESETS, **TITLE_PAGES}
# 标题和章节号的预留区域，仅供试排。
_TITLES = {
    "T1": [(1190, 0, 1890, 150), (930, 1010, 1920, 1688), (1826, 1731, 1920, 2710)],
    "T2": [(60, 1760, 1860, 2590)],
    "T3": [(70, 1780, 1850, 2660)],
    "T4": [(120, 1460, 1800, 1934)],
    "T5": [(120, 1840, 1800, 2570)],
    "T6": [(70, 0, 1850, 130), (70, 2510, 1850, 2710)],
}


def _rect(rect, size, order):
    l, t, r, b = rect
    w, h = size
    x, y = round(l*w/SIZE[0]), round(t*h/SIZE[1])
    x1, y1 = round(r*w/SIZE[0]), round(b*h/SIZE[1])
    if order == "rtl":
        x, x1 = w-x1, w-x
    return x, y, x1, y1


def opening_frames(layout, size, order):
    frames = []
    for raw in OPENINGS[layout][1]:
        box = _rect(raw, size, order)
        if not fits(list(box), size):
            raise ValueError(f"画布太小，无法分出版式 {layout} 所需的格子")
        frames.append((box, None))
    return frames


def title_page_info(layout, size, order):
    return dict(label=TITLE_PAGES[layout][0], background="#331921" if layout == "T4" else "#fff",
                title_boxes=[list(_rect(box, size, order)) for box in _TITLES[layout]],
                alpha_layers=[1] if layout == "T1" else [])


def title_page_rules(canvas, layout, order):
    """底格画完后加格线，跨格人物仍在格线上。右读仅翻转这一层几何。"""
    if layout not in ("T1", "T4"):
        return
    w, h = canvas.size
    def x(n): return round(n*w/SIZE[0])
    def y(n): return round(n*h/SIZE[1])
    def line(n): return max(1, round(n*min(w/SIZE[0], h/SIZE[1])))
    sheet = Image.new("RGBA", canvas.size)
    draw = ImageDraw.Draw(sheet)
    if layout == "T1":
        ink = "#2e1d2a"
        for t in (800, 843, 1691):
            draw.line((0, y(t), w, y(t)), fill=ink, width=line(6))
        for (l, t, r, b), _ in opening_frames(layout, canvas.size, "ltr")[2:]:
            draw.rectangle((l if l else -line(9), t, r-1, b-1 if b<h else h+line(9)),
                           outline=ink, width=line(7))
    else:
        ink = "#f3c780"
        for t in (1933, 1959):
            draw.line((0, y(t), w, y(t)), fill=ink, width=line(4))
        for l in (792, 820):
            draw.line((x(l), y(1959), x(l), h), fill=ink, width=line(4))
        for cx, r in ((761, 5), (806, 9), (851, 5)):
            draw.polygon([(x(cx+dx), y(1946+dy)) for dx, dy in
                          ((0, -r), (r, 0), (0, r), (-r, 0))], fill=ink)
    canvas.alpha_composite(ImageOps.mirror(sheet) if order == "rtl" else sheet)


def save_layer(image, path):
    """保留原件。返回可直接放进方案的绝对路径。"""
    dest = Path(path).resolve()
    if image.mode != "RGBA" or not image.getchannel("A").getbbox():
        raise ValueError("图层为空或缺少 Alpha")
    with dest.open("xb") as out:
        image.save(out, "PNG", compress_level=4)
    return str(dest)


def place_hero(source, dest, *, x=1030, y=100, width=1080, page_size=SIZE,
               layout="color-opening", edge=8, stop=None):
    """保留自然比例，裁去透明边，描白并越过上两格的格沟。返回 layers 条目。"""
    if any(type(i) is not int for i in (x, y, width, edge)) or width < 1 or edge < 0:
        raise ValueError("立绘位置、宽度和描边须为有效整数像素")
    if layout not in PRESETS and layout != "T1":
        raise ValueError("跨格立绘只用于双通栏五格扉页")
    frames = opening_frames(layout, page_size, "ltr")
    upper, lower = frames[0][0], frames[1][0]
    if stop is None:
        stop = lower[3] - max(1, round(page_size[0] / 320))
    if not (0 <= y < upper[3] and lower[1] < stop <= lower[3]):
        raise ValueError("人物须跨过第一道格沟，收在第二格内")
    with Image.open(source) as src:
        im = src.convert("RGBA")
    alpha = im.getchannel("A")
    if alpha.getextrema()[0] != 0:
        raise ValueError("请提供真实透明人物 PNG，白底或画出的棋盘格不能用于破框")
    box = alpha.point(lambda v: 255 if v > 80 else 0).getbbox()
    if not box:
        raise ValueError("透明人物没有可见主体")
    im = im.crop(box)
    target = (width, max(1, round(width*im.height/im.width)))
    if target[0]*target[1] > Image.MAX_IMAGE_PIXELS or edge > min(target):
        raise ValueError("立绘缩放或描边过大")
    im = im.resize(target, Image.Resampling.LANCZOS)
    page = Image.new("RGBA", tuple(page_size))
    page.alpha_composite(im, dest=(x, y))
    mask = page.getchannel("A")
    for row in (upper[3]-1, (upper[3]+lower[1])//2, lower[1]):
        if mask.crop((0, row, page.width, row+1)).getextrema()[1] < 128:
            raise ValueError("格线处未见实体人物，请调整位置或缩放")
    if edge:
        stroke = mask.point(lambda v: 255 if v > 72 else 0)
        stroke = stroke.filter(ImageFilter.MaxFilter(2*edge+1)).filter(ImageFilter.GaussianBlur(.55))
        under = Image.new("RGBA", page.size, "white")
        under.putalpha(stroke)
        page = Image.alpha_composite(under, page)
    page = page.crop((0, 0, page.width, stop))
    bounds = page.getchannel("A").getbbox()
    return {"source": save_layer(page.crop(bounds), dest), "box": list(bounds), "border": 0}


def font(size, path=None, weight=535):
    return load_font(size, requested=path, weight=weight)


def _center(draw, xy, text, face, ink, stroke=0, outline="white"):
    l, t, r, b = draw.textbbox((0, 0), text, font=face)
    draw.text((round(xy[0]-(l+r)/2), round(xy[1]-(t+b)/2)), text, font=face,
              fill=ink, stroke_width=stroke, stroke_fill=outline)


def bubble(layer, box, text, *, size=42, tail=None, thought=(), font_path=None,
           ink="#321d28", line=4):
    """整页坐标，换行分列，右起竖排。白底气泡和尾尖或心声点随字层隐藏。"""
    if layer.mode != "RGBA" or not fits(list(box), layer.size) or (tail and thought):
        raise ValueError("检查透明字层、气泡边界、尾尖和心声点")
    cols = text.split("\n")
    if any(not c.strip() for c in cols) or odd_breaks(cols):
        raise ValueError("请重分竖列，避免空列、标点起列或拆开省略号")
    l, t, r, b = box
    cx, cy = (l+r)/2, (t+b)/2
    rx, ry = (r-l)/2-line, (b-t)/2-line
    if min(rx, ry, size, line) <= 0:
        raise ValueError("无效的气泡尺寸")
    pitch, advance = round(size*1.19), round(size*1.055)
    points = []
    for k in range(256):
        a = math.tau*k/256
        u, v = math.cos(a), math.sin(a)
        points.append((round(cx+rx*math.copysign(abs(u)**.77, u)),
                       round(cy+ry*math.copysign(abs(v)**.77, v))))
    if tail is not None:
        x, y = tail
        if not (line <= x < layer.width-line and line <= y < layer.height-line):
            raise ValueError("尾尖超出画布")
        if abs((x-cx)/rx)**2.6 + abs((y-cy)/ry)**2.6 <= 1:
            raise ValueError("尾尖需在气泡外")
        i = min(range(len(points)), key=lambda j: math.dist(points[j], tail))
        points = [tuple(tail)] + (points[i:]+points[:i])[5:-4]
    face = font(size, font_path)
    glyphs = Image.new("RGBA", (r-l, b-t))
    pen = ImageDraw.Draw(glyphs)
    if len(cols)*pitch > 2*rx or any(len(c)*advance > 2*ry for c in cols):
        raise ValueError("字框过小，请增加宽高或重新分列")
    for i, col in enumerate(cols):
        x = cx-l + ((len(cols)-1)/2-i)*pitch
        for j, ch in enumerate(col):
            y = cy-t + (j-(len(col)-1)/2)*advance
            if ch == "…":
                rr = max(2, round(size*.052))
                for shift in (-.28, 0, .28):
                    v = y+size*shift
                    pen.ellipse((x-rr, v-rr, x+rr, v+rr), fill=ink)
            elif ch == "—":
                pen.line((x, y-advance/2, x, y+advance/2), fill=ink, width=max(2, size//14))
            else:
                xy = (x+size*.24, y-size*.21) if ch in "，。、" else (x, y)
                _center(pen, xy, ch, face, ink)
    safe = Image.new("L", glyphs.size)
    ImageDraw.Draw(safe).polygon([(x-l, y-t) for x, y in points], fill=255)
    safe = safe.filter(ImageFilter.MinFilter(2*(line+2)+1))
    if ImageChops.subtract(glyphs.getchannel("A"), safe).getbbox():
        raise ValueError("竖排文字贴边，请扩大气泡或调整分列")
    d = ImageDraw.Draw(layer)
    d.polygon(points, fill="white")
    d.line(points+[points[0]], fill=ink, width=line, joint="curve")
    for x, y, dot in thought:
        if not fits([x-dot, y-dot, x+dot+1, y+dot+1], layer.size):
            raise ValueError("心声点超出画布")
        d.ellipse((x-dot, y-dot, x+dot, y+dot), fill="white", outline=ink, width=line)
    layer.alpha_composite(glyphs, dest=(l, t))


def add_letter_layers(final, paths, root, info, areas, audit, number):
    """顺序叠加刊头或手工嵌字，按原画区定位，检查实际 Alpha 与必保区。"""
    x, y, r, b = info["art_box"]
    result = []
    for i, name in enumerate(paths, 1):
        path = (root/name).resolve()
        with Image.open(path) as tile:
            if tile.format != "PNG" or tile.mode != "RGBA" or tile.size != (r-x, b-y):
                raise ValueError(f"独立字层须为原画等大的 RGBA PNG，检查 {path.name}")
            mask = tile.getchannel("A")
            if mask.getextrema()[0] or not mask.getbbox():
                raise ValueError(f"字层必须有可见内容和透明留白，检查 {path.name}")
            for p, (l, t, right, bottom) in areas:
                if mask.crop((l-x, t-y, right-x, bottom-y)).getbbox():
                    audit.warn(f"P{number:02} 字层{i}", f"覆盖必保区，检查第{p}格或整页")
            final.alpha_composite(tile, (x, y))
            result.append({"path": str(path), "size": list(tile.size),
                           "sha256": sha256(path.read_bytes()).hexdigest()})
    return result
