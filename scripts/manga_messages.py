"""把同一场双人通讯的原句按发送顺序排在画面中间。只改嵌字版。"""
import math
from itertools import groupby

from PIL import Image, ImageDraw, ImageFont, ImageFilter

from check_pages import fits
from manga_fonts import system_font, load_font
from manga_lettering import _wrap

# 各主题按实际人物左右取色，不依赖消息条数或漫画的页序。
_COLORS = {
    "pastel": ("#FFDCEB", "#D6ECFF"),
    "sweet":  ("#FFDCEB", "#D6ECFF"),
    "neutral": ("#FBF8F0", "#E1ECF5"),
    "wechat": ("#FFFFFF", "#A5E985"),
    "wechat-left": ("#A5E985", "#FFFFFF"),
}
_SCALE = 2


def _message_font(spec, size, root):
    return load_font(size * _SCALE, root=root, requested=spec.get("font_path"), weight=500)


def _font_runs(font, texts):
    """系统中文字体含韩文颜文字，单独为缺字的表情选择符号字体。"""
    mapping = {}
    unknown = set("".join(texts)) - set("\r\n")
    for name in (None, "seguiemj.ttf", "seguisym.ttf", "malgun.ttf", "msyh.ttc"):
        if not unknown:
            break
        path = system_font(name) if name else None
        if name and not path:
            continue
        face = ImageFont.truetype(str(path), font.size) if name else font
        missing = bytes(face.getmask(chr(0x10ffff)))
        for char in unknown:
            if char.isspace() or bytes(face.getmask(char)) != missing:
                mapping[char] = face
        unknown.difference_update(mapping)
    if unknown:
        raise ValueError("消息有字体无法显示的字形，请换字体后重排 " + "".join(sorted(unknown)))
    return mapping


class _Runs:
    def __init__(self, mapping):
        self.mapping = mapping

    def runs(self, line):
        for face, group in groupby(line, key=self.mapping.__getitem__):
            yield face, "".join(group)

    def getlength(self, line):
        return sum(face.getlength(s) for face, s in self.runs(line))


def _accent(draw, cx, cy, radius, color, variant):
    """少量角标只用于甜蜜场景，不作为实际消息文本。"""
    def dot(x, y, r):
        x, y, r = cx + x*radius, cy + y*radius, radius*r
        draw.ellipse((x-r, y-r, x+r, y+r), fill=color)
    if variant == 0:
        dot(-.37, -.28, .51)
        dot(.37, -.28, .51)
        shape = [(-.81,0),(.81,0),(0,.88)]
    elif variant == 1:
        for x,y in [(-.78,-.15),(-.3,-.63),(.3,-.63),(.78,-.15)]:
            dot(x,y,.22)
        dot(0,.37,.53)
        return
    else:
        shape = [(0,-1),(.25,-.25),(1,0),(.25,.25),(0,1),(-.25,.25),(-1,0),(-.25,-.25)]
    draw.polygon([(cx+x*radius, cy+y*radius) for x,y in shape], fill=color)


def render_messages(page, thread, art_box, root):
    if not isinstance(thread, dict) or set(thread) - {"left","right","messages","box","size","theme","font_path"}:
        raise ValueError("message_thread 需要左右人物、消息数组和可选排版参数")
    names = [thread.get("left"), thread.get("right")]
    if not all(isinstance(v,str) and v.strip() for v in names) or names[0].strip() == names[1].strip():
        raise ValueError("消息需指定两个不同的人物 left 和 right")
    theme = thread.get("theme","pastel")
    if not isinstance(theme,str) or theme not in _COLORS:
        raise ValueError("消息 theme 可选 pastel、sweet、neutral、wechat 或 wechat-left")
    items = thread.get("messages")
    if not isinstance(items,list) or not items:
        raise ValueError("messages 须按时间提供非空消息数组")
    for i,msg in enumerate(items,1):
        if not isinstance(msg,dict) or set(msg)!={"speaker","text"} or msg["speaker"] not in names:
            raise ValueError(f"第 {i} 条消息须用 speaker 绑定左或右人物，并提供 text")
        if not isinstance(msg["text"],str) or not msg["text"].strip():
            raise ValueError(f"第 {i} 条消息内容为空")
    dx,dy,x1,y1 = art_box
    w,h = x1-dx,y1-dy
    box = thread.get("box",[round(.32*w),round(.08*h),round(.68*w),round(.92*h)])
    if not fits(box,(w,h)):
        raise ValueError("消息区域 box 必须在扩边前的原图内")
    left,top,right,bottom = box
    size = thread.get("size",max(16,round(min(w/42,h/28))))
    if type(size) is not int or size<1 or size>min(right-left,bottom-top):
        raise ValueError("消息字号须为消息区域可容纳的正整数")
    font = _message_font(thread,size,root)
    runs = _Runs(_font_runs(font,[m["text"] for m in items]))
    unit = size*_SCALE
    margin = round(.47*unit)
    padx,pady = round(.72*unit),round(.39*unit)
    gap,row = max(2,round(size*.22)),round(unit*1.4)
    limit = int((right-left)*.89)*_SCALE-2*(margin+padx)
    if limit<unit:
        raise ValueError("中央消息区太窄，请加宽或调整字号")
    stack = []
    for msg in items:
        lines = _wrap(msg["text"],runs,limit)
        width = math.ceil(max(runs.getlength(s) for s in lines)+2*(margin+padx))
        height = len(lines)*row+2*(margin+pady)
        stack.append((msg,lines,math.ceil(width/_SCALE),math.ceil(height/_SCALE)))
    needed = sum(x[3] for x in stack)+gap*(len(items)-1)
    if needed>bottom-top:
        raise ValueError(f"中央消息区高 {bottom-top}px，需 {needed}px，请重排或分段，原句不截断")
    y = dy+top+(bottom-top-needed)//2
    details = []
    for j,(msg,lines,tw,th) in enumerate(stack):
        side = names.index(msg["speaker"])
        x = dx+(right-tw if side else left)
        W,H = tw*_SCALE,th*_SCALE
        panel = Image.new("RGBA",(W,H))
        draw = ImageDraw.Draw(panel)
        bounds = (margin,margin,W-margin-1,H-margin-1)
        r = min(round(.86*unit),(H-2*margin)//2)
        fill = _COLORS[theme][side]
        edge = max(1,round(.055*unit))
        draw.rounded_rectangle(bounds,r,fill=fill,outline="white",width=edge)
        u = W-margin-1 if side else margin
        sign = 1 if side else -1
        mid = H//2
        tail = [(u-sign*(edge+2),mid-unit*.28),(u+sign*unit*.28,mid+unit*.12),
                (u-sign*(edge+2),mid+unit*.29)]
        draw.polygon(tail,fill=fill)
        draw.line(tail,fill="white",width=edge)
        if theme=="sweet" and j in (0,len(items)//2,len(items)-1):
            variant = 0 if j==0 else 2 if j==len(items)-1 else 1
            _accent(draw,margin+r if side else W-margin-r,margin,unit*.37,
                    ("#DF598A","#558BC5")[side],variant)
        for k,line in enumerate(lines):
            tx = margin+padx
            baseline = margin+pady+round(row*(k+.5)+.36*unit)
            for face,s in runs.runs(line):
                draw.text((tx,baseline),s,fill="#273047",font=face,anchor="ls")
                tx += face.getlength(s)
        shadow = Image.new("RGBA",panel.size,(47,37,73))
        mask = panel.getchannel("A").filter(ImageFilter.GaussianBlur(.11*unit))
        shadow.putalpha(mask.point(lambda a: round(a*.19)))
        tile = Image.new("RGBA",panel.size)
        tile.alpha_composite(shadow,(0,round(.08*unit)))
        tile.alpha_composite(panel)
        tile = tile.resize((tw,th),Image.Resampling.LANCZOS)
        page.alpha_composite(tile,(x,y))
        details.append(dict(msg,kind="message",placement="inside",side=("left","right")[side],
                            theme=theme,lines=lines,box=[x,y,x+tw,y+th],ink_box=[x,y,x+tw,y+th],
                            size=size,resolved_font=str(font.path),balloon_fill=fill))
        y += th+gap
    return details
