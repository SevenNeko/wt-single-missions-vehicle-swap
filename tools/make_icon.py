"""生成项目图标与横幅（原创图形，不使用任何游戏官方素材）。

    python tools/make_icon.py

产出：
    assets/icon-original.ico       原创图标（回退用，16~256 多尺寸）
    assets/icon-original-256.png   原创图标预览
    assets/banner.png      README 横幅
"""

from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
ASSETS = ROOT / "assets"

OLIVE_TOP = (38, 51, 42)
OLIVE_BOTTOM = (18, 25, 20)
BRASS = (200, 164, 92)
CREAM = (237, 230, 214)
INK = (22, 31, 25)
FONT_BOLD = r"C:\Windows\Fonts\msyhbd.ttc"
FONT_REG = r"C:\Windows\Fonts\msyh.ttc"


def _gradient(size: int) -> Image.Image:
    image = Image.new("RGB", (size, size), OLIVE_TOP)
    draw = ImageDraw.Draw(image)
    for y in range(size):
        t = y / max(1, size - 1)
        color = tuple(int(a + (b - a) * t) for a, b in zip(OLIVE_TOP, OLIVE_BOTTOM))
        draw.line([(0, y), (size, y)], fill=color)
    return image


def _scale(points: list[tuple[int, int]], factor: float) -> list[tuple[int, int]]:
    cx = cy = 512
    return [(int(cx + (x - cx) * factor), int(cy + (y - cy) * factor)) for x, y in points]


FUSELAGE = _scale([
    (512, 198), (540, 300), (550, 470), (542, 650), (572, 724),
    (512, 762), (452, 724), (482, 650), (474, 470), (484, 300),
], 1.14)

WING_R = _scale([(538, 430), (776, 596), (760, 640), (566, 604), (540, 556)], 1.14)
WING_L = _scale([(486, 430), (248, 596), (264, 640), (458, 604), (484, 556)], 1.14)
STAB_R = _scale([(556, 690), (700, 744), (688, 776), (562, 748)], 1.14)
STAB_L = _scale([(468, 690), (324, 744), (336, 776), (462, 748)], 1.14)


def draw_mark(size: int = 1024) -> Image.Image:
    base = _gradient(size).convert("RGBA")
    mask = Image.new("L", (size, size), 0)
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, size - 1, size - 1], radius=190, fill=255)
    image = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    image.paste(base, (0, 0), mask)

    draw = ImageDraw.Draw(image)
    draw.rounded_rectangle([10, 10, size - 11, size - 11], radius=184,
                           outline=(*BRASS, 210), width=6)
    # 瞄准环
    draw.ellipse([142, 142, size - 143, size - 143], outline=(*BRASS, 235), width=11)
    draw.ellipse([188, 188, size - 189, size - 189], outline=(*BRASS, 90), width=3)
    # 四向刻度
    for angle in range(0, 360, 90):
        import math

        rad = math.radians(angle)
        x1, y1 = 512 + 470 * math.sin(rad), 512 - 470 * math.cos(rad)
        x2, y2 = 512 + 428 * math.sin(rad), 512 - 428 * math.cos(rad)
        draw.line([(x1, y1), (x2, y2)], fill=(*BRASS, 255), width=12)
    # 战机剪影：机身 + 后掠翼 + 平尾
    for shape in (WING_L, WING_R, STAB_L, STAB_R, FUSELAGE):
        draw.polygon(shape, fill=(*CREAM, 255))
    draw.ellipse([494, 300, 530, 372], fill=(*INK, 255))
    return image


def make_icon() -> None:
    master = draw_mark(1024)
    ASSETS.mkdir(parents=True, exist_ok=True)
    master.resize((256, 256), Image.LANCZOS).save(ASSETS / "icon-original-256.png")
    sizes = [(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)]
    master.save(ASSETS / "icon-original.ico", format="ICO", sizes=sizes)


def make_banner() -> None:
    width, height = 1280, 360
    image = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    for y in range(height):
        t = y / (height - 1)
        color = tuple(int(a + (b - a) * t) for a, b in zip(OLIVE_TOP, OLIVE_BOTTOM))
        draw.line([(0, y), (width, y)], fill=color)
    # 右侧淡瞄准环
    draw.ellipse([980, 30, 1240, 290], outline=(*BRASS, 55), width=2)
    draw.ellipse([1050, 100, 1170, 220], outline=(*BRASS, 35), width=1)
    draw.line([(1110, 20), (1110, 80)], fill=(*BRASS, 45), width=2)
    draw.line([(1110, 240), (1110, 300)], fill=(*BRASS, 45), width=2)

    mark = draw_mark(1024).resize((210, 210), Image.LANCZOS)
    image.paste(mark, (58, 75), mark)

    bold = ImageFont.truetype(FONT_BOLD, 74)
    mid = ImageFont.truetype(FONT_REG, 30)
    small = ImageFont.truetype(FONT_REG, 21)
    draw.text((304, 92), "单机任务载具替换器", font=bold, fill=(*CREAM, 255), anchor="lt")
    draw.text((308, 188), "War Thunder · 换座机，换挂载", font=mid, fill=(*BRASS, 255), anchor="lt")
    draw.text((310, 236), "不改任务逻辑，只换玩家座机与挂载组合",
              font=small, fill=(*CREAM, 180), anchor="lt")
    draw.line([(310, 300), (700, 300)], fill=(*BRASS, 120), width=2)
    draw.text((310, 312), "v1.0.0  ·  独立运行  ·  开源",
              font=small, fill=(*CREAM, 130), anchor="lt")
    image.convert("RGB").save(ASSETS / "banner.png", optimize=True)


def make_social() -> None:
    """GitHub 社交预览图（1280×640）：横幅居中，补足上下留白。"""
    banner = Image.open(ASSETS / "banner.png").convert("RGB")
    canvas = Image.new("RGB", (1280, 640), OLIVE_BOTTOM)
    draw = ImageDraw.Draw(canvas)
    for y in range(640):
        t = y / 639
        color = tuple(int(a + (b - a) * t) for a, b in zip(OLIVE_TOP, OLIVE_BOTTOM))
        draw.line([(0, y), (1280, y)], fill=color)
    canvas.paste(banner, (0, 140))
    small = ImageFont.truetype(FONT_REG, 18)
    draw.text((640, 540), "github.com/…/singleplayer-mission-vehicle-swap",
              font=small, fill=(*CREAM, 110), anchor="mm")
    canvas.save(ASSETS / "social-preview.png", optimize=True)


if __name__ == "__main__":
    make_icon()
    make_banner()
    make_social()
    print("wrote", ASSETS / "icon-original.ico")
    print("wrote", ASSETS / "banner.png")
    print("wrote", ASSETS / "social-preview.png")
