"""Photos of a made-up bottle turning on a table, drawn with a real camera's perspective."""

import io
import math
from dataclasses import dataclass

import numpy as np
from numpy.typing import NDArray
from PIL import Image, ImageDraw, ImageFilter

Array = NDArray[np.float64]

OUTLINE = [(0.0, 0.13), (0.02, 0.14), (0.6, 0.14), (0.66, 0.125), (0.72, 0.075), (0.76, 0.05), (0.86, 0.047), (0.861, 0.055), (1.0, 0.055)]
FRONT = (-65.0, 0.15, 65.0, 0.5)  # degrees from the front and heights: left, bottom, right, top
BACK = (140.0, 0.2, 220.0, 0.42)
CAP = 0.861


def radius(height: Array | float) -> Array:
    heights, radii = zip(*OUTLINE, strict=True)
    return np.asarray(np.interp(height, heights, radii), dtype=float)


def wrapping(width: int = 1800, height: int = 1000) -> Image.Image:
    """What is around the bottle, unrolled: angle -180 to 180 degrees, floor at the bottom. See-through where glass is."""
    image = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)

    def x(angle: float) -> float:
        return (angle + 180) / 360 * width

    draw.rectangle((0, 0, width, (1 - CAP) * height), fill="#23402f")
    for i in range(0, 360, 20):
        draw.line((x(i - 180), 0, x(i - 180), (1 - CAP) * height), fill="#3b5a48", width=3)
    left, bottom, right, top = FRONT
    draw.rectangle((x(left), (1 - top) * height, x(right), (1 - bottom) * height), fill="#efe4c8", outline="#7a5a2a", width=8)
    rng = np.random.default_rng(3)
    # A small line, a big name, a number, and small print, as on real labels.
    y = (1 - top) * height + 26
    for tall, gap, widest in ((12, 18, 30), (62, 20, 70), (30, 16, 40), (76, 18, 60), (8, 8, 24), (8, 8, 24), (8, 0, 24)):
        at = x(left) + 24 + float(rng.integers(0, 90))
        while at < x(right) - 24 - widest:
            wide = float(rng.integers(widest // 3, widest))
            draw.rectangle((at, y, at + wide, y + tall), fill=("#3a2514", "#8a2f22", "#20406a")[int(rng.integers(3))])
            if tall > 25:  # letters have holes
                draw.rectangle((at + wide * 0.3, y + tall * 0.2, at + wide * 0.65, y + tall * float(rng.uniform(0.4, 0.9))), fill="#efe4c8")
            at += wide + widest / 4
        y += tall + gap
    for angle in range(int(BACK[0]), int(BACK[2]), 1):
        at = angle - 360 if angle >= 180 else angle
        dark = rng.random() < 0.5
        draw.rectangle((x(at), (1 - BACK[3]) * height, x(at + 1), (1 - BACK[1]) * height), fill="#dfe6ea")
        if dark:
            y = (1 - BACK[3]) * height + float(rng.integers(20, 180))
            draw.rectangle((x(at), y, x(at + 1), y + 24), fill="#2b3340")
    return image


@dataclass
class Shot:
    turn: float  # degrees the bottle was turned
    distance: float = 1.1  # in bottle heights
    aim: float = 0.47  # height the camera looks from
    pitch: float = 0.0  # degrees downwards
    roll: float = 0.0
    aside: float = 0.0
    light: float = 1.0


def photo(shot: Shot, size: tuple[int, int] = (900, 1200), focal: float = 0.7514, cluttered: bool = True, wrap: Image.Image | None = None) -> bytes:
    """`focal` is in units of the photo's long side; 0.75 is a phone's main camera."""
    width, height = size
    sheet = np.asarray(wrap or wrapping(), dtype=float)
    f = focal * max(size)
    column, row = np.meshgrid(np.arange(width) - (width - 1) / 2, np.arange(height) - (height - 1) / 2)
    roll, pitch = math.radians(shot.roll), math.radians(shot.pitch)
    a, b = column * math.cos(roll) + row * math.sin(roll), -column * math.sin(roll) + row * math.cos(roll)
    forward = np.array([0, -math.sin(pitch), -math.cos(pitch)])
    down = np.array([0, -math.cos(pitch), math.sin(pitch)])
    ray = forward + (a / f)[..., None] * np.array([1.0, 0, 0]) + (b / f)[..., None] * down
    eye = np.array([shot.aside, shot.aim, shot.distance])

    # March along the rays that pass near the bottle until each is inside, then halve the step.
    hit = np.full((height, width), np.nan)
    at_axis = eye + ray * (shot.distance / math.cos(pitch))
    rows, columns = np.nonzero((np.abs(at_axis[..., 0]) < 0.18) & (at_axis[..., 1] > -0.05) & (at_axis[..., 1] < 1.05))

    def inside(rays: Array, t: Array) -> NDArray[np.bool_]:
        p = eye + rays * t[:, None]
        found: NDArray[np.bool_] = (np.hypot(p[:, 0], p[:, 2]) < radius(p[:, 1])) & (p[:, 1] >= 0) & (p[:, 1] <= 1)
        return found

    step = 0.006
    for t in np.arange(shot.distance - 0.18, shot.distance + 0.1, step):
        rays = ray[rows, columns]
        new = inside(rays, np.full(len(rows), t))
        low, high = np.full(new.sum(), t - step), np.full(new.sum(), t)
        for _ in range(6):
            middle = (low + high) / 2
            within = inside(rays[new], middle)
            high, low = np.where(within, middle, high), np.where(within, low, middle)
        hit[rows[new], columns[new]] = high
        rows, columns = rows[~new], columns[~new]

    rng = np.random.default_rng(abs(int(shot.turn)) + 7)
    if cluttered:  # shelves, tiles and a table
        room = Image.new("RGB", size, "#b9b2a6")
        draw = ImageDraw.Draw(room)
        shift = int(rng.integers(-15, 15))
        for i in range(9):
            draw.rectangle((i * 130 + shift, 60, i * 130 + 70 + shift, 420), fill=("#6e7f8c", "#c9b27a", "#84543c")[i % 3])
        draw.rectangle((0, 430 + shift, width, 460 + shift), fill="#5c4630")
        draw.rectangle((0, height * 0.8, width, height), fill="#8a6a48")
        out = np.asarray(room.filter(ImageFilter.GaussianBlur(3)), dtype=float).copy()
    else:
        out = np.full((height, width, 3), 235.0)
    seen = ~np.isnan(hit)
    p = eye + ray[seen] * hit[seen][:, None]
    around = (np.degrees(np.arctan2(p[:, 0], p[:, 2])) + shot.turn + 180) % 360
    sx = np.clip((around / 360 * sheet.shape[1]).astype(int), 0, sheet.shape[1] - 1)
    sy = np.clip(((1 - p[:, 1]) * sheet.shape[0]).astype(int), 0, sheet.shape[0] - 1)
    paint = sheet[sy, sx]
    facing = np.abs(p[:, 2]) / np.maximum(1e-6, np.hypot(p[:, 0], p[:, 2]))
    whisky = np.where((p[:, 1] < 0.78)[:, None], np.array([190.0, 105, 30]), np.array([200.0, 205, 200]))
    glass = whisky * (0.35 + 0.65 * facing[:, None]) + 0.12 * out[seen]
    cover = paint[:, 3:] / 255
    colour = paint[:, :3] * cover + glass * (1 - cover)
    # The lamp stands on the left and does not turn with the bottle.
    slope = p[:, 0] / np.maximum(1e-6, np.hypot(p[:, 0], p[:, 2]))
    colour *= (0.92 - 0.28 * slope)[:, None] * shot.light
    colour += 70 * np.exp(-(((slope + 0.45) / 0.05) ** 2))[:, None] * (1 - 0.7 * cover)
    out[seen] = colour
    out += rng.normal(0, 3, out.shape)
    image = Image.fromarray(np.clip(out, 0, 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(0.6))
    data = io.BytesIO()
    image.save(data, "JPEG", quality=88)
    return data.getvalue()


def shots(count: int = 8, seed: int = 1, clockwise: bool = True, sway: float = 1.0) -> list[Shot]:
    """Held by hand: every photo a little different, and the turns are not exact."""
    rng = np.random.default_rng(seed)
    step = 360 / count * (1 if clockwise else -1)

    def off(by: float) -> float:
        return float(rng.uniform(-by, by)) * sway

    return [
        Shot(i * step + (off(7) if i else 0), 1.1 + off(0.07), 0.47 + off(0.04), 2 + off(2), off(1.5), off(0.03), 1 + off(0.12))
        for i in range(count)
    ]


def boxes(taken: list[Shot], size: tuple[int, int] = (900, 1200), focal: float = 0.7514) -> list[tuple[float, float, float, float]]:
    """Roughly where the bottle is in every photo, as the AI says it."""
    rng = np.random.default_rng(5)
    found = []
    for shot in taken:
        f = focal * max(size)
        roll, pitch = math.radians(shot.roll), math.radians(shot.pitch)
        heights = np.linspace(0, 1, 60)
        points = [np.stack([side * radius(heights) - shot.aside, heights - shot.aim, np.full(60, -shot.distance)]) for side in (-1, 1)]
        x, y, z = np.concatenate(points, axis=1)
        depth = -math.sin(pitch) * y - math.cos(pitch) * z
        a, b = f * x / depth, f * (-math.cos(pitch) * y + math.sin(pitch) * z) / depth
        column = a * math.cos(roll) - b * math.sin(roll) + size[0] / 2
        row = a * math.sin(roll) + b * math.cos(roll) + size[1] / 2
        off = rng.uniform(-0.015, 0.015, 4)
        found.append(
            (column.min() / size[0] + off[0], row.min() / size[1] + off[1], column.max() / size[0] + off[2], row.max() / size[1] + off[3])
        )
    return found
