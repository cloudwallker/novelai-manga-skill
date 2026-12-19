"""全彩正文、翻页和跨页格位。保留叙事顺序，坐标只定位，不翻转素材。"""
from check_pages import fits

SPREADS = ("S2", "S3", "S4")
# 从 1 开始数的必要透明层序号。其余插格允许矩形底色。
CUTOUTS = {"P3": (3,), "D5": (1,), "S4": (1, 2, 3)}
# 名称、叙事镜头数、底格列表、叠层列表。每个区域为 (矩形或多边形, 线宽)。
STORY = {
    "P1": ("双人对话正反打", 5,
           [([32, 40, 1888, 806], 6), ([32, 840, 946, 1728], 6), ([970, 840, 1888, 1728], 6), ([32, 1762, 612, 2674], 6), ([636, 1762, 1888, 2674], 6)],
           []),
    "P2": ("省略中间动作", 3,
           [([0, 0, 1920, 960], 0), ([34, 994, 1886, 1532], 6), ([0, 1568, 1920, 2710], 0)],
           []),
    "P3": ("无框情绪大格", 3,
           [([0, 0, 1920, 2710], 0)],
           [([30, 34, 1080, 842], 6), ([1100, 34, 1890, 842], 6), ([444, 866, 1830, 2710], 0)]),
    "P4": ("固定机位三拍", 3,
           [([30, 34, 1890, 892], 6), ([30, 926, 1890, 1784], 6), ([30, 1818, 1890, 2676], 6)],
           []),
    "P5": ("俯视转仰视", 2,
           [([30, 34, 1890, 1068], 6), ([0, 1104, 1920, 2710], 0)],
           []),
    "P6": ("四格停顿", 4,
           [([30, 34, 1890, 670], 6), ([30, 702, 1890, 1338], 6), ([30, 1370, 1890, 2006], 6), ([30, 2038, 1890, 2674], 6)],
           []),
    "D1": ("物件引导视线", 5,
           [([30, 32, 942, 880], 6), ([964, 32, 1890, 880], 6), ([0, 916, 1920, 1886], 0), ([30, 1922, 698, 2676], 6), ([720, 1922, 1890, 2676], 6)],
           []),
    "D2": ("先挤紧再放大", 5,
           [([32, 34, 620, 720], 6), ([642, 34, 1260, 720], 6), ([1282, 34, 1888, 720], 6), ([[0, 752], [1920, 752], [1920, 1348], [0, 1666]], 6), ([[0, 1706], [1920, 1388], [1920, 2710], [0, 2710]], 6)],
           []),
    "D3": ("整景叠小格", 3,
           [([0, 0, 1920, 2710], 0)],
           [([72, 88, 926, 696], 8), ([1148, 442, 1824, 1116], 8)]),
    "D4": ("沿视线揭示物证", 4,
           [([0, 0, 1920, 446], 0), ([36, 478, 1884, 1260], 6), ([36, 1294, 1096, 2672], 6), ([1120, 1294, 1884, 2672], 6)],
           []),
    "D5": ("实景代替格线", 2,
           [([0, 0, 1920, 1320], 0), ([0, 1290, 1920, 2710], 0)],
           [([0, 0, 1920, 2710], 0)]),
    "D6": ("由远到近再拉远", 4,
           [([0, 0, 1920, 890], 0), ([34, 924, 1114, 1694], 6), ([1136, 924, 1886, 1694], 6), ([0, 1728, 1920, 2710], 0)],
           []),
    # 每块原图已含两个镜头。只拼上下两块，保留图内斜缝、插格与前景压框。
    "D7": ("上排斜分双格、下排主格带插格（两张合页）", 4,
           [([0, 0, 1920, 1103], 0), ([0, 1163, 1920, 2710], 0)],
           []),
    "S1a": ("翻页揭示·蓄势", 6,
           [([0, 0, 1920, 984], 0), ([32, 1016, 952, 1830], 6), ([974, 1016, 1888, 1830], 6), ([32, 1864, 636, 2676], 6), ([658, 1864, 1262, 2676], 6), ([1284, 1864, 1888, 2676], 6)],
           []),
    "S1b": ("翻页揭示·亮相", 1,
           [([0, 0, 1920, 2710], 0)],
           []),
    "S2": ("全景跨缝，分格反应", 5,
           [([0, 0, 3840, 1630], 0), ([36, 1668, 886, 2674], 6), ([910, 1668, 1886, 2674], 6), ([1954, 1668, 2888, 2674], 6), ([2912, 1668, 3804, 2674], 6)],
           []),
    "S3": ("半页四拍，另一页登场", 5,
           [([0, 0, 1888, 750], 0), ([34, 784, 936, 1700], 6), ([956, 784, 1888, 1700], 6), ([34, 1734, 1888, 2674], 6), ([1952, 0, 3840, 2710], 0)],
           []),
    "S4": ("双人跨页尾声", 1,
           [([0, 0, 3840, 2710], 0)],
           [([0, 0, 3840, 2710], 0), ([0, 480, 1708, 2710], 0), ([2180, 504, 3840, 2710], 0)]),
}


def native_size(key):
    return [3840 if key in SPREADS else 1920, 2710]


def story_layouts():
    return [{"id": k, "label": name, "count": len(panels), "layer_count": len(layers),
             "shots": shots, "page_size": native_size(k)}
            for k, (name, shots, panels, layers) in STORY.items()]


def story_geometry(key, size, order):
    """size 已由调用程序核验。保留原始顺序，尤其是 S3 的先读半页。"""
    if order not in ("ltr", "rtl"):
        raise ValueError("reading_order 应为 ltr 或 rtl")
    label, shots, panels, layers = STORY[key]
    ow, oh = native_size(key)
    w, h = size

    def xy(x, y):
        x = round(x * w / ow)
        return [w - x if order == "rtl" else x, round(y * h / oh)]

    def region(spec):
        raw, line = spec
        if isinstance(raw[0], list):
            points = [xy(*pt) for pt in raw]
            if len({tuple(pt) for pt in points}) != len(points):
                raise ValueError(f"画布过小，{key} 的斜格已退化")
            item = {"polygon": points}
        else:
            x, y = xy(*raw[:2])
            r, b = xy(*raw[2:])
            rect = [min(x, r), y, max(x, r), b]
            if not fits(rect, size):
                raise ValueError(f"画布过小，{key} 的矩形已退化")
            item = {"box": rect}
        item.update(border=max(1, round(line * min(w / ow, h / oh))) if line else 0,
                    border_color="#291d2b")
        return item

    result = {"id": key, "label": label, "shots": shots, "reading_order": order,
              "page_size": list(size), "background": "#050507" if key == "D7" else "#fffdfa",
              "panels": [region(s) for s in panels], "layers": [region(s) for s in layers],
              "alpha_layers": list(CUTOUTS.get(key, ()))}
    if key in SPREADS:
        # 禁止文字压过中缝，背景和非关键信息可穿过。额外装订留量由项目设置。
        d = max(1, round(w * 32 / ow))
        result["fold"] = [max(0, w // 2 - d), 0, min(w, (w + 1) // 2 + d), h]
    return result


def expand_story(page, spec):
    """把几何模板绑定到本次素材，不改调用方的 JSON 和素材属性。"""
    key = spec["id"]
    bound = {"background": spec["background"], **page, "page_size": spec["page_size"]}
    for group in ("panels", "layers"):
        items, slots = page.get(group, []), spec[group]
        if len(items) < len(slots) or (group == "panels" and len(items) != len(slots)):
            limit = "恰好" if group == "panels" else "至少"
            raise ValueError(f"{key} 的 {group} 需要{limit} {len(slots)} 项，收到 {len(items)} 项")
        out = []
        for i, item in enumerate(items):
            if i < len(slots):
                if "box" in item or "polygon" in item:
                    raise ValueError(f"{key} 的 {group}[{i}] 已有预设坐标，自定格位请用 custom")
                item = {**slots[i], **item}
            out.append(item)
        bound[group] = out
    return bound


def check_turns(plan):
    """完整多页排版中，S1 必须先铺垫后揭示。单独调试某页可走 --pages。"""
    for n, page in plan.items():
        key = page.get("layout")
        if key == "S1a" and plan.get(n+1, {}).get("layout") != "S1b":
            raise ValueError(f"第{n}页 S1a 之后须紧接下一页 S1b，单页修订可用 --pages")
        if key == "S1b" and plan.get(n-1, {}).get("layout") != "S1a":
            raise ValueError(f"第{n}页 S1b 之前缺相邻的 S1a，单页修订可用 --pages")
