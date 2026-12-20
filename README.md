# NovelAI Manga

An agent skill and local page renderer for manga creators.

**Turn a scene into a shot list, then compose your panels into a clean page and a lettered page.** Both PNGs share the same artwork, cropping and canvas. Change a line of dialogue and render just the affected page.

English | [中文](README_ZH.md) · [Quick start](#quick-start) · [Use the skill](#use-the-skill) · [Page format](references/renderer.md)

![A paper plane crosses two diagonal panels and reaches a lighthouse in the final wide panel](docs/preview.png)

*The example below renders this page from three programmatically drawn panels. It uses a diagonal gutter, two captions and a sound effect.*

## Quick start

Use Python 3.9 or later and a font that contains Chinese characters. Run these commands from the repository root. A virtual environment is recommended.

```sh
python -m pip install -r requirements.txt
python examples/make_frames.py
python scripts/render_manga.py render examples/page.json --check --strict
python scripts/render_manga.py render examples/page.json --strict
```

The first render command checks the layout and discards its temporary files. The second writes a new batch under `output/`. Open `images/` for the two PNGs. The JSON response lists their paths and any warnings.

If no suitable font is found, set `MANGA_FONT` to a local font file such as Noto Sans SC. Set `MANGA_SERIF_FONT` for framed captions if needed. Fonts are installed separately.

## Use the skill

Copy the repository contents into a directory named `novelai-manga` under your agent’s skills directory. For a project using `.agents/skills/`, the entry point is `.agents/skills/novelai-manga/SKILL.md`. Keep the subdirectories together. Load the skill in the host and try either request.

> Use $novelai-manga to storyboard this scene in five panels. Show what changes in each shot and save the reveal for the next page. Stop after the storyboard.

> Use $novelai-manga to place these three images in reading order. Keep the lighthouse visible, use my captions verbatim and export both PNGs.

The instructions and detailed guides are in Chinese. The Python tools work independently of the agent. Image generation requires a separately configured tool and authorization. The local renderer makes no API calls and needs no account.

## Work with your own panels

Start with [the example plan](examples/page.json). Paths to source images are relative to the JSON file. Use `source` for an existing full page or `panels` for separate shots. Mark faces or important details with `protect_boxes` before adding text.

| Task | Where to start |
| --- | --- |
| Choose among 44 preset IDs, or design custom polygons | [Layout guide](references/layouts.md) · [Page format](references/renderer.md) |
| Plan action, page turns and spreads | [Shot direction](references/direction.md) · [Story layouts](references/color-story.md) · [Wrestling storyboards](references/wrestling.md) |
| Set speech bubbles, captions or a two-person message thread | [Lettering](references/lettering.md) · [Messages](references/two-person-chat.md) |
| Check missing pages, export pairs and cropping | [Review guide](references/review.md) |

```sh
python scripts/render_manga.py layouts
python scripts/render_manga.py layouts D2 --order rtl
python -m unittest discover -s tests -v
```

To revise selected pages, add `--pages 2,4-6` to the render command. To export a single version, use `--only clean` or `--only lettered`. The preview and demo text can vary with the installed font.

Keep source artwork and local plans in `artwork/`. Each batch’s `records/` includes source paths, original text and a replay plan. Review the rendered images separately before sharing them. The default output and artwork directories are ignored by Git.

## Keep panel sources separate

`python scripts/check_pages.py page1.json page2.json` reports an error if an output page shares a file with a panel, free layer or lettering source in any supplied record. It checks file identity in either order, including hard links on filesystems that expose file IDs. The audit only reads files.
