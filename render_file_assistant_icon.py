from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter


ROOT = Path(__file__).resolve().parent
OUTPUT = ROOT / "assets" / "file_assistant_3d.png"
SCALE = 4
SIZE = 256 * SCALE


def rgba(hex_color, alpha=255):
    value = hex_color.lstrip("#")
    return tuple(int(value[index:index + 2], 16) for index in (0, 2, 4)) + (alpha,)


def vertical_gradient(size, top, bottom):
    image = Image.new("RGBA", size)
    pixels = image.load()
    for y in range(size[1]):
        ratio = y / max(1, size[1] - 1)
        color = tuple(int(top[i] * (1 - ratio) + bottom[i] * ratio) for i in range(4))
        for x in range(size[0]):
            pixels[x, y] = color
    return image


def mask_polygon(points, blur=0):
    mask = Image.new("L", (SIZE, SIZE), 0)
    draw = ImageDraw.Draw(mask)
    draw.polygon(points, fill=255)
    return mask.filter(ImageFilter.GaussianBlur(blur)) if blur else mask


def composite_shape(canvas, points, top, bottom):
    gradient = vertical_gradient((SIZE, SIZE), rgba(top), rgba(bottom))
    canvas.alpha_composite(Image.composite(gradient, Image.new("RGBA", (SIZE, SIZE)), mask_polygon(points)))


def main():
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    canvas = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))

    shadow = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
    shadow_draw = ImageDraw.Draw(shadow)
    shadow_draw.ellipse((170, 715, 865, 930), fill=(12, 46, 36, 115))
    shadow = shadow.filter(ImageFilter.GaussianBlur(55))
    canvas.alpha_composite(shadow)

    # Back panel and tab.
    back = [(180, 360), (180, 285), (390, 285), (455, 350), (845, 350), (845, 710), (180, 710)]
    composite_shape(canvas, back, "#2bb181", "#0d6a4b")
    draw = ImageDraw.Draw(canvas)
    draw.line(back + [back[0]], fill=rgba("#0a5b41"), width=8, joint="curve")

    # Paper sheet with folded corner.
    paper = [(330, 270), (735, 270), (820, 355), (820, 650), (330, 650)]
    composite_shape(canvas, paper, "#ffffff", "#eaf0ee")
    draw = ImageDraw.Draw(canvas)
    draw.line(paper + [paper[0]], fill=rgba("#c8d6d1"), width=6, joint="curve")
    draw.polygon([(735, 270), (735, 355), (820, 355)], fill=rgba("#d9e5e1"))
    draw.line([(735, 270), (735, 355), (820, 355)], fill=rgba("#bdcec8"), width=5)
    draw.rounded_rectangle((405, 410, 735, 432), radius=10, fill=rgba("#9cc9b8"))
    draw.rounded_rectangle((405, 470, 690, 492), radius=10, fill=rgba("#b7d8cc"))

    # Extruded bottom depth.
    depth = [(150, 520), (855, 520), (810, 800), (195, 800)]
    composite_shape(canvas, depth, "#087353", "#064a38")
    draw = ImageDraw.Draw(canvas)
    draw.line(depth + [depth[0]], fill=rgba("#043d2e"), width=8, joint="curve")

    # Front folder face with bevel.
    front = [(150, 475), (855, 475), (812, 748), (194, 748)]
    composite_shape(canvas, front, "#37c28e", "#0b805b")
    draw = ImageDraw.Draw(canvas)
    draw.line(front + [front[0]], fill=rgba("#086a4c"), width=8, joint="curve")
    draw.line([(178, 505), (825, 505)], fill=(255, 255, 255, 90), width=8)
    draw.line([(205, 720), (790, 720)], fill=(2, 64, 45, 85), width=7)

    # Soft specular highlight on the left face.
    highlight = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
    highlight_draw = ImageDraw.Draw(highlight)
    highlight_draw.polygon([(205, 505), (390, 505), (320, 720), (220, 720)], fill=(255, 255, 255, 36))
    highlight = highlight.filter(ImageFilter.GaussianBlur(18))
    canvas.alpha_composite(highlight)

    # Gold sparkle, deliberately separated from the folder silhouette.
    draw = ImageDraw.Draw(canvas)
    cx, cy = 825, 250
    outer = [(cx, cy - 70), (cx + 16, cy - 18), (cx + 70, cy), (cx + 16, cy + 18),
             (cx, cy + 70), (cx - 16, cy + 18), (cx - 70, cy), (cx - 16, cy - 18)]
    draw.polygon(outer, fill=rgba("#f7bd32"), outline=rgba("#d98908"))
    draw.ellipse((cx - 16, cy - 16, cx + 16, cy + 16), fill=rgba("#fff2a8"))

    # Final downsample preserves bevels and transparent antialiasing.
    canvas = canvas.resize((256, 256), Image.Resampling.LANCZOS)
    canvas.save(OUTPUT)
    print(OUTPUT)


if __name__ == "__main__":
    main()
