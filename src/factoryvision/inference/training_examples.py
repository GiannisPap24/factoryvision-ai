"""Small original fixture cards for the two development formats. No dataset images."""

from PIL import Image, ImageDraw

from factoryvision.domain import training_sources as sources

VERSION = "1.0.0"
IDS = tuple(range(1, 11))
# Ordered for two separate contracts. Numeric classes never become image labels.
_CODES = {
    sources.CR7: ("5", "1", "2", "3", "4", "0", "6", "5", "5", "0"),
    sources.SYNTH: (
        "Scratch",
        "Crack",
        "Rust",
        "Hole",
        "Normal",
        "Scratch",
        "Normal",
        "Rust",
        "Scratch",
        "Normal",
    ),
}


def label(source, number):
    if source not in _CODES or type(number) is not int or number not in IDS:
        raise ValueError("Invalid generated view.")
    code = _CODES[source][number - 1]
    if source == sources.CR7:
        return f"{code} 0.5 0.5 0.5 0.25"
    return code


def render(source, number):
    code = label(source, number).split()[0]
    image = Image.new("RGB", (256, 256))
    draw = ImageDraw.Draw(image)
    for y in range(256):
        tone = 95 + (y * 17 + number * 13) % 23 + y // 6 + number * 3
        color = (tone, tone, tone) if source == sources.SYNTH else (tone - 7, tone, tone + 9)
        draw.line((0, y, 255, y), fill=color)
    dark, light = "#343434", "#eeeeee"
    if code in ("5", "Scratch"):
        draw.line((65, 157, 189, 97), dark, width=3)
        draw.line((66, 159, 190, 99), light, width=1)
    elif code == "Crack":
        draw.line([(64, 97), (105, 117), (94, 127), (160, 134), (190, 159)], dark, width=3)
        draw.line((105, 117, 131, 101), dark, width=2)
    elif code in ("Rust", "2", "6"):
        for i in range(24):
            x, y = 64 + (i * 29) % 117, 96 + (i * 17) % 53
            draw.ellipse((x, y, x + 10, y + 10), fill=dark if i % 2 else "#757575")
    elif code != "Normal":
        draw.ellipse((64, 96, 191, 159), fill=dark, outline=light, width=2)
        if code in ("1", "3"):
            draw.ellipse((67, 99, 188, 156), fill="#777777")
    return image


def protected_views():
    for source in sources.RECEIVABLE:
        for number in IDS:
            yield render(source, number)
