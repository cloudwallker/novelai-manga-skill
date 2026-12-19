"""本机漫画合成、嵌字与双版本导出。输入为 UTF-8 JSON，全程不调用生图服务。"""
import argparse
from datetime import datetime
import hashlib
import json
from pathlib import Path
import re
import sys
from tempfile import TemporaryDirectory
from uuid import uuid4

from PIL import Image, ImageDraw

from check_pages import Audit, fits, intersects
from manga_placement import arrange, offset
from export_page_pair import export_page_pair
from manga_layout import layouts, render_layout, template_boxes, story_info
from manga_story import STORY, SPREADS, check_turns
from manga_lettering import render_lettering
from manga_opening import TITLE_PAGES, SIZE, add_letter_layers, title_page_info


DEFAULTS = {"layout", "page_size", "background", "font_size", "show_speaker"}
ART_KEYS = {"source", "box", "polygon", "fit", "focus", "trim", "rotation", "border",
            "border_color", "protect_boxes"}
PAGE_KEYS = DEFAULTS | {"page", "panels", "source", "layers", "frame", "protect_boxes",
                        "lettering", "letter_layers", "message_thread", "label", "expected_panels"}
TEXT_KEYS = {"text", "kind", "placement", "panel", "speaker", "box", "tail", "font_path", "size", "color",
             "stroke", "stroke_color", "balloon_fill", "spacing", "padding", "align",
             "outline_color", "outline_width"}


class PageAudit(Audit):
    """保留现有核验器的规则，标准输出只写机器可读结果。"""
    def __init__(self, order, both):
        super().__init__(reading_order=order, require_pairs=both)
        self.notes = []

    def warn(self, at, message):
        self.warnings += 1
        self.notes.append(f"{at} {message}")

    def error(self, at, message):
        raise ValueError(f"{at} {message}")


def fields(item, allowed, where):
    if not isinstance(item, dict):
        raise ValueError(f"{where} 需要 JSON 对象")
    extra = set(item) - allowed
    if extra:
        raise ValueError(f"{where} 含未识别字段 {sorted(extra)}")


def label(value):
    if not isinstance(value, str) or not value.strip():
        raise ValueError("作品名或页名不能为空")
    name = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", value).strip(" .")
    if not name or len(name) > 80 or re.fullmatch(
            r"(?:con|prn|aux|nul|com[1-9]|lpt[1-9])(?:[.].*)?", name, re.IGNORECASE):
        raise ValueError(f"文件名无效或过长 {value!r}")
    return name


def select_pages(spec, selection):
    fields(spec, DEFAULTS | {"title", "pages", "page_start", "reading_order", "page_labels"}, "方案")
    pages = spec.get("pages")
    start = spec.get("page_start", 1)
    if type(start) is not int or start < 1 or not isinstance(pages, list) or not pages:
        raise ValueError("pages 需要非空数组，页号从正整数开始")
    labels = spec.get("page_labels")
    if labels is not None and (not isinstance(labels, list) or len(labels) != len(pages)):
        raise ValueError("page_labels 需要与页数一致")
    defaults = {key: spec[key] for key in DEFAULTS if key in spec}
    plan = {}
    for i, raw in enumerate(pages):
        fields(raw, PAGE_KEYS, f"pages[{i}]")
        n = raw.get("page", start + i)
        if type(n) is not int or n < 1 or n in plan:
            raise ValueError(f"页码无效或重复 {n}")
        page = {**defaults, **raw}
        if labels is not None:
            page.setdefault("label", labels[i])
        if "source" in page:
            if "panels" in page:
                raise ValueError(f"第{n}页不能并用 source 和 panels")
            page["panels"] = [{"source": page.pop("source")}]
            if page.get("layout") not in (*STORY, *TITLE_PAGES, "S1"):
                page["layout"] = raw.get("layout", "original")
        size = page.get("page_size")
        if (page.get("layout") in SPREADS and "page_size" not in raw
                and isinstance(size, list) and len(size) == 2 and all(type(i) is int for i in size)
                and 0 < size[0] < size[1]):
            # 书级竖版尺寸表示一个单页，跨页按两张等宽单页排。页级指定始终优先。
            page["page_size"] = [size[0] * 2, size[1]]
        plan[n] = page
    if selection:
        # 仅处理明确选择的页，允许一次重排不相邻的几页。
        wanted = set()
        for part in selection.split(","):
            if not re.fullmatch(r"[1-9]\d*(?:-[1-9]\d*)?", part):
                raise ValueError("--pages 示例 1,3-5")
            lo, hi = int(part.split("-")[0]), int(part.split("-")[-1])
            found = {n for n in plan if lo <= n <= hi}
            if hi < lo or len(found) != hi - lo + 1:
                raise ValueError(f"指定范围 {part} 有缺页或顺序错误")
            wanted.update(found)
    else:
        wanted = set(plan)
        if len(plan) != max(plan) - min(plan) + 1:
            raise ValueError("完整方案页码不连续，请核对缺页。局部修订可用 --pages 指定页码")
        if len(plan) > 1:
            check_turns(plan)
    return [(n, plan[n]) for n in sorted(wanted)]


def inspect_text(number, info, details, areas, audit):
    dialogue = {}
    for j, entry in enumerate(details):
        tag = f"P{number:02} 文字{j+1}"
        ink = entry["ink_box"]
        if not fits(ink, info["page_size"]):
            raise ValueError(f"{tag} 实际绘制范围越界")
        for k, prior in enumerate(details[:j], 1):
            if intersects(prior["ink_box"], ink):
                audit.warn(tag, f"与文字{k}的绘制范围相交，检查文字、气泡或尾尖重叠")
        for i, area in areas:
            if intersects(ink, area):
                audit.warn(tag, "可能遮挡" + (f"第{i}格" if i else "整页") + f"必保区 {area}")
        p = entry.get("panel")
        if not p:
            continue
        panel = info["panels"][p-1]
        l, t, r, b = panel["box"]
        if not fits(offset(ink, -l, -t), [r-l, b-t]):
            audit.warn(tag, f"实际绘制范围越过第{p}格边界")
        if panel.get("polygon"):
            # 斜格的外接矩形包含相邻分格。仅在文字占用区生成格位蒙版。
            x, y, x1, y1 = ink
            with Image.new("L", (x1-x, y1-y)) as mask:
                poly = [tuple(offset(pt, -x, -y)) for pt in panel["polygon"]]
                ImageDraw.Draw(mask).polygon(poly, fill=255)
                low, high = mask.getextrema()
                if not high:
                    raise ValueError(f"{tag} 完全落在第{p}格多边形外")
                if not low:
                    audit.warn(tag, f"文字或尾尖的外接矩形跨越第{p}格斜边，请核查")
        if entry.get("kind", "dialogue") == "dialogue":
            bubble = {"speaker": entry.get("speaker"), "lines": entry["lines"],
                      "box": offset(entry["box"], -l, -t)}
            if entry.get("tail") is not None:
                bubble["tip"] = offset(entry["tail"], -l, -t)
            dialogue.setdefault(str(p), []).append(bubble)
    return dialogue


def render_one(number, page, root, order, audit, images, only):
    count = page.get("expected_panels")
    if count is not None:
        if type(count) is not int or count < 1:
            raise ValueError("expected_panels 应为正整数")
        audit.expected[number] = count
    if not isinstance(page.get("panels"), list) or not page["panels"]:
        raise ValueError("需要 panels 分格列表或整页 source")
    for key in ("panels", "layers"):
        for i, item in enumerate(page.get(key, []), 1):
            fields(item, ART_KEYS if key == "panels" else ART_KEYS - {"protect_boxes"}, f"{key}[{i}]")
    sheets = page.get("letter_layers", [])
    if not isinstance(sheets, list) or not all(isinstance(s, str) and s.strip() for s in sheets):
        raise ValueError("letter_layers 须为独立透明字层路径数组")
    if not isinstance(page.get("lettering", []), list):
        raise ValueError("lettering 需要数组")
    styled = []
    for i, item in enumerate(page.get("lettering", []), 1):
        if isinstance(item, dict) and "style" in item:
            styled.append(i)
        else:
            fields(item, TEXT_KEYS, f"文字{i}")
    if "frame" in page:
        fields(page["frame"], {"box", "color", "width"}, "frame")
        width = page["frame"].get("width", 2)
        if type(width) is not int or width < 1:
            raise ValueError("外框 width 必须为正整数")
    art, info = render_layout(page, root, order)
    with art:
        if page.get("frame"):
            frame = page["frame"]
            if not fits(frame.get("box"), list(art.size)):
                raise ValueError("外框越界")
            left, top, right, bottom = frame["box"]
            ImageDraw.Draw(art).rectangle((left, top, right-1, bottom-1),
                                           outline=frame.get("color", "#0B0E13"), width=frame.get("width", 2))
        if styled:
            from manga_framed import prepare
            scale = art.width / (3840 if "fold" in info else 1920)
            text = list(page["lettering"])
            for i in styled:
                try:
                    text[i-1] = prepare(text[i-1], scale)
                except ValueError as exc:
                    raise ValueError(f"文字{i} {exc}") from exc
            page = {**page, "lettering": text}
        if "fold" in info:
            protected = page.get("protect_boxes", [])
            if not isinstance(protected, list):
                raise ValueError("整页 protect_boxes 需要矩形数组")
            # 保持双页中线固定，禁止自动向某一侧扩边。
            text = [{**item, "placement": "inside"} for item in page.get("lettering", [])]
            page = {**page, "protect_boxes": [*protected, info["fold"]], "lettering": text}
        clean, entries, areas = arrange(art, info, page, root)
        if only == "clean":
            entries = []
        final, details = render_lettering(clean, entries, root)
        with clean, final:
            if len(entries) != len(details):
                raise ValueError("嵌字条数不符")
            if "message_thread" in page and only != "clean":
                from manga_messages import render_messages
                details.extend(render_messages(final, page["message_thread"], info["art_box"], root))
            for detail in details:
                if detail["placement"] == "outside" and intersects(detail["ink_box"], info["art_box"]):
                    raise ValueError("格外文字覆盖原画，请核对扩边")
            dialogue = inspect_text(number, info, details, areas, audit)
            if sheets and only != "clean":
                info["letter_layers"] = add_letter_layers(final, sheets, root, info, areas, audit, number)
            stem = f"第{number:02}页"
            if page.get("label"):
                stem += "_" + label(page["label"])
            if only:
                suffix = "无嵌字版" if only == "clean" else "嵌字版"
                target = images / f"{stem}_{suffix}.png"
                with target.open("xb") as stream:
                    (clean if only == "clean" else final).save(stream, format="PNG")
                paths = {"page_path": str(target)}
            elif details or sheets:
                paths = export_page_pair(images, stem, clean, final)
            else:
                paths = export_page_pair(images, stem, clean, silent=True)
    record = {**info, **paths, "page": number, "reading_order": order, "dialogue": dialogue,
              "lettering": details,
              "variant": only or "both"}
    audit.page(record, root, number)
    return record


def replay_spec(spec, root):
    """将方案移到记录目录时，保留原素材与字体的解析位置。"""
    from copy import deepcopy
    copy = deepcopy(spec)
    for page in copy["pages"]:
        for art in [page, *page.get("panels", []), *page.get("layers", [])]:
            if "source" in art:
                art["source"] = str((root / art["source"]).resolve())
        if "letter_layers" in page:
            page["letter_layers"] = [str((root/s).resolve()) for s in page["letter_layers"]]
        text_items = list(page.get("lettering", []))
        if isinstance(page.get("message_thread"), dict):
            text_items.append(page["message_thread"])
        for item in text_items:
            if "font_path" in item:
                path = Path(item["font_path"])
                if (root / path).is_file() or path.name != str(path):
                    item["font_path"] = str((root / path).resolve())
    return copy


def write_json(path, data):
    with path.open("x", encoding="utf-8") as output:
        json.dump(data, output, ensure_ascii=False, indent=2, allow_nan=False)
        output.write("\n")


def run(spec_file, *, pages=None, check=False, only=None, strict=False, output_dir=None):
    spec_file = Path(spec_file).resolve(strict=True)
    raw = spec_file.read_bytes()
    spec = json.loads(raw.decode("utf-8-sig"))
    plan = select_pages(spec, pages)
    title = label(spec.get("title", spec_file.stem))
    order = spec.get("reading_order", "ltr")
    audit = PageAudit(order, not only)
    output = Path(output_dir or "output").expanduser().resolve()
    batch = output / f"{title}_{datetime.now():%Y%m%d_%H%M%S}_{uuid4().hex[:8]}"
    gallery, logs = batch / "images", batch / "records"
    result = {"title": title, "check_only": check, "reading_order": order,
              "variant": only or "both", "spec": str(spec_file),
              "spec_sha256": hashlib.sha256(raw).hexdigest(), "pages": [], "warnings": audit.notes}
    if not check:
        output.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=None if check else output, prefix=".manga-") as temp:
        stage = Path(temp).resolve()
        images, reports = stage / "batch/images", stage / "batch/records"
        images.mkdir(parents=True)
        reports.mkdir()
        for n, page in plan:
            try:
                record = render_one(n, page, spec_file.parent, order, audit, images, only)
            except (ValueError, OSError, TypeError, KeyError, IndexError, OverflowError, Image.DecompressionBombError) as exc:
                raise ValueError(f"第{n:02}页 {exc}") from exc
            row = {"page": n, "size": record["page_size"], "panels": len(record["panels"]),
                   "lettering": sum(e.get("role") != "speaker" for e in record["lettering"]),
                   "outside": sum(e.get("role") == "body" for e in record["lettering"]),
                   "edge_padding": record["edge_padding"]}
            if record.get("letter_layers"):
                row["letter_layers"] = len(record["letter_layers"])
            if not check:
                for key in ("page_path", "unlettered_page_path"):
                    if key in record:
                        record[key] = row[key] = str(gallery / Path(record[key]).name)
                name = f"第{n:02}页.json"
                record["spec"] = str(spec_file)
                record["spec_sha256"] = result["spec_sha256"]
                write_json(reports / name, record)
                row["record"] = str(logs / name)
            result["pages"].append(row)
        file_count = len(list(images.glob("*.png")))
        if file_count != len(plan) * (1 if only else 2):
            raise ValueError("计划页数与导出文件数不符")
        if strict and audit.notes:
            raise ValueError("有待复核项，未导出\n" + "\n".join(audit.notes))
        result["image_count"] = 0 if check else file_count
        if check:
            return result
        result.update(directory=str(gallery), manifest=str(logs / "清单.json"))
        result["replay_spec"] = str(logs / "可复跑方案.json")
        write_json(reports / "可复跑方案.json", replay_spec(spec, spec_file.parent))
        write_json(reports / "清单.json", result)
        # Both directories become visible in a single rename on the output volume.
        if batch.exists():
            raise FileExistsError("输出批次已存在，保留原稿")
        (stage / "batch").rename(batch)
        if len(list(gallery.glob("*.png"))) != file_count or not Path(result["manifest"]).is_file():
            raise OSError(f"请核查落盘结果 {gallery} 和 {logs}")
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    cmds = parser.add_subparsers(dest="cmd", required=True)
    ls = cmds.add_parser("layouts", help="列出版式或查询某一版式的实际格位")
    ls.add_argument("layout", nargs="?")
    ls.add_argument("--size", type=int, nargs=2, metavar=("W", "H"))
    ls.add_argument("--order", choices=("ltr", "rtl"), default="ltr")
    cmd = cmds.add_parser("render", help="根据 JSON 合成漫画并自动导出双版")
    cmd.add_argument("spec", type=Path)
    cmd.add_argument("--output-dir", type=Path, help="批次根目录，默认使用当前目录的 output")
    cmd.add_argument("--pages", help="仅重做指定页，例如 1,3-5")
    cmd.add_argument("--check", action="store_true", help="完整试排、回读核验，不保留文件")
    cmd.add_argument("--strict", action="store_true", help="有待复核项时不导出")
    cmd.add_argument("--only", choices=("clean", "lettered"), help="仅在明确只需单版时使用")
    args = parser.parse_args(argv)
    try:
        if args.cmd == "layouts":
            if args.layout in STORY or args.layout == "S1":
                result = story_info(args.layout, args.size, args.order)
            elif args.layout:
                if args.layout in TITLE_PAGES and args.size is None:
                    args.size = list(SIZE)
                if not args.size or min(args.size) < 1:
                    raise ValueError("查询格位时请用 --size 指定实际宽高")
                result = {"id": args.layout, "page_size": args.size, "reading_order": args.order,
                          "boxes": template_boxes(args.layout, args.size, args.order)}
                if args.layout in TITLE_PAGES:
                    result.update(title_page_info(args.layout, args.size, args.order))
            else:
                result = layouts()
        else:
            result = run(args.spec, pages=args.pages, check=args.check, only=args.only,
                         strict=args.strict, output_dir=args.output_dir)
    except (ValueError, OSError, TypeError, KeyError, IndexError, OverflowError, Image.DecompressionBombError) as exc:
        print(json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 1
    print(json.dumps({"ok": True, "result": result}, ensure_ascii=False, allow_nan=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
