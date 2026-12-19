---
name: novelai-manga
description: 用于 NovelAI、NAI、Noval 漫画的分镜设计、逐格提示词、漫画合页、中文嵌字与交付检查。适合从剧情规划镜头、分析参考页、制作全彩扉页和跨页、用已有图片排版、双人消息分屏、连续动作复核、局部换格或只改对白。可离线合成，实际生图需另有可用工具与授权。
---

# NovelAI 漫画

先确定本次要交付什么。保留指定的原文、角色、格数和已确认的素材。续作从上一页末格开始核对，局部修改只动指定的格或字层。

| 用户的要求 | 执行动作 |
| --- | --- |
| 分析参考、只写分镜或提示词 | 给出相应文字和待核事项。只看实际收到的页面，标记缺页，区分观察与推测。到此结束。 |
| 已有分格，要合成整页 | 清点源图，选格位，标出不能遮挡的区域，试排后导出。 |
| 已有整页，只改字 | 从无字底页或独立字层开始。保留画面像素、读向和其他文字。底图已带字时先说明哪些字无法直接移除。 |
| 需要新图 | 按[制作与裁切](references/production.md)检查授权、生成工具与尺寸。仅在具备这些条件时执行。缺图时列出具体页格，先完成其余可做的部分。 |

## 先定读序和信息出现的时机

新作默认全彩、从左到右再从上到下读（`ltr`）。原稿有明确读向或用户指定右读时用 `rtl`。同步调整同排分格、对白和翻页顺序，保持画中人物与文字的原始朝向。长串图按本次给出的完整方案执行，只有受托设计的部分可以补写。

1. 逐页记下读者在页首知道什么，在哪一格获得新信息，页尾还留下什么问题。选一格承载本页最重要的变化。
2. 每格只写一个可见瞬间。记录景别、相机位置、画面左右、视线、动作终态、说话人和原句。把必须看清的脸、手或线索标为必保区。
3. 先看无字缩略图能否读懂顺序，再按真实台词试占位。镜头关系见[分镜设计](references/direction.md)。动作跳跃时沿上一格的接触点和运动方向往回查。

## 按画面选择工具

| 场景 | 读哪一份指南 |
| --- | --- |
| 选版、章节首页、透明人物跨格 | [选版速查](references/layouts.md)与[全彩扉页](references/color-opening.md) |
| 对话、线索、动作、翻页、跨页 | [正文与跨页](references/color-story.md)。答案要留到下一页时用 `S1a` 接 `S1b`，允许同时看见两页时再选 `S2` 至 `S4`。 |
| 逐格生成、整页直出、上下分块 | [制作与裁切](references/production.md)、[整页与分块](references/page-economy.md)和[六种多格提示结构](references/manga-page-examples.md) |
| 两个人在不同地点互发消息 | [双人分屏](references/two-person-chat.md)。按实际位置绑定左右人物，按发送顺序排消息。 |
| 摔角动作与攻守转换 | 按[动作分镜](references/wrestling.md)检索动作卡，核对动作起点、支撑、接触和结果。保留原定赛制与胜负。 |
| 合页、嵌字或换格 | [排版程序](references/renderer.md)与[中文嵌字](references/lettering.md) |
| 检查缺页、双版和裁切 | [交付检查](references/review.md) |

## 制作整页

以技能目录为命令起点。读取本次分镜和实际源图，在作品工作目录编写 UTF-8 JSON。源图路径相对方案文件解析。使用[示例](examples/page.json)了解字段，不把示例文字带入作品。

```sh
python scripts/render_manga.py layouts
python scripts/render_manga.py layouts D2 --size 1920 2710
python scripts/render_manga.py render artwork/page.json --check --strict
python scripts/render_manga.py render artwork/page.json --strict --output-dir output
```

- 底格按阅读顺序填 `panels`，插图和跨格前景用 `layers`。逐格对照原图与最终蒙版，再定气泡和尾尖。自定义坐标已经是最终位置。
- 原句写入 `lettering`。贴边分格可向相邻页边扩展，两版同步扩边。固定尺寸、跨页或指定格内时选画内排字。独立透明字层用 `letter_layers`。
- 默认从同一底页导出无嵌字版和嵌字版。明确只要一种时用 `--only clean` 或 `--only lettered`。仅改部分页用 `--pages`。有警告时定位原因，确需复用素材等情况经核实后可去掉 `--strict` 并说明原因。
- 核对实际文件、页格数、两版尺寸及有字页的像素差异。先无字通读，再只读文字，最后看成页。报告已完成范围、成品位置和仍需确认的问题。制作记录含本地路径与原文，保留在本地。
