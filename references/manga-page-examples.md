# 六种多格提示结构

这些编号用来描述整页或分块的空间关系。调用本地排版时用右栏的模板或 `custom`，不要把 M 编号填入 `layout`。

| 编号 | 空间关系与节奏 | 本地排版 |
| --- | --- | --- |
| M01 | 从上到下三条横格，同一视点分三个时刻。每格只改变一个明显状态。 | `three-rows` 或 `P4` |
| M02 | 三至六格。开场大格建立地点，后面的窄格交代单个变化。 | `three-lead`、`five-lead` 或 `custom` |
| M03 | 左边一张竖向大景，右边从上到下两个细节。只用一个细节回答一个问题。 | `custom` |
| M04 | 左侧连续三个短动作，右侧长格呈现结果，底部通栏交代空间。 | `custom` |
| M05 | 上方并列两张特写，下面一张通栏容纳双方或揭示全景。 | `custom` |
| M06 | 左右独立双竖格。相同时间下的两个地点，各自保留完整背景。 | `two-columns` |

## 写一条能检查的请求

先写格数和读序，再写共同条件，然后逐格指定物理位置、景别和可见变化。一张图中不同时间才会出现的状态不要写进全局条件。以下示意对应 M05，使用者可替换道具和场景。

```text
Three panels. Read left to right across the top, then the wide bottom panel.
A white paper plane at dusk. Keep the nose pointing to the right.
Top left: wide shot of the plane above the dark ridge, moon in the distance.
Top right: close-up of the folded wing against streaks of light.
Bottom: panoramic coast, the plane crossing a lighthouse beam.
Clear gutters. Leave the lower left of the last panel open for a caption.
No lettering.
```

只要一张模型直出图时，检查是否正好三格、上方两格是否串景、下方主格是否重复了特写。要在本地独立裁切每格时，按三个请求分别出图，再使用[示例方案](../examples/page.json)中的坐标。整页直出后再加字时，使用 `source` 和整页坐标。
