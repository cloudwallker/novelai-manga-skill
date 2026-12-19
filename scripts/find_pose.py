"""Search the bundled wrestling storyboard cards by name, framing, or action."""
import argparse
import json
from pathlib import Path
import re
import unicodedata


REF = Path(__file__).resolve().parents[1] / "references"
GROUPS = {"S": "争位", "H": "站立", "T": "摔投", "F": "腾空与绳角", "G": "压制与解围", "L": "牵制"}


def read_data(name):
    return json.loads((REF / name).read_text(encoding="utf-8-sig"))


def norm(text):
    return re.sub(r"[\s‐‑–—_-]+", "", unicodedata.normalize("NFKC", text).casefold())


def keywords(text):
    return [norm(word) for word in text.split() if norm(word)]


def score(card, words):
    # Narrow queries favor exact names, then partial names, then shot details.
    labels = [norm(card[k]) for k in ("id", "name", "en")] + list(map(norm, card["aliases"]))
    subject = norm("|".join([card["group"], card["camera"], card["key"]]))
    detail = norm("|".join(card[k] for k in ("a", "b", "before", "after", "prompt")))
    total = 0
    for word in words:
        if word in labels:
            continue
        if any(word in label for label in labels):
            total += 1
        elif word in subject:
            total += 2
        elif word in detail:
            total += 3
        else:
            return None
    return total


def search(poses, words, group=None):
    ranked = []
    for card in poses:
        if group and not card["id"].startswith(group):
            continue
        rank = score(card, words)
        if rank is not None:
            ranked.append((rank, card))
    return [card for _, card in sorted(ranked, key=lambda hit: hit[0])]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("keywords", nargs="*", help="编号、招式名或画面关键词，按交集检索")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--group", type=str.upper, choices=GROUPS,
                      help="，".join(f"{k} {v}" for k, v in GROUPS.items()))
    mode.add_argument("--sequences", action="store_true", help="查找按动作编号串联的分镜")
    parser.add_argument("--limit", type=int, default=8, help="最多返回几项")
    parser.add_argument("--full", action="store_true", help="展示完整卡片")
    parser.add_argument("--json", action="store_true", help="输出 JSON 数组")
    args = parser.parse_args()
    if args.limit < 1:
        parser.error("--limit 必须为正整数")
    words = keywords(" ".join(args.keywords))
    if args.keywords and not words:
        parser.error("请输入有效的检索词")
    try:
        db = read_data("wrestling-poses.json")
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    if args.sequences:
        names = {card["id"]: card["name"] for card in db["poses"]}
        hits = []
        for seq in db["sequences"]:
            terms = [seq["title"]] + [code + names[code] + text for code, text in seq["steps"]]
            if all(word in norm("|".join(terms)) for word in words):
                hits.append(seq)
    else:
        hits = search(db["poses"], words, args.group)
    results = hits[:args.limit]
    if args.json:
        print(json.dumps(results, ensure_ascii=False, indent=2))
    elif not hits:
        print("未命中，可换用别名或减少关键词。")
    elif args.sequences:
        for seq in results:
            print(seq["title"])
            for code, text in seq["steps"]:
                print(f"  {code} {names[code]}　{text}")
    else:
        for card in results:
            print(" · ".join(card[k] for k in ("id", "name", "en", "key")))
            if args.full or len(hits) == 1:
                for key, label in (("before", "前格"), ("a", "A"), ("b", "B"),
                                   ("camera", "取景"), ("after", "后格"), ("prompt", "英文构图片段")):
                    print(f"  {label}　{card[key]}")


if __name__ == "__main__":
    main()
