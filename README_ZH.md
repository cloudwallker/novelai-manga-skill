# NovelAI Manga

给漫画创作者用的分镜技能和本地排版工具。

**把一段剧情拆成镜头，再用已有分格图排出无嵌字版和嵌字版。** 两版共用同一张底页，画幅和裁切一致。改一句对白时，只需重排受影响的页面。

[English](README.md) | 中文 · [快速开始](#快速开始) · [作为技能使用](#作为技能使用) · [排版参数](references/renderer.md)

![纸飞机飞过两个斜分格，在最后的通栏中抵达灯塔](docs/preview.png)

*下面的命令可以复现这页漫画。示例用程序绘制三张分格图，排入一道斜格缝、两处旁白和一个拟声字。*

## 快速开始

准备 Python 3.9 或更高版本，以及能显示中文的字体。建议在虚拟环境中操作。进入仓库根目录后执行以下命令。

```sh
python -m pip install -r requirements.txt
python examples/make_frames.py
python scripts/render_manga.py render examples/page.json --check --strict
python scripts/render_manga.py render examples/page.json --strict
```

第一条排版命令只做试排，退出时清理临时文件。第二条会在 `output/` 下新建批次，打开其中的 `images/` 就能看到两版 PNG。终端返回的 JSON 中列出文件路径和待复核项。

如果找不到中文字体，请把环境变量 `MANGA_FONT` 设为本机的字体文件路径，例如思源黑体或 Noto Sans SC。需要单独设置双线旁白的衬线字体时，使用 `MANGA_SERIF_FONT`。仓库不附带字体。

## 作为技能使用

将仓库内容放在宿主技能目录下名为 `novelai-manga` 的文件夹中，保持各子目录的相对位置。使用 `.agents/skills/` 的项目，入口应为 `.agents/skills/novelai-manga/SKILL.md`。让宿主加载技能后，可以这样提要求。

> 用 $novelai-manga 把这段剧情拆成五格。逐格写出画面发生了什么变化，把谜底留到翻页后。只输出分镜。

> 用 $novelai-manga 按读序排好这三张图，保留灯塔全貌，旁白用我给的原句，导出无嵌字版和嵌字版。

技能说明和详细指南使用中文。Python 工具也能单独运行。需要生成新图时，另行配置可用的生图工具并确认授权。本地排版全程离线，无需账户。

## 换成自己的分格图

从[示例方案](examples/page.json)开始。图像路径相对 JSON 文件所在目录解析。已有整页用 `source`，多张分格用 `panels`。先用 `protect_boxes` 标记脸、手或关键线索，再排文字。

| 要做的事 | 建议先读 |
| --- | --- |
| 从 44 个预设编号中选版，或自定义多边形 | [选版速查](references/layouts.md) · [排版参数](references/renderer.md) |
| 安排动作、翻页和跨页 | [分镜设计](references/direction.md) · [正文模板](references/color-story.md) · [摔角动作](references/wrestling.md) |
| 排对白气泡、旁白框或双人消息 | [中文嵌字](references/lettering.md) · [双人分屏](references/two-person-chat.md) |
| 检查缺页、双版和裁切 | [交付检查](references/review.md) |

```sh
python scripts/render_manga.py layouts
python scripts/render_manga.py layouts D2 --order rtl
python -m unittest discover -s tests -v
```

只改部分页面时，在排版命令后加 `--pages 2,4-6`。只要一版时用 `--only clean` 或 `--only lettered`。字体不同会影响示例的字形和占位。

建议将个人素材和方案放在 `artwork/`。每个批次的 `records/` 包含本地源图路径、原文和可复跑方案。分享前单独检查成品图。默认输出目录和素材目录已加入 Git 忽略规则。

## 分开保存原图与成页

`python scripts/check_pages.py page1.json page2.json` 会检查所给记录中的成页与分格原图、自由图层、独立字层是否指向同一文件。无论记录顺序如何，共用文件都会报错。文件系统提供文件 ID 时也能识别硬链接。核验过程只读。
