"""格内嵌字。按原文分列或分行，测量后交给通用排版器定位、避让和核验。"""
from functools import lru_cache
import math

from PIL import Image, ImageChops, ImageDraw

from check_pages import fits, numbers, odd_breaks
from manga_fonts import load_font
from manga_opening import _center


_COMMON = {"style", "kind", "at", "text", "panel", "size", "placement"}


@lru_cache(maxsize=32)
def _face(kind, size):
    return load_font(size, serif=kind == "caption", weight=560 if kind == "dialogue" else 690)


def prepare(item, scale):
    """at 为气泡中心或旁白上角。先算格内矩形，再由 arrange 统一平移。"""
    kind = item.get("kind", "dialogue")
    if item["style"] != "framed" or kind not in ("dialogue", "caption"):
        raise ValueError("仅支持 framed 样式的 dialogue 和 caption")
    dialogue = kind == "dialogue"
    extra = set(item) - _COMMON - ({"speaker", "tail"} if dialogue else {"dark", "right"})
    if extra:
        raise ValueError(f"{kind} 不使用字段 {sorted(extra)}")
    if item.get("placement", "inside") != "inside" or not numbers(item.get("at"), 2):
        raise ValueError("在画内排字，at 须给出两个整数像素坐标")
    if any(type(item.get(key, False)) is not bool for key in ("right", "dark")):
        raise ValueError("right 与 dark 须为布尔值")
    text = item.get("text")
    if not isinstance(text, str) or not text.strip():
        raise ValueError("请提供原句 text")
    lines = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    if any(not line.strip() for line in lines) or odd_breaks(lines):
        raise ValueError("请按语义分列或分行，避免空行、句读起行或拆开省略号、破折号")
    size = item.get("size", round((44 if dialogue else 40) * scale))
    if type(size) is not int or size < 1 or size > 1920 * scale:
        raise ValueError("请检查字号 size，应为适合当前单页宽度的正整数")
    x, y = item["at"]
    if dialogue:
        w = round((len(lines) * 1.23 + 1.74) * size)
        if len(lines) == 1:
            w += round(19 * scale)
        h = round((max(map(len, lines)) * 1.055 + 1.98) * size)
        box = [round(x-w/2), round(y-h/2), round(x+w/2), round(y+h/2)]
    else:
        face = _face(kind, size)
        w = round(max(face.getlength(v) for v in lines)) + round(78 * scale)
        h = len(lines) * round(size * 1.36) + round(36 * scale)
        if item.get("right"):
            x -= w
        box = [x, y, x+w+1, y+h+1]
    return dict(item, kind=kind, placement="inside", box=box, size=size,
                lines=lines, scale=scale)


def _bubble(layer, box, tail, lines, face, scale, width):
    l, t, r, b = box
    x, y = (l+r)/2, (t+b)/2
    rx, ry = (r-l)/2, (b-t)/2
    # 母版的超椭圆轮廓有轻微起伏。尾巴直接替换弧段，根部没有封口线。
    def power(v):
        return math.copysign(abs(v)**(2/2.85), v)

    points = []
    for i in range(288):
        v = math.pi*i/144
        points.append((round(x+rx*power(math.cos(v))+math.sin(3*v)*2*scale),
                       round(y+ry*power(math.sin(v))+math.cos(5*v)*2.4*scale)))
    if tail is not None:
        tx, ty = tail
        if (abs(tx-x)/rx)**2.85 + (abs(ty-y)/ry)**2.85 <= 1:
            raise ValueError("尾尖应落在气泡外")
        k = min(range(len(points)), key=lambda j: math.dist(points[j], tail))
        points = points[k:] + points[:k]
        if math.dist(points[0], tail) <= width:
            raise ValueError("尾尖离气泡太近，请拉开距离")
        def gap(step):
            for j in range(1, 144):
                if math.dist(points[0], points[step*j]) > math.sqrt(280)*scale:
                    return j
            raise ValueError("气泡过小，无法连接尾尖，请增大字号")
        points = [tail] + points[gap(1):len(points)-gap(-1)+1]
    draw = ImageDraw.Draw(layer)
    draw.polygon(points, fill="white")
    draw.line(points+[points[0]], fill="#2E1D2A", width=width, joint="curve")
    size, ink = face.size, "#321D28"
    stride, pitch = round(size*1.055), round(size*1.19)
    glyphs = Image.new("RGBA", layer.size)
    pen = ImageDraw.Draw(glyphs)
    for i, col in enumerate(lines):
        px = x + ((len(lines)-1)/2-i)*pitch
        for j, char in enumerate(col):
            py = y + (j-(len(col)-1)/2)*stride
            if char == "…":
                radius = max(2*scale, size*.052)
                for shift in (-1, 0, 1):
                    cy = py+size*.28*shift
                    pen.ellipse((px-radius, cy-radius, px+radius, cy+radius), fill=ink)
            elif char in "—－":
                pen.line((px, py-stride*.52, px, py+stride*.52), fill=ink, width=max(1, round(3*scale)))
            else:
                pos = (px+size*.24, py-size*.21) if char in "，。、" else (px, py)
                _center(pen, pos, char, face, ink)
    # 白底与轮廓分离，任一字形碰到轮廓或越出白底都应重排。
    safe = layer.getchannel("R").point(lambda c: 255 if c == 255 else 0)
    if ImageChops.subtract(glyphs.getchannel("A"), safe).getbbox():
        raise ValueError("竖排文字贴到轮廓，请按语义重新分列或分泡")
    layer.alpha_composite(glyphs)


def _caption(layer, box, lines, face, scale, width, dark):
    l, t, r, b = box
    r, b = r-1, b-1
    navy, ivory = "#182838", "#FFF7E7"
    ink, fill, trim = (ivory, navy, "#F5CB87") if dark else (navy, ivory, "#AE753B")
    draw = ImageDraw.Draw(layer)
    draw.rectangle((l, t, r, b), fill=fill, outline=navy, width=width)
    inset = max(width+1, round(10*scale))
    draw.rectangle((l+inset, t+inset, r-inset, b-inset), outline=trim, width=max(1, round(2*scale)))
    for i, line in enumerate(lines):
        y = (t+b)/2 + (i-(len(lines)-1)/2)*round(face.size*1.36)
        _center(draw, ((l+r)/2, y), line, face, ink)


def draw_entry(page, entry):
    """仅在局部透明图层绘制，实测轮廓和尾尖在成页上的占用区。"""
    kind, scale = entry["kind"], entry["scale"]
    face = _face(kind, entry["size"])
    width = max(1, round(4*scale))
    l, t, r, b = entry["box"]
    tail = entry.get("tail")
    tx, ty = tail if tail is not None else (l, t)
    pad = width + math.ceil(3*scale) + 2
    # 偶数偏移保证半像素的取整与整页绘制一致。
    x, y = (min(l, tx)-pad)//2*2, (min(t, ty)-pad)//2*2
    layer = Image.new("RGBA", (max(r, tx)-x+pad, max(b, ty)-y+pad))
    box = (l-x, t-y, r-x, b-y)
    if kind == "dialogue":
        tip = (tx-x, ty-y) if tail is not None else None
        _bubble(layer, box, tip, entry["lines"], face, scale, width)
    else:
        _caption(layer, box, entry["lines"], face, scale, width, entry.get("dark", False))
    left, top, right, bottom = layer.getchannel("A").getbbox()
    ink = [x+left, y+top, x+right, y+bottom]
    if not fits(ink, page.size):
        raise ValueError("气泡轮廓、尾尖或旁白越出画布")
    page.alpha_composite(layer, dest=(x, y))
    return dict(entry, resolved_font=str(face.path), ink_box=ink)
