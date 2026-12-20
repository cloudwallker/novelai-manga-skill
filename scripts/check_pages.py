"""只读核验逐格合页的制作记录。Python 3.9+，Pillow。每页显式给一份当前记录。"""
import argparse
import hashlib
import json
import re
from pathlib import Path

from PIL import Image


def numbers(xs, n):
    return isinstance(xs, list) and len(xs) == n and all(type(x) is int for x in xs)


def fits(box, size, margin=0):
    if not numbers(box, 4):
        return False
    l, t, r, b = box
    return margin <= l < r <= size[0] - margin and margin <= t < b <= size[1] - margin


def intersects(a, b):
    return max(a[0], b[0]) < min(a[2], b[2]) and max(a[1], b[1]) < min(a[3], b[3])


def row_reversed(a, b, order, *, balloon=False):
    """仅比较同排的两个有效框，a 的阅读序号在 b 之前。

    斜分格的外接框可有少量水平交叠。跨行大格只和顶部对齐的格比，
    不把另一列的下半格拉进同排。气泡采用更保守的几何条件。
    """
    height = min(a[3] - a[1], b[3] - b[1])
    overlap_y = min(a[3], b[3]) - max(a[1], b[1])
    if overlap_y < 0.6 * height or abs(a[1] - b[1]) > (0.15 if balloon else 0.25) * height:
        return False
    width = min(a[2] - a[0], b[2] - b[0])
    overlap_x = min(a[2], b[2]) - max(a[0], b[0])
    if overlap_x > (0 if balloon else 0.25 * width):
        return False
    # 用两倍中心横坐标比较，重合或无法区分方向时跳过。
    delta = (b[0] + b[2]) - (a[0] + a[2])
    return delta < 0 if order == "ltr" else delta > 0


def odd_breaks(lines):
    lines = [s.strip() for s in lines]
    for a, b in zip(lines, lines[1:]):
        if a.endswith(tuple("（〔［《〈“‘「『【")) or b.startswith(tuple("，。、？！：；）〕］》〉”’」』】")):
            return True
        if any(a.endswith(c) and b.startswith(c) and (len(a) - len(a.rstrip(c))) % 2 for c in "…—"):
            return True
    return False


class Audit:
    def __init__(self, margin=0, expected=None, reading_order="ltr", require_pairs=False):
        self.require_pairs = require_pairs
        if reading_order not in ("ltr", "rtl"):
            raise ValueError("reading_order 须为 ltr 或 rtl")
        self.reading_order = reading_order
        self.side = "左" if reading_order == "ltr" else "右"
        self.expected = expected or {}
        self.errors = self.warnings = self.count = 0
        self.pages, self.sources, self.outputs = set(), {}, {}
        self.margin = margin
        self.source_files = {}

    def error(self, at, message):
        self.errors += 1
        print("错误", at, message)

    def warn(self, at, message):
        self.warnings += 1
        print("复核", at, message)

    def image(self, at, root, path, size, digest=None, *, source=False, paired=False):
        if not isinstance(path, str) or not path or not numbers(size, 2) or min(size) < 1:
            return self.error(at, "无有效路径或尺寸")
        try:
            file = root / path
            with file.open("rb") as stream:
                stat = file.stat()
                identity = (stat.st_dev, stat.st_ino) if stat.st_ino else file.resolve()
                if source:
                    if identity in self.outputs:
                        self.error(at, f"与 {self.outputs[identity]} 共用成页文件，请保留独立原图")
                    self.source_files.setdefault(identity, at)
                    actual = hashlib.sha256()
                    for block in iter(lambda: stream.read(1 << 20), b""):
                        actual.update(block)
                    key = actual.hexdigest()
                    if not isinstance(digest, str) or digest.lower() != key:
                        self.error(at, "原图 SHA-256 不符或缺失")
                    if key in self.sources:
                        self.warn(at, f"原图与 {self.sources[key]} 相同，确认允许复用")
                    self.sources.setdefault(key, at)
                    stream.seek(0)
                else:
                    if identity in self.source_files:
                        self.error(at, f"与 {self.source_files[identity]} 共用原图文件，请另存成页")
                    if identity in self.outputs:
                        self.error(at, f"与 {self.outputs[identity]} 指向同一成页文件")
                    self.outputs.setdefault(identity, at)
                with Image.open(stream) as pic:
                    pic.load()
                    if list(pic.size) != size:
                        self.error(at, "像素尺寸与记录不符")
                    if paired:
                        if pic.format != "PNG":
                            self.error(at, "两版均须为 PNG")
                        return hashlib.sha256(pic.convert("RGBA").tobytes()).digest()
        except (OSError, ValueError, SyntaxError, RuntimeError, Image.DecompressionBombError):
            self.error(at, "图片不存在或无法解码")

    def bubbles(self, at, size, items, protected):
        if not isinstance(protected, list) or not all(fits(box, size) for box in protected):
            self.warn(at, "必保区须为格内矩形数组，检查裁切或坐标")
            protected = []
        previous = []
        if not isinstance(items, list):
            return self.error(at, "对白须为数组")
        for n, b in enumerate(items, 1):
            tag = f"{at} 气泡{n}"
            if not isinstance(b, dict):
                self.error(tag, "气泡记录无效")
                continue
            if not fits(b.get("box"), size):
                self.warn(tag, "气泡框缺失或超出格内范围")
            else:
                box = b["box"]
                if any(intersects(box, zone) for zone in protected):
                    self.warn(tag, "气泡外框与必保区相交，检查遮挡")
                for earlier, other in previous:
                    if intersects(box, other):
                        self.warn(tag, f"与气泡{earlier}外框相交，核对连接泡或重叠")
                    elif row_reversed(other, box, self.reading_order, balloon=True):
                        self.warn(tag, f"与气泡{earlier}近似同排，气泡{earlier}应在其{self.side}侧，核对发言先后")
                previous.append((n, box))
            tip = b.get("tip")
            if tip is not None and (not numbers(tip, 2) or not all(0 <= x < m for x, m in zip(tip, size))):
                self.warn(tag, "尾尖坐标无效或出格")
            if not isinstance(b.get("speaker"), str) or not b["speaker"].strip():
                self.warn(tag, "未标明说话人或旁白归属")
            lines = b.get("lines")
            if not isinstance(lines, list) or not lines or not all(isinstance(s, str) and s.strip() for s in lines):
                self.warn(tag, "文字行缺失或含空行")
            elif odd_breaks(lines):
                self.warn(tag, "检查行首行尾标点或成对省略号、破折号")

    def page(self, data, root, index):
        if not isinstance(data, dict) or type(data.get("page")) is not int or data["page"] < 1:
            return self.error(f"记录{index}", "无有效正整数页码")
        number = data["page"]
        at = f"P{number:02}"
        if number in self.pages:
            return self.error(at, "重复页码，请仅保留本次选定版本")
        self.pages.add(number)
        declared = data.get("reading_order")
        if isinstance(declared, str):
            declared = declared.strip().lower()
        if declared in (None, ""):
            self.warn(at, f"缺少 reading_order 声明，按 {self.reading_order} 检查格位")
        elif declared not in ("ltr", "rtl"):
            self.error(at, "reading_order 须为 ltr 或 rtl")
        elif declared != self.reading_order:
            self.error(at, f"声明 reading_order={declared}，预期 {self.reading_order}")
        size = data.get("page_size")
        paired = self.require_pairs or "unlettered_page_path" in data
        if paired:
            final = self.image(at + " 嵌字版", root, data.get("page_path"), size, paired=True)
            base = self.image(at + " 无嵌字版", root, data.get("unlettered_page_path"), size, paired=True)
        else:
            self.image(at, root, data.get("page_path"), size)
        panels, images, hashes = (data.get(k) for k in ("panels", "images", "panel_sha256"))
        if not all(isinstance(v, list) and v for v in (panels, images, hashes)):
            return self.error(at, "格框、原图和哈希须为非空数组")
        if not len(panels) == len(images) == len(hashes):
            self.error(at, f"格框/原图/哈希数量不符 {len(panels)}/{len(images)}/{len(hashes)}")
        self.count += len(panels)
        if number in self.expected and len(panels) != self.expected[number]:
            self.error(at, f"分镜要求 {self.expected[number]} 格，记录为 {len(panels)} 格")
        dialogue = data.get("dialogue", {})
        if not isinstance(dialogue, dict):
            self.error(at, "对白映射格式错误")
            dialogue = {}
        if paired and (any(dialogue.values()) or data.get("lettering") or data.get("letter_layers")) and final is not None and final == base:
            self.error(at, "有文字记录但两版像素相同，检查是否漏嵌字")
        if "art_box" in data and numbers(size, 2):
            pad = data.get("edge_padding")
            if not isinstance(pad, dict) or not all(type(pad.get(k)) is int and pad[k] >= 0
                                                    for k in ("left", "top", "right", "bottom")):
                self.error(at, "缺少有效的四边扩展记录")
            elif not fits(data["art_box"], size) or data["art_box"] != [
                    pad["left"], pad["top"], size[0]-pad["right"], size[1]-pad["bottom"]]:
                self.error(at, "原画区和扩边尺寸不符")
            for n, layer in enumerate(data.get("layers", []), 1):
                img = layer.get("image", {}) if isinstance(layer, dict) else {}
                if not isinstance(img, dict):
                    self.error(at, "自由图层记录无效")
                    continue
                self.image(f"{at} 自由图层{n}", root, img.get("path"),
                           [img.get("width"), img.get("height")], layer.get("sha256") if isinstance(layer, dict) else None,
                           source=True)
        for n, layer in enumerate(data.get("letter_layers", []), 1):
            if not isinstance(layer, dict):
                self.error(at, "字层记录无效")
                continue
            self.image(f"{at} 独立字层{n}", root, layer.get("path"), layer.get("size"),
                       layer.get("sha256"), source=True)
        if set(dialogue) - {str(i + 1) for i in range(len(panels))}:
            self.error(at, "对白指向无效格号，格号从 1 开始")
        # 逐对比较，覆盖两列不等高导致同排格序号不相邻的情况。
        previous_panels = []
        for i, panel in enumerate(panels):
            tag = f"{at} 格{i+1}"
            img = images[i] if i < len(images) and isinstance(images[i], dict) else {}
            src = [img.get("width"), img.get("height")]
            self.image(tag, root, img.get("path"), src, hashes[i] if i < len(hashes) else None, source=True)
            if not isinstance(panel, dict) or not numbers(size, 2) or not fits(panel.get("box"), size):
                self.error(tag, "格框无效或超出画布")
                continue
            for earlier, other in previous_panels:
                if row_reversed(other, panel["box"], self.reading_order):
                    self.error(tag, f"同排格序与 {self.reading_order} 冲突，格{earlier}应在格{i+1}{self.side}侧")
            previous_panels.append((i + 1, panel["box"]))
            if self.margin and not fits(panel["box"], size, self.margin):
                self.warn(tag, "格框超出版心，确认是否有意出血")
            if "roi" in panel and numbers(src, 2) and not fits(panel["roi"], src):
                self.warn(tag, "裁切区域超出原图或无效")
            l, t, r, b = panel["box"]
            self.bubbles(tag, [r - l, b - t], dialogue.get(str(i + 1), []), panel.get("protect_boxes", []))

    def finish(self, span=None):
        if span is None and self.pages:
            span = min(self.pages), max(self.pages)
        if span:
            first, last = span
            for n in sorted(self.pages):
                if n > last or n < span[0]:
                    self.error(f"P{n:02}", "页码不在指定范围")
                    continue
                if n > first:
                    self.error(f"P{first:02}–P{n-1:02}" if n > first+1 else f"P{first:02}", "缺页")
                first = n + 1
            if first <= last:
                self.error(f"P{first:02}–P{last:02}" if first < last else f"P{first:02}", "缺页")
        print(f"{len(self.pages)} 页 {self.count} 格，错误 {self.errors}，待复核 {self.warnings}")
        return int(bool(self.errors))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--range", dest="span", metavar="1-10", help="含首尾，省略时只查所给页码间的缺口")
    parser.add_argument("--require-pairs", action="store_true", help="逐页核验嵌字版和无嵌字版两份 PNG")
    parser.add_argument("--margin", type=int, default=0, help="版心四边统一留白像素")
    parser.add_argument("--counts", help="配合 --range，按页码升序提供分镜格数，如 5,4")
    parser.add_argument("--reading-order", choices=("ltr", "rtl"), default="ltr",
                        help="作品预期读序，默认 ltr 从左向右，明确右读时指定 rtl")
    parser.add_argument("records", nargs="+", type=Path)
    args = parser.parse_args()
    if args.margin < 0:
        parser.error("边距须为非负整数")
    if args.span is not None:
        if not re.fullmatch(r"[1-9]\d*-[1-9]\d*", args.span):
            parser.error("范围格式示例 8-8 或 1-10")
        args.span = tuple(map(int, args.span.split("-")))
        if args.span[0] > args.span[1]:
            parser.error("范围首项须小于或等于末项")
    expected = {}
    if args.counts is not None:
        if not args.span or not re.fullmatch(r"[1-9]\d*(?:,[1-9]\d*)*", args.counts):
            parser.error("--counts 需要 --range 和逗号分隔的正整数")
        first, last = args.span
        counts = args.counts.split(",")
        if len(counts) != last - first + 1:
            parser.error("格数列表长度与页码范围不一致")
        expected = dict(enumerate(map(int, counts), first))
    audit = Audit(args.margin, expected, args.reading_order, args.require_pairs)
    for i, path in enumerate(args.records, 1):
        try:
            data = json.loads(path.read_text(encoding="utf-8-sig"))
        except (OSError, ValueError, RecursionError):
            audit.error(f"记录{i}", "文件或 JSON 无法读取")
            continue
        audit.page(data, path.parent, i)
    return audit.finish(args.span)


if __name__ == "__main__":
    raise SystemExit(main())
