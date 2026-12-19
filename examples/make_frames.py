"""Build three synthetic test panels with Pillow. No source images required."""
from math import cos, pi, sin
from pathlib import Path
from random import Random

from PIL import Image, ImageColor, ImageDraw

INK = "#131d3d"
SEA = "#244162"
CREAM = "#ffefbe"


def sky(w, h, top, bottom, seed):
    image = Image.new("RGB", (w, h))
    draw = ImageDraw.Draw(image)
    a, b = map(ImageColor.getrgb, (top, bottom))
    for y in range(h):
        rgb = tuple(round(i + (j-i)*y/h) for i, j in zip(a, b))
        draw.line((0, y, w, y), fill=rgb)
    rng = Random(seed)
    for _ in range(w//8):
        x, y = rng.randrange(w), rng.randrange(h*2//3)
        r = rng.choice([1, 1, 1, 2, 4])
        draw.line((x-r, y, x+r, y), CREAM)
        draw.line((x, y-r, x, y+r), CREAM)
    return image, draw


def plane(d, x, y, scale):
    def fold(color, *points):
        d.polygon([(x+round(i*scale), y+round(j*scale)) for i, j in points], color)
    tip = (100, -44)
    fold("#fffbed", (-94,-9), tip, (-34,14))
    fold("#90b8cf", (-34,14), tip, (-30,58))
    fold("#356083", (-30,58), tip, (-9,24))
    fold("#ffe1a4", (-23,24), tip, (30,49))


def build(folder):
    folder.mkdir(parents=True, exist_ok=True)
    dusk, d = sky(590, 300, "#142042", "#cb7893", 20)
    d.ellipse((392, 32, 472, 112), CREAM)
    d.ellipse((376, 23, 454, 101), "#313059")
    d.polygon([(0,202),(140,155),(305,242),(428,169),(590,246),(590,300),(0,300)], SEA)
    d.polygon([(0,163),(178,236),(251,210),(412,273),(590,221),(590,300),(0,300)], INK)
    for x in range(9, 200, 21):
        y = 175 + x*2//5
        d.polygon([(x-16,y),(x,y-58+x//6),(x+15,y)], INK)
    plane(d, 267, 148, .85)
    dusk.save(folder / "dusk.png")

    wind, d = sky(720, 300, "#273668", "#fe9871", 30)
    for i in range(38):
        y = (i*89) % 318
        x = (i*71) % 830
        w = 46 + i*137 % 149
        d.polygon([(x, y),(x+w, y-w//4),(x+w//4, y-w//16+2)], "#ffc695")
    plane(d, 429, 142, 1.90)
    wind.save(folder / "wind.png")

    coast, d = sky(1200, 366, "#10224b", "#ff926f", 40)
    d.ellipse((263, 119, 427, 283), "#ffc587")
    d.polygon([(0,210),(178,187),(251,209),(386,231),(567,187),(734,224),
               (998,193),(1200,210),(1200,266),(0,266)], "#58466e")
    d.rectangle((0, 232, 1200, 366), SEA)
    rng = Random(22)
    for _ in range(300):
        x, y = rng.randrange(1200), rng.randrange(232, 367)
        color = "#ffc587" if abs(x-345) < (y-130)*rng.random()*.62 else "#6380a0"
        d.line((x, y, x+rng.randrange(5, 52), y), color, rng.randrange(1, 4))
    d.polygon([(650,366),(750,310),(786,310),(850,258),(1111,232),(1200,185),(1200,366)], INK)
    d.polygon([(927,125),(988,125),(1008,274),(907,274)], "#fbe6c4", INK, 4)
    d.polygon([(925,164),(990,164),(995,201),(920,201)], "#e45c4b")
    d.polygon([(968,125),(988,125),(1008,274),(973,274)], "#ad6167")
    d.rectangle((910,132,1004,141), INK)
    d.rectangle((930,100,985,132), "#ffcb60", INK, 4)
    d.polygon([(917,101),(958,82),(998,101)], INK)
    d.rectangle((944,225,963,272), INK)
    d.polygon([(930,109),(482,54),(413,113),(928,124)], "#ffd882")
    for r in (22, 14):
        pts = [(958+cos(i*pi/4)*(r if i%2==0 else r/4),
                115+sin(i*pi/4)*(r if i%2==0 else r/4)) for i in range(8)]
        d.polygon(pts, "#fffadc")
    plane(d, 612, 110, 1.3)
    coast.save(folder / "coast.png")


if __name__ == "__main__":
    build(Path(__file__).resolve().parent / "frames")
