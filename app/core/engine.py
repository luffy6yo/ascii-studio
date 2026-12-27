from __future__ import annotations
from dataclasses import dataclass
from html import escape
from typing import Callable
import json
import numpy as np
from PIL import Image, ImageDraw, ImageEnhance, ImageFont, ImageSequence

CHARSETS = {"Standard": "@%#*+=-:. ", "Dense": "$@B%8&WM#*oahkbdpqwmZO0QLCJUYXzcvunxrjft/\\|()1{}[]?-_+~<>i!lI;:,\"^`'. ",
            "Minimal": "#+. ", "Blocks": "█▓▒░ ", "Binary": "10 "}
MAX_PIXELS, MAX_FRAMES, CW, CH = 40_000_000, 300, 8, 16
Image.MAX_IMAGE_PIXELS = MAX_PIXELS


@dataclass
class Options:
    width: int = 120
    height: int = 0  # 0 = keep aspect ratio
    brightness: float = 1.0
    contrast: float = 1.0
    chars: str = CHARSETS["Standard"]
    invert: bool = False
    color: bool = False
    fg: str = "#e6e6ea"


@dataclass
class Frame:
    lines: list[str]
    colors: np.ndarray
    duration: int = 100


def convert(img: Image.Image, o: Options, duration: int = 100) -> Frame:
    if len(o.chars) < 2:
        raise ValueError("Набор должен содержать минимум 2 символа")
    w = max(1, min(o.width, 300))
    h = o.height or round(w * img.height / img.width * CW / CH)
    h = max(1, min(h, 300))
    rgba = img.convert("RGBA")
    flat = Image.alpha_composite(Image.new("RGBA", rgba.size, "black"), rgba).convert("RGB")
    small = flat.resize((w, h), Image.Resampling.LANCZOS)
    small = ImageEnhance.Brightness(small).enhance(o.brightness)
    small = ImageEnhance.Contrast(small).enhance(o.contrast)
    lum = np.asarray(small.convert("L"), dtype=np.float32) / 255
    if not o.invert:
        lum = 1 - lum  # dark background: bright pixel -> dense character
    idx = np.rint(lum * (len(o.chars) - 1)).astype(int)
    lines = ["".join(o.chars[i] for i in row) for row in idx]
    return Frame(lines, np.asarray(small).copy(), duration)


def load(path: str, o: Options, progress: Callable[[int], None] = lambda p: None,
         cancelled: Callable[[], bool] = lambda: False) -> list[tuple[Image.Image, Frame]]:
    out = []
    with Image.open(path) as im:
        if im.width * im.height > MAX_PIXELS:
            raise ValueError("Изображение слишком большое")
        total = getattr(im, "n_frames", 1)
        if total > MAX_FRAMES:
            raise ValueError(f"Слишком много кадров (максимум {MAX_FRAMES})")
        for i, raw in enumerate(ImageSequence.Iterator(im)):
            if cancelled():
                return []
            rgba = raw.convert("RGBA")
            frame = convert(rgba, o, raw.info.get("duration") or 100)
            rgba.thumbnail((900, 900))
            out.append((rgba, frame))
            progress((i + 1) * 100 // total)
    return out


def _font() -> ImageFont.ImageFont:
    for name in ("consola.ttf", "DejaVuSansMono.ttf", "Menlo.ttc"):
        try:
            return ImageFont.truetype(name, 13)
        except OSError:
            pass
    return ImageFont.load_default()


def render(f: Frame, o: Options) -> Image.Image:
    img = Image.new("RGB", (len(f.lines[0]) * CW, len(f.lines) * CH), "#101114")
    draw, font = ImageDraw.Draw(img), _font()
    for y, line in enumerate(f.lines):
        for x, ch in enumerate(line):
            if ch != " ":
                fill = tuple(int(v) for v in f.colors[y, x]) if o.color else o.fg
                draw.text((x * CW, y * CH), ch, font=font, fill=fill)
    return img


def _html_frame(f: Frame, o: Options) -> str:
    if not o.color:
        return escape("\n".join(f.lines))
    return "\n".join("".join('<span style="color:#%02x%02x%02x">%s</span>' % (*f.colors[y, x], escape(c))
                             for x, c in enumerate(line)) for y, line in enumerate(f.lines))


def export(path: str, frames: list[Frame], o: Options) -> None:
    ext = path.rsplit(".", 1)[-1].lower()
    if ext == "txt":
        open(path, "w", encoding="utf-8").write("\n".join(frames[0].lines))
    elif ext == "png":
        render(frames[0], o).save(path)
    elif ext == "gif":
        imgs = [render(f, o) for f in frames]
        imgs[0].save(path, save_all=True, append_images=imgs[1:], loop=0,
                     duration=[f.duration for f in frames])
    elif ext == "html":
        data = json.dumps([[_html_frame(f, o), f.duration] for f in frames]).replace("</", "<\\/")
        page = ('<!doctype html><meta charset="utf-8"><title>ASCII Studio</title>'
                f'<body style="background:#101114;color:{o.fg}"><pre id="a" style="font:13px/1.2 Consolas,monospace"></pre>'
                f'<script>const F={data};let i=0;(function t(){{a.innerHTML=F[i][0];'
                'if(F.length>1)setTimeout(t,F[i][1]);i=(i+1)%F.length})()</script>')
        open(path, "w", encoding="utf-8").write(page)
    else:
        raise ValueError(f"Неизвестный формат: {ext}")
