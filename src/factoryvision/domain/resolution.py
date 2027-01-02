"""Source pixel geometry for the fixed 5K.1.5 exercise. Bounds are half-open."""

from dataclasses import dataclass

MAX_PIXELS = 2_500_000
SOURCE_SIZE = (2448, 2050)
WIDTH, HEIGHT = SOURCE_SIZE
ORIGINAL, HALF, TILES = MODES = ("original", "half", "tiles")
OVERLAP = 64


def fits(width, height, max_side):
    """The same dimensional limits apply before and after a transformation."""
    return (
        type(width) is int
        and type(height) is int
        and min(width, height) >= 64
        and max(width, height) <= max_side
        and width * height <= MAX_PIXELS
    )


@dataclass(frozen=True)
class View:
    code: str
    bounds: tuple[int, int, int, int]
    step: int = 1

    @property
    def size(self):
        left, top, right, bottom = self.bounds
        return (right - left) // self.step, (bottom - top) // self.step

    def source_box(self, box):
        """Map output pixel edges back to the original, including tile origins."""
        if type(box) is not tuple or len(box) != 4 or any(type(v) is not int for v in box):
            raise ValueError("Invalid view bounds.")
        x, y, end_x, end_y = box
        if not (0 <= x < end_x <= self.size[0] and 0 <= y < end_y <= self.size[1]):
            raise ValueError("Invalid view bounds.")
        left, top, _, _ = self.bounds
        return (
            left + x * self.step,
            top + y * self.step,
            left + end_x * self.step,
            top + end_y * self.step,
        )


FRAME = View("R1", (0, 0, WIDTH, HEIGHT))
REDUCED = View("R1-H", FRAME.bounds, 2)
TILE_WIDTH, TILE_HEIGHT = (WIDTH + OVERLAP) // 2, (HEIGHT + OVERLAP) // 2
TILE_VIEWS = tuple(
    View(f"R1-{row * 2 + col + 1}", (x, y, x + TILE_WIDTH, y + TILE_HEIGHT))
    for row, y in enumerate((0, HEIGHT - TILE_HEIGHT))
    for col, x in enumerate((0, WIDTH - TILE_WIDTH))
)
TILE_CODES = tuple(view.code for view in TILE_VIEWS)


def plan(mode, selected=None):
    if type(mode) is not str or mode not in MODES:
        raise ValueError("Unknown resolution mode.")
    if mode != TILES:
        if selected is not None:
            raise ValueError("Unexpected tile selection.")
        return (FRAME if mode == ORIGINAL else REDUCED,)
    if selected is None:
        return TILE_VIEWS
    if (
        type(selected) is not tuple
        or not 1 <= len(selected) <= len(TILE_CODES)
        or any(type(key) is not str or key not in TILE_CODES for key in selected)
        or len(set(selected)) != len(selected)
    ):
        raise ValueError("Select distinct practice tiles.")
    return tuple(view for view in TILE_VIEWS if view.code in selected)
