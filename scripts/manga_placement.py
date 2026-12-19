"""先尝试和分格相邻的外缘，失败时在原画布寻找格内字位。"""
from collections import defaultdict
from PIL import Image
from check_pages import fits, intersects, numbers
from manga_lettering import measure_outside
from manga_inside import place_inside


def offset(box, x, y):
    return [v + (x if i % 2 == 0 else y) for i, v in enumerate(box)]


def prepare_text(page, info):
    """有 panel 的文字坐标相对该格，否则是整页坐标。"""
    panels = info["panels"]
    size = info["page_size"]
    areas = []
    for i, panel in enumerate([page, *panels]):
        l, t, r, b = panel["box"] if i else (0, 0, *size)
        boxes = panel.get("protect_boxes", [])
        if not isinstance(boxes, list) or any(not fits(box, [r-l, b-t]) for box in boxes):
            raise ValueError(f"第{i}格必保区无效" if i else "整页必保区无效")
        areas.extend((i, offset(box, l, t)) for box in boxes)
    entries = page.get("lettering", [])
    if not isinstance(entries, list):
        raise ValueError("lettering 需要数组")
    placed = []
    for j, entry in enumerate(entries, 1):
        p = entry.get("panel")
        if p is not None and (type(p) is not int or not 1 <= p <= len(panels)):
            raise ValueError(f"文字{j} 指向无效格号 {p}")
        l, t, r, b = panels[p-1]["box"] if p else (0, 0, *size)
        if not fits(entry.get("box"), [r-l, b-t]):
            raise ValueError(f"文字{j} 字框坐标无效或越界")
        item = dict(entry, box=offset(entry["box"], l, t))
        tail = entry.get("tail")
        if tail is not None:
            if not numbers(tail, 2) or not (0 <= tail[0] < r-l and 0 <= tail[1] < b-t):
                raise ValueError(f"文字{j} 尾尖坐标无效或越界")
            item["tail"] = offset(tail, l, t)
        placed.append(item)
    return placed, areas


def edges(info, panel, order):
    w, h = info["page_size"]
    l, t, r, b = panel["box"]
    # 基础网格默认页边距为 48 px。窄小画布按比例收紧。
    limits = [min(48, round(d * .12)) for d in (w, h)]
    candidates = {
        "top": (t, [l, 0, r, t]), "bottom": (h-b, [l, b, r, h]),
        "left": (l, [0, t, l, b]), "right": (w-r, [r, t, w, b])}
    sides = ("left", "right") if order == "ltr" else ("right", "left")
    for edge in ("bottom", "top", *sides):
        dist, strip = candidates[edge]
        vertical = edge in sides
        axis = 0 if vertical else 1
        if dist > limits[axis]:
            continue
        if dist and any(other is not panel and intersects(strip, other["box"])
                        for other in info["panels"]):
            continue
        # 斜格只在有足够长的实边贴近页边时外排，不凭一个角判断。
        if panel.get("polygon"):
            bound = l if edge == "left" else r if edge == "right" else t if edge == "top" else b
            span = b-t if vertical else r-l
            face = [pt[1-axis] for pt in panel["polygon"] if abs(pt[axis]-bound) <= max(3, limits[axis]//3)]
            if not face or max(face)-min(face) < .7 * span:
                continue
        # 前景穿过格边时，格外文字可能被误认为属于该前景。
        bridge = list(strip)
        bridge[axis + (2 if edge in ("left", "top") else 0)] += 4 if edge in ("left", "top") else -4
        if any(intersects(bridge, layer["box"]) for layer in info.get("layers", [])):
            continue
        yield edge


def column(items, width, root, font_size, show_speaker):
    """按真实字体算空间。说话人名单独绘制，不改写台词。"""
    pad = max(6, round(font_size * .58))
    text_width = width - 2*pad
    if text_width < 5*font_size:
        return None
    y, prepared = pad, []
    for index, item in items:
        kind = item.get("kind", "dialogue")
        if prepared:
            y += pad
        speaker = item.get("speaker")
        pieces = []
        if kind == "dialogue" and show_speaker and isinstance(speaker, str) and speaker.strip():
            pieces.append(("speaker", {"text": speaker.strip(), "kind": "plain", "color": "#30566A",
                            **({"font_path":item["font_path"]} if "font_path" in item else {}),
                            "size":max(12,round(font_size*.78)), "padding": 1}))
        pieces.append(("body", item))
        for role, part in pieces:
            entry, height = measure_outside(part, text_width, root, font_size)
            entry.pop("panel", None)
            entry.update(placement="outside", source_panel=item["panel"], source_kind=kind,
                         role=role, input_index=index, box=[pad, y, width-pad, y+height])
            prepared.append(entry)
            y += height
    return prepared, y+pad


def plan_edges(groups, info, root, size, show_speaker):
    w, h = info["page_size"]
    padding = {edge:0 for edge in ("top", "bottom", "left", "right")}
    used = defaultdict(list)
    bands = []
    placed = set()
    for p, items in groups.items():
        panel = info["panels"][p-1]
        l, t, r, b = panel["box"]
        for edge in edges(info, panel, info["reading_order"]):
            side = edge in ("left", "right")
            start, end = (t,b) if side else (l,r)
            if any(start < stop and end > begin for begin, stop in used[edge]):
                continue
            widths = (7*size, 9*size, 11*size) if side else (r-l,)
            for width in widths:
                if side and width > w*.27:
                    continue
                try:
                    block = column(items, width, root, size, show_speaker)
                except ValueError:
                    continue
                if not block:
                    continue
                entries, height = block
                if height <= (b-t if side else round(h*.30)):
                    break
            else:
                continue
            used[edge].append((start,end))
            padding[edge] = max(padding[edge],width if side else height)
            bands.append((edge, start, end, width, height, entries))
            placed.update(i for i, item in items)
            break
    return bands, padding, placed


def arrange(clean, info, page, root):
    """扩边不缩放画面，两版共用同一张扩边底页。"""
    entries, groups = [], defaultdict(list)
    panels = info["panels"]
    w,h = clean.size
    size = page.get("font_size", max(16, min(44, round(w/46))))
    if type(size) is not int or size < 1:
        raise ValueError("font_size 须为正整数")
    for i, raw in enumerate(page.get("lettering", []), 1):
        item = dict(raw)
        mode = item.get("placement", "inside" if "box" in item else "auto")
        if mode not in ("inside","auto"):
            raise ValueError(f"文字{i} placement 仅支持 auto 或 inside")
        if "panel" not in item and len(panels)==1 and "box" not in item:
            item["panel"]=1
        p = item.get("panel")
        if p is not None and (type(p) is not int or not 1 <= p <= len(panels)):
            raise ValueError(f"文字{i} 指向无效格号 {p}")
        if not p and "box" not in item:
            raise ValueError(f"文字{i} 请指定 panel 或整页字框")
        if p and mode == "auto" and item.get("kind","dialogue") not in ("sfx","title"):
            groups[p].append((i,item))
        entries.append(item)
    bands, pad, placed = plan_edges(groups, info, root, size, page.get("show_speaker",True))
    inside = [(i,item) for i,item in enumerate(entries,1) if i not in placed]
    fixed = [item for i,item in inside if "box" in item]
    known, areas = prepare_text(dict(page,lettering=fixed),info)
    blocked = [area for _,area in areas] + [item["box"] for item in known]
    internal = []
    for i,item in inside:
        if "box" not in item:
            panel = panels[item["panel"]-1]
            item = place_inside(clean,panel,item,blocked,root,size,info["reading_order"])
            blocked.append(offset(item["box"],*panel["box"][:2]))
        internal.append(item)
    result, _ = prepare_text(dict(page,lettering=internal),info)
    dx,dy = pad["left"],pad["top"]
    offsets = (dx,dy)
    for entry,(i,_) in zip(result,inside):
        entry.update(input_index=i,placement="inside",box=offset(entry["box"],*offsets))
        if entry.get("tail") is not None:
            entry["tail"] = offset(entry["tail"],*offsets)
    if bands:
        expanded = Image.new("RGBA",(dx+w+pad["right"],dy+h+pad["bottom"]),"white")
        expanded.paste(clean,offsets)
        for art in panels+info.get("layers",[]):
            art["box"] = offset(art["box"],*offsets)
            if "polygon" in art:
                art["polygon"] = [offset(pt,*offsets) for pt in art["polygon"]]
        for edge,start,end,width,height,items in bands:
            if edge in ("left","right"):
                x = dx-width if edge=="left" else dx+w
                y = dy+start+(end-start-height)//2
            else:
                x = dx+start
                y = dy-height if edge=="top" else dy+h
            for item in items:
                item["box"] = offset(item["box"],x,y)
                item["edge"] = edge
                if edge == "left" and "align" not in entries[item["input_index"]-1]:
                    item["align"] = "right"
                result.append(item)
    else:
        expanded = clean
    info.update(page_size=list(expanded.size), art_box=[dx,dy,dx+w,dy+h], edge_padding=pad,
                protect_boxes=[offset(box,*offsets) for box in page.get("protect_boxes",[])])
    result.sort(key=lambda e:e["input_index"])
    return expanded, result, [(n,offset(area,*offsets)) for n,area in areas]
