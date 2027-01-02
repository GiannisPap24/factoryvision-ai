"""One generated plate and a categorical test mask. No files or calibration."""

from PIL import Image, ImageDraw

from factoryvision.domain import resolution as geo

BROAD, FINE = 1, 2
DETAIL = (1648, 1372, 2032, 1468)
DETAIL_SIZE = (384, 96)
FINE_ROW = 1420
FINE_START, FINE_STOP = 1672, 2008
PREVIEW_SIZE = (DETAIL_SIZE[0], 2 * DETAIL_SIZE[1] + 4)
RESTRICTED_SIZES = frozenset((geo.REDUCED.size, geo.TILE_VIEWS[0].size, PREVIEW_SIZE))


def plate():
    """Known controls, including a one-pixel row between nearest-neighbour samples."""
    image = Image.new("RGB", geo.SOURCE_SIZE, "#243546")
    draw = ImageDraw.Draw(image)
    for y in range(60, geo.HEIGHT - 60):
        tone = 138 + y // 64 + (y * 17 % 11)
        if DETAIL[1] <= y < DETAIL[3]:
            tone = 164
        draw.line((60, y, geo.WIDTH - 61, y), fill=(tone, tone + 8, tone + 14))
    for x in (174, geo.WIDTH - 174):
        for y in (174, geo.HEIGHT - 174):
            draw.ellipse(
                (x - 46, y - 46, x + 46, y + 46), fill="#263544", outline="#e1e9ee", width=6
            )
    mask = Image.new("L", geo.SOURCE_SIZE)
    marks = ImageDraw.Draw(mask)
    marks.line((360, 1550, 2088, 500), fill=BROAD, width=7)
    marks.line((FINE_START, FINE_ROW, FINE_STOP - 1, FINE_ROW), fill=FINE)
    image.paste("#25394d", mask=mask.point(lambda value: 255 if value else 0))
    return image, mask


def derive(image, mask, view, *, offset=False):
    """Use one transform for both rasters. Never average categorical labels."""
    if view == geo.REDUCED:
        rgb = image.resize(view.size, Image.Resampling.BOX)
        labels = mask.resize(view.size, Image.Resampling.NEAREST)
    else:
        rgb = image.crop(view.bounds)
        labels = mask.crop(view.bounds)
    if offset:
        shifted = Image.new("L", view.size)
        shifted.paste(labels, (1, 0))
        labels = shifted
    return rgb, labels


def detail(image, labels, view):
    """An enlarged 1:1 source footprint above its binary annotation for display only."""
    left, top, right, bottom = view.bounds
    x0, y0, x1, y1 = DETAIL
    if not (left <= x0 < x1 <= right and top <= y0 < y1 <= bottom):
        return None
    box = (
        (x0 - left) // view.step,
        (y0 - top) // view.step,
        (x1 - left) // view.step,
        (y1 - top) // view.step,
    )
    assert view.source_box(box) == DETAIL
    rgb = image.crop(box)
    mask = labels.crop(box)
    preview = Image.new("RGB", PREVIEW_SIZE, "#486173")
    preview.paste(rgb.resize(DETAIL_SIZE, Image.Resampling.NEAREST))
    binary = mask.point(lambda v: 255 if v else 0)
    preview.paste(binary.resize(DETAIL_SIZE, Image.Resampling.NEAREST), (0, DETAIL_SIZE[1] + 4))
    return preview


def protected_views():
    """Every generated RGB derivative and inset that fits the size limit."""
    source, mask = plate()
    for view in (geo.REDUCED, *geo.TILE_VIEWS):
        rgb, labels = derive(source, mask, view)
        yield rgb
        inset = detail(rgb, labels, view)
        if inset:
            yield inset
            _, shifted = derive(source, mask, view, offset=True)
            yield detail(rgb, shifted, view)
