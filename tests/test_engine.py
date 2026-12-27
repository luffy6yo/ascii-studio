import pytest
from PIL import Image
from app.core import engine


def test_brightness_mapping():
    o = engine.Options(width=10)
    assert engine.convert(Image.new("RGB", (100, 100), "white"), o).lines == ["@" * 10] * 5
    assert engine.convert(Image.new("RGB", (100, 100), "black"), o).lines == [" " * 10] * 5


def test_short_charset_rejected():
    with pytest.raises(ValueError):
        engine.convert(Image.new("RGB", (4, 4)), engine.Options(chars="@"))


@pytest.mark.parametrize("ext", ["txt", "png", "html", "gif"])
def test_gif_and_export(tmp_path, ext):
    src = tmp_path / "a.gif"
    Image.new("RGB", (40, 40), "red").save(src, save_all=True, duration=[50, 200],
        append_images=[Image.new("RGB", (40, 40), "blue")])
    o = engine.Options(width=20, color=True)
    frames = [f for _, f in engine.load(str(src), o)]
    assert [f.duration for f in frames] == [50, 200]
    out = tmp_path / f"out.{ext}"
    engine.export(str(out), frames, o)
    assert out.stat().st_size > 0
    if ext == "gif":
        with Image.open(out) as im:
            assert im.n_frames == 2 and im.size == (160, 160)
