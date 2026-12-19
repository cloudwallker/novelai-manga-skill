"""Look up ordered wrestling beats and related panel suggestions offline."""
import argparse
import json

from find_pose import keywords, norm, read_data, search


def composition_for(beats, scenes):
    ids = list(dict.fromkeys(card["id"] for beat in beats for card in beat["cards"]))
    suggestions = []
    for rule in read_data("wrestling-composition.json"):
        cards = [code for code in ids if code in rule["poses"]]
        tags = set(map(norm, rule["scenes"]))
        topics = [topic for topic in scenes if norm(topic) in tags]
        if cards or topics:
            suggestions.append({
                "name": rule["name"], "apply": rule["apply"], "check": rule["check"],
                "for_cards": cards, "for_scenes": topics,
            })
    return suggestions


def run(queries, limit=2, scenes=()):
    if not queries and not scenes:
        raise ValueError("至少提供一个动作或 --scene 场景")
    if limit < 1:
        raise ValueError("--limit 必须为正整数")
    if any(not norm(scene) for scene in scenes):
        raise ValueError("场景名不能为空")
    db = read_data("wrestling-poses.json")
    beats = []
    for query in queries:
        words = keywords(query)
        if not words:
            raise ValueError("每个动作至少需要一个关键词")
        matches = search(db["poses"], words)
        beats.append({"query": query, "matches": len(matches), "cards": matches[:limit]})

    # A missed beat breaks the chain. Never invent an intermediate action.
    options = [{card["id"] for card in beat["cards"]} for beat in beats]
    examples = []
    for seq in db["sequences"]:
        steps = seq["steps"]
        for offset in range(len(beats) - len(steps) + 1):
            if all(code in options[offset + i] for i, (code, _) in enumerate(steps)):
                examples.append(seq)
                break
    composition = composition_for(beats, scenes)
    unmatched = [s for s in scenes if not any(s in rule["for_scenes"] for rule in composition)]
    return {"beats": beats, "examples": examples, "composition": composition, "unmatched_scenes": unmatched}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("beats", nargs="*", help="按剧情顺序列出动作，同一个动作的多个关键词用引号括起来")
    parser.add_argument("--scene", action="append", default=[], help="可重复指定，如落地、读秒、跨页、赛后")
    parser.add_argument("--limit", type=int, default=2, help="每个动作最多返回几张卡")
    args = parser.parse_intermixed_args()
    try:
        result = run(args.beats, args.limit, args.scene)
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
