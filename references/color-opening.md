# 全彩五格扉页

五格扉页用两条通栏交代环境和变化，再用下排三格把视线引向正文。先确认翻到下一页之前，读者应该产生什么疑问。已确定的对白、镜头和读向优先。只需要单幅题图或一大两小的开场时，另见[扉页选版表](layouts.md)。

## 六种下排结构

上方两张通栏各占一格。以下方位按左读描述，数字是底格的阅读序号。

| 模板 | 第 3 至 5 格 | 适合的内容 |
| --- | --- | --- |
| `color-opening` | 左大格，右侧上下两小格 | 一个动作引出细节，再看反应 |
| `color-opening-side` | 左大格，右边两格收窄，外侧另留竖栏 | 需要页边题签或保留一条空白 |
| `color-opening-pair` | 左侧上下两小格，右边一大格 | 两个连续变化最终落在双人同框 |
| `color-opening-portrait` | 左边窄长格，右边两格较宽 | 先读人物立姿，再看两处环境变化 |
| `color-opening-close` | 左侧大近景，右侧上格浅、下格深 | 特写接短暂提示，再给反应留出空间 |
| `color-opening-dialogue` | 左侧宽格，右边两格较窄 | 双人对话后用两个细节补足信息 |

默认合成画布为 1920×2710。用下面的命令查看实际格框。示例模板的下排右侧留出 94 像素。右读查询改用 `--order rtl`，方案中同步设置 `"reading_order": "rtl"`。额外人物、标题和气泡需要按新位置重排。

```sh
python scripts/render_manga.py layouts color-opening-side --size 1920 2710 --order ltr
```

## 先预留前景，再安排五格

1. 第一格用远景或中景让读者认出地点与人物关系。若立绘压在右侧，让关键人物和道具落在左侧，留出上方题签位置。
2. 第二格改变距离或机位，突出一个能引导视线的动作。先把刊头放到草图上，看看它是否遮住眼睛、手和物件。
3. 下排按表中顺序分配动作和反应。遮住文字试读，尤其检查两张小格上下连读时，读者是否过早跳到相邻的大格。
4. 把五格和格线放到底页，用 `layers` 增加跨格人物。把对白、拟声字、刊头和话签分别放入 `lettering` 或 `letter_layers`。同一句话只放一次。系列扉页可复用刊头，话签单独更新。

## 制作透明层

在深浅两种底色上检查人物的发梢、衣摆和道具边缘。真实透明区域能透出底色。白色背景或画出来的棋盘格会挡住下方分格。

已有定位好的透明 PNG 时，给 `layers` 中的条目填写 `source` 和整页像素坐标 `box`。需要从完整立绘裁出可见部分时，可以使用 [place_hero](../scripts/manga_opening.py)。它按比例缩放人物，检查第一道格沟是否有实体轮廓，描白后收在第二条通栏底边以内。

下例从仓库根目录运行。先在 `artwork` 中准备 `p1.png` 至 `p5.png`、带透明背景的 `figure.png` 和一张与整页等大的透明 RGBA 标题层 `title.png`。按立绘实际比例调整坐标。输出文件使用新名称，防止覆盖旧稿。

```python
import json
from pathlib import Path
import sys

sys.path.insert(0, "scripts")
from manga_opening import place_hero

root = Path("artwork")
layout = "color-opening-side"
hero = place_hero(root / "figure.png", root / "overlay.png",
                  layout=layout, x=990, y=90, width=900, edge=6)
hero["source"] = "overlay.png"
page = {
    "layout": layout,
    "expected_panels": 5,
    "panels": [{"source": f"p{i}.png"} for i in range(1, 6)],
    "layers": [hero],
    "letter_layers": ["title.png"]
}
with (root / "opening.json").open("x", encoding="utf-8") as stream:
    json.dump({"reading_order": "ltr", "pages": [page]}, stream, indent=2)
```

`place_hero` 返回的 `box` 已经计入透明边和裁切。移动人物时从原立绘重建可见层。若改画布，传入相应的 `page_size`，同步换算位置、人物宽度和描边。五格自带边框，素材已有完整格线时可给相应底格设 `"border": 0`。

## 试排与交付

```sh
python scripts/render_manga.py render artwork/opening.json --check --strict
python scripts/render_manga.py render artwork/opening.json --strict --output-dir output
```

需要竖排气泡时，参照[中文嵌字](lettering.md)使用 `framed`。自绘气泡可用 [bubble](../scripts/manga_opening.py) 画在等大的透明字层上。尾尖与心声圆点选其一。

核对无嵌字版保留了立绘和五格画面，嵌字版的标题与气泡清晰可读。将两版缩到实际阅读宽度，检查前景跨越格线的位置、下排最后一格和正文第一格是否衔接。成品、记录和双版检查见[排版程序](renderer.md)与[交付检查](review.md)。
