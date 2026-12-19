# 排版程序与方案格式

[render_manga.py](../scripts/render_manga.py) 在本地读取 UTF-8 JSON、PNG、JPEG 和 WebP。命令从仓库根目录执行。JSON 内的相对路径以方案所在目录为起点，`--output-dir` 以执行命令的目录为起点。

## 先查格位，再试排

```sh
python scripts/render_manga.py layouts
python scripts/render_manga.py layouts three-lead --size 1600 2260
python scripts/render_manga.py layouts T1
python scripts/render_manga.py layouts D2
python scripts/render_manga.py layouts S1
python scripts/render_manga.py layouts S3 --size 1920 1355 --order rtl
```

`layouts` 返回 14 个基础模板、12 个扉页模板、18 个正文或跨页模板。普通网格和 `color-opening` 系列查询坐标时给出 `--size 宽 高`。T、P、D、S 系列可以直接查询默认尺寸。自定义坐标用 `custom`。

| 返回字段 | 用途 |
| --- | --- |
| `boxes` | 底格的外接矩形，顺序与 `panels` 对应。斜格还要看 `panels[].polygon`。 |
| `shots` | 叙事镜头数。它可能多于底格数。 |
| `layers`、`alpha_layers` | 预设叠层和必须有透明留白的层号。层号从 1 开始。 |
| `fold` | 跨页中缝的文字避让区。 |
| `title_boxes` | T 系列扉页预留的标题区域，需另行排字。 |

## 最小输入

假设方案和两张分格图在同一目录。左图要完整展示，右图的左上角留给旁白。

```json
{
  "title": "归航",
  "reading_order": "ltr",
  "pages": [{
    "layout": "two-columns",
    "page_size": [1200, 900],
    "expected_panels": 2,
    "panels": [
      {"source": "sea.png", "fit": "contain"},
      {"source": "beacon.png", "protect_boxes": [[200, 160, 410, 710]]}
    ],
    "lettering": [
      {"panel": 2, "kind": "caption", "box": [20, 24, 320, 100], "text": "灯亮了。"}
    ]
  }]
}
```

已有整页时把页面写成 `{"source":"page.png","lettering":[]}` 即可。默认用 `original` 保持原始像素。图里画出的格线需要人工辨认，整页在程序中算一个底格。可运行的斜格示例见[纸飞机方案](../examples/page.json)。

## 方案字段

- 顶层需要非空 `pages`。可选 `title`、`reading_order`、`page_start`（默认 1）和与页面数量相等的 `page_labels`。单页可指定 `page` 和 `label`。完整导出时页码须连续且不重复。
- `layout`、`page_size`、`background`、`font_size`、`show_speaker` 可设为全书默认值，单页设置优先。`page_size` 表示扩边前的尺寸。已有整页不需要继承书级尺寸时在该页填 `"page_size": null`。
- 每页提供 `source` 或 `panels`，二选一。底格按阅读顺序填入。用 `expected_panels` 核对底格数。每个底格和叠层都要有 `source`。
- 自定义格位使用 `layout: "custom"`。每格填写 `box: [左, 上, 右, 下]` 或 `polygon: [[x, y], …]`。坐标为整页整数像素，矩形右边和下边不含在内。多边形按边界依次给出顶点，避免自交。预设格位无需重复填写坐标。
- `fit` 可用 `cover` 或 `contain`。`focus` 指定两个 0 到 1 的锚点，默认居中。`trim` 是源图校正方向后的预裁切矩形。`rotation` 的范围是 −180 至 180 度。可设 `border` 与 `border_color`。
- `layers` 按绘制顺序提供插图、装饰与透明前景。预设叠层按查得的顺序提供源图，不再填坐标。额外叠层须提供自己的坐标。整页 `frame` 可设置 `box`、`color`、`width`。
- `protect_boxes` 是矩形数组。放在页级时相对整页，放在底格时相对该格左上角。程序只按标注避让，不识别脸和物件。
- `lettering` 是按读序排列的[文字条目](lettering.md)。双人消息用页级 [message_thread](two-person-chat.md)。`letter_layers` 接受透明字层路径列表。

## 预设需要几张图

`D3` 是一个大景加两个插格。把大景放在 `panels`，两个细节放在 `layers`。`D7` 的上下两张图各含两个画面，`expected_panels` 填 2。扉页 `T1` 要把带有坐标的透明人物放在 `layers` 首位。选版细节见[扉页与正文](layouts.md)。

`S1` 只作查询。把 `S1a`、`S1b` 作为相邻两页写入。完整多页方案会检查配对。`S2` 至 `S4` 各占一个页面条目，默认 3840×2710。若书级画布为竖向，跨页自动取双倍宽度，页级尺寸优先。跨页仅在画内排字，检查中缝时加 `--strict`。

右读时预设格位随读向切换，源图本身保持原始朝向。手写的格位、字框、额外图层和保护区域要按最终位置重新计算。

## 导出和修订

```sh
python examples/make_frames.py
python scripts/render_manga.py render examples/page.json --check --strict
python scripts/render_manga.py render examples/page.json --output-dir output --strict
```

| 选项 | 效果 |
| --- | --- |
| `--check` | 完整试排并回读临时图片，退出时清理临时批次。 |
| `--strict` | 将警告也视作失败。例如重复的原图、遮挡保护区或气泡越界。 |
| `--pages 2,4-6` | 只输出指定页面，便于局部修订。 |
| `--only clean` / `--only lettered` | 只导出无嵌字版或只导出嵌字版。 |
| `--output-dir` | 设置批次根目录，默认为当前目录的 `output`。每次导出使用新的子目录。 |

成功时标准输出为 JSON。读取 `result.warnings` 和各页的 `size`、`panels`、`edge_padding`。正式导出的 `directory` 指向批次的 `images`，`manifest`、`replay_spec` 和各页 `record` 指向 `records` 中的文件。重排前复制可复跑方案，替换要改的条目。原素材移动后需要同步更新路径。记录包含本地绝对路径、原句、字体和素材摘要，保留在本地。最后按[交付检查](review.md)核对实物。
