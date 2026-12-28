"""Measures a round bottle from photos taken while it was turned on a table.

The bottle turns, its outline does not: an edge that appears on both sides of the axis in every photo
is the outline, whatever stands behind the bottle. With the outline and the camera's position known,
every photo is unrolled, and the unrolled strips are joined by what they have in common.

Heights and radii are fractions of the bottle's height; the bottle stands on y = 0 with its axis at x = z = 0.
Angles are degrees seen from the camera: 0 = towards it, positive = to the right.
"""

import io
import logging
import math
from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np
from numpy.typing import NDArray
from PIL import Image, ImageFilter, ImageOps, UnidentifiedImageError

logger = logging.getLogger(__name__)

Array = NDArray[np.float64]
Small = NDArray[np.float32]  # whole photos: eight of them must fit into a small computer
Box = tuple[float, float, float, float]  # left, top, right, bottom as fractions

LONG_SIDE = 1600  # of the photos while measuring
MAX_PIXELS = 60_000_000
OUTLINE_POINTS = 121
MIN_PHOTOS, MAX_PHOTOS = 8, 12
_FOCAL = 26 / 34.6  # of a phone's main camera, in units of the photo's long side
_ROWS = 241  # heights while measuring
_TILT = 0.004  # radians; bends the printed lines about as much as a move by a pixel
_VIEW = 56  # degrees to each side that a photo shows well enough
_FINE = 4  # columns per degree of the finished sheet
SHEET_HEIGHT = 1200


class NotRound(ValueError):
    """The photos do not fit together."""


@dataclass
class Photo:
    pixels: NDArray[np.uint8]  # height x width x 3, 0-255
    edges: Small  # height x width, how clearly something ends here from left to right
    level_edges: Small  # the same from top to bottom
    focal: float  # in pixels
    known: bool  # the focal length comes from the photo itself
    # Where the bottle's axis is in the photo: column at the top and the floor, row of the top and the
    # floor, and how far the camera looked down, in steps of _TILT.
    pose: Array


@dataclass(frozen=True)
class Camera:
    """Where a photo was taken from."""

    focal: float
    middle: tuple[float, float]  # column and row of the photo's centre
    roll: float
    pitch: float
    eye: tuple[float, float, float]

    def project(self, x: Array, y: Array, z: Array) -> tuple[Array, Array]:
        sin, cos = math.sin(self.pitch), math.cos(self.pitch)
        dx, dy, dz = x - self.eye[0], y - self.eye[1], z - self.eye[2]
        depth = -sin * dy - cos * dz
        across, down = self.focal * dx / depth, self.focal * (-cos * dy + sin * dz) / depth
        turn, side = math.cos(self.roll), math.sin(self.roll)
        return self.middle[0] + across * turn - down * side, self.middle[1] + across * side + down * turn


def camera_of(photo: Photo, pose: Array, zoom: float) -> Camera:
    """The camera that sees the bottle's axis where it is in the photo."""
    height, width = photo.edges.shape
    middle = ((width - 1) / 2, (height - 1) / 2)
    focal = photo.focal * zoom
    x1, x0, y1, y0, tilt = (float(v) for v in pose)
    pitch = tilt * _TILT
    roll = math.atan2(-(x0 - x1), y0 - y1)

    def straight(x: float, y: float) -> tuple[float, float]:
        dx, dy = x - middle[0], y - middle[1]
        return dx * math.cos(roll) + dy * math.sin(roll), -dx * math.sin(roll) + dy * math.cos(roll)

    (a1, b1), (a0, b0) = straight(x1, y1), straight(x0, y0)
    top, floor = (math.tan(math.atan(-b / focal) - pitch) for b in (b1, b0))
    away = 1 / max(1e-3, top - floor)
    eye_height = -floor * away
    depth = math.sin(pitch) * (eye_height - 0.5) + math.cos(pitch) * away
    return Camera(focal, middle, roll, pitch, (-(a1 + a0) / 2 / focal * depth, eye_height, away))


def _sample(image: Array | Small | NDArray[np.uint8], column: Array, row: Array) -> Array:
    """Values between the pixels; the border goes on outside."""
    height, width = image.shape[:2]
    column, row = np.clip(column, 0, width - 1.001), np.clip(row, 0, height - 1.001)
    c, r = column.astype(np.intp), row.astype(np.intp)
    right, low = column - c, row - r
    if image.ndim == 3:
        right, low = right[..., None], low[..., None]
    upper = image[r, c] * (1 - right) + image[r, c + 1] * right
    lower = image[r + 1, c] * (1 - right) + image[r + 1, c + 1] * right
    result: Array = upper * (1 - low) + lower * low
    return result


def open_photo(data: bytes) -> Image.Image:
    try:
        image = Image.open(io.BytesIO(data))
        if image.width * image.height > MAX_PIXELS:
            raise NotRound("photo too large")
        image.draft("RGB", (LONG_SIDE, LONG_SIDE))
        upright = ImageOps.exif_transpose(image).convert("RGB")
    except (UnidentifiedImageError, OSError, ValueError, Image.DecompressionBombError) as err:
        raise NotRound(f"not a readable photo: {err}") from err
    upright.thumbnail((LONG_SIDE, LONG_SIDE), Image.Resampling.LANCZOS)
    return upright


def _focal_of(data: bytes) -> float | None:
    """From the photo's own notes (35 mm equivalent), in units of its long side."""
    try:
        value = float(Image.open(io.BytesIO(data)).getexif().get_ifd(0x8769).get(0xA405, 0))
    except (TypeError, ValueError, OSError):
        value = 0
    return value / 34.6 if 12 <= value <= 200 else None


def load(data: bytes, box: Box) -> Photo:
    """`box` = roughly where the bottle is."""
    image = open_photo(data)
    soft = np.asarray(image.filter(ImageFilter.GaussianBlur(1.6)), dtype=np.float32)
    across = np.abs(np.gradient(soft, axis=1)).max(axis=2)
    down = np.abs(np.gradient(soft, axis=0)).max(axis=2)
    height, width = across.shape
    left, top, right, bottom = (min(1.0, max(0.0, side)) for side in box)
    inside = across[int(top * height) : int(bottom * height), int(left * width) : int(right * width) + 1]
    if inside.size < 100 or bottom - top < 0.2 or right <= left:
        raise NotRound("no bottle in the photo")
    usual = max(1.5, float(np.percentile(inside, 80)))  # a weak edge counts almost like a strong one
    x = (left + right) / 2 * width
    pose = np.array([x, x, top * height, bottom * height, 0.03 / _TILT])
    focal = _focal_of(data)
    return Photo(
        np.asarray(image), (across / (across + usual)).astype(np.float32), (down / (down + usual)).astype(np.float32), (focal or _FOCAL) * max(width, height), focal is not None, pose
    )


def _sides(camera: Camera, radius: Array, height: Array) -> tuple[tuple[Array, Array], tuple[Array, Array]]:
    """Where the left and right edge of a round thing appear."""
    away = math.hypot(camera.eye[0], camera.eye[2])
    aside = math.atan2(camera.eye[0], camera.eye[2])
    seen = np.arccos(np.clip(radius / away, 0, 0.99))
    left, right = aside - seen, aside + seen
    return (
        camera.project(radius * np.sin(left), height, radius * np.cos(left)),
        camera.project(radius * np.sin(right), height, radius * np.cos(right)),
    )


def _outline(photos: Sequence[Photo], cameras: Sequence[Camera], widest: float) -> Array:
    """The radius at every height that fits all photos best, found as the best path from the floor to the top."""
    heights = np.linspace(0, 1, _ROWS)
    radii = np.linspace(0.02, 1.2 * widest, 170)
    grid_r, grid_h = np.meshgrid(radii, heights)
    fit = np.zeros_like(grid_r)
    for photo, camera in zip(photos, cameras, strict=True):
        left, right = _sides(camera, grid_r, grid_h)
        fit += np.sqrt(_sample(photo.edges, *left) * _sample(photo.edges, *right))
    fit = fit / len(photos) + 0.12 * grid_r / radii[-1]  # reflections run beside the edge, inside of it
    reach = 12
    best = fit[0].copy()
    came = np.zeros(fit.shape, dtype=np.intp)
    index = np.arange(len(radii))
    for row in range(1, len(heights)):
        options = np.full((2 * reach + 1, len(radii)), -np.inf)
        for i, step in enumerate(range(-reach, reach + 1)):
            source = index - step
            valid = (source >= 0) & (source < len(radii))
            options[i, valid] = best[source[valid]] - min(0.05 * abs(step), 0.3)
        choice = options.argmax(axis=0)
        came[row] = index - (choice - reach)
        best = options.max(axis=0) + fit[row]
    path = [int(best.argmax())]
    for row in range(len(heights) - 1, 0, -1):
        path.append(int(came[row][path[-1]]))
    found = radii[np.array(path[::-1])]
    padded = np.pad(found, 2, mode="edge")
    smooth: Array = np.median(np.stack([padded[i : i + len(found)] for i in range(5)]), axis=0)
    return smooth


def _place(photo: Photo, outline: Array, zoom: float, first: float) -> float:
    """Move the axis until the outline lies on the edges of the photo; returns how well it does (0-1)."""
    heights = np.linspace(0, 1, _ROWS)[4:-4]
    radii = outline[4:-4]
    moves = np.stack(np.meshgrid(*[[-1.0, 0, 1]] * 4, indexing="ij"), -1).reshape(-1, 4)
    moves = np.pad(moves, ((0, 0), (0, 1)))  # the outline does not show the tilt

    def fit(pose: Array) -> float:
        camera = camera_of(photo, pose, zoom)
        left, right = _sides(camera, radii, heights)
        sides = (_sample(photo.edges, *left).mean() + _sample(photo.edges, *right).mean()) / 2
        ends = 0.0
        for end, radius in ((0.0, outline[2]), (1.0, outline[-3])):
            angle = np.linspace(-0.9, 0.9, 25)
            where = camera.project(radius * np.sin(angle), np.full(25, end), radius * np.cos(angle))
            ends += _sample(photo.level_edges, *where).mean()
        return float(sides + 0.12 * ends)

    step, now = first, fit(photo.pose)
    while step >= 0.4:
        tried = [fit(photo.pose + step * move) for move in moves]
        if max(tried) > now + 1e-5:
            now = max(tried)
            photo.pose = photo.pose + step * moves[int(np.argmax(tried))]
        else:
            step /= 2
    return now


def _unroll(photo: Photo, camera: Camera, outline: Array, angles: Array, heights: Array) -> Array:
    radius = np.interp(heights, np.linspace(0, 1, len(outline)), outline)
    aside = math.atan2(camera.eye[0], camera.eye[2])
    angle, height = np.meshgrid(np.radians(angles) + aside, heights)
    wide = radius[:, None]
    return _sample(photo.pixels, *camera.project(wide * np.sin(angle), height, wide * np.cos(angle)))


def _pattern(strip: Array) -> Array:
    """What is printed: brightness without slow changes of the light."""
    grey = strip.mean(axis=2)
    reach = 9
    smooth = grey
    for _ in range(2):  # a moving average along the rows, then along the columns
        run = np.cumsum(np.pad(smooth, ((0, 0), (reach + 1, reach)), mode="edge"), axis=1)
        smooth = ((run[:, 2 * reach + 1 :] - run[:, : -2 * reach - 1]) / (2 * reach + 1)).T
    result: Array = grey - smooth
    return result


@dataclass(frozen=True)
class Match:
    turn: float  # degrees from one photo to the next
    rise: float  # height difference left between them
    trust: float  # 0-1


def _match(a: Array, b: Array, angles: Array, usual: float, rows: int, reach: int) -> Match:
    """How far the bottle was turned between two unrolled photos."""
    pitch = angles[1] - angles[0]
    best = Match(usual, 0, 0)
    for shift in range(round(0.5 * usual / pitch), round(1.5 * usual / pitch) + (1 if usual > 0 else -1), 1 if usual > 0 else -1):
        # A point at angle x in the first photo is at x - turn in the second.
        first, second = (a[:, shift:], b[:, : a.shape[1] - shift]) if shift >= 0 else (a[:, :shift], b[:, -shift:])
        if first.shape[1] < 25:
            continue
        for rise in range(-reach, reach + 1, max(1, reach // 5)):
            p = first[max(0, rise) : rows + min(0, rise)]
            q = second[max(0, -rise) : rows - max(0, rise)]
            power = math.sqrt(float((p * p).sum() * (q * q).sum())) + 40.0 * p.size
            trust = float((p * q).sum()) / power
            if trust > best.trust:
                best = Match(shift * pitch, rise / rows, trust)
    return best


def _around(matches: Sequence[Match], usual: float) -> tuple[Array, Array]:
    """The angle and height correction of every photo so that the round trip closes."""
    count = len(matches)
    lines, turns, rises = [], [], []
    for i, match in enumerate(matches):
        line = np.zeros(count)
        line[(i + 1) % count] += 1
        line[i] -= 1
        weight = 30 * max(0.0, match.trust - 0.12)
        whole = 360.0 * (1 if usual > 0 else -1) if i == count - 1 else 0.0
        lines += [line * weight, line * 0.25]
        turns += [(match.turn - whole) * weight, (usual - whole) * 0.25]
        rises += [match.rise * weight, 0.0]
    first = np.zeros(count)
    first[0] = 100
    system = np.stack([*lines, first])
    turn = np.linalg.lstsq(system, np.array([*turns, 0.0]), rcond=None)[0]
    rise = np.linalg.lstsq(system, np.array([*rises, 0.0]), rcond=None)[0]
    return turn, rise - np.median(rise)


@dataclass
class Bottle:
    outline: Array  # radii from the floor to the top
    photos: list[Photo]
    cameras: list[Camera]
    turns: Array  # bottle angle in the middle of each photo
    rises: Array
    trust: float  # how well the photos fit together, 0-1


def _join(photos: Sequence[Photo], cameras: Sequence[Camera], outline: Array, reach: int = 4, way: int = 0) -> tuple[Array, Array, float]:
    """The turn and height correction of every photo; `way` = 1 or -1 when it is known which way the bottle was turned."""
    angles = np.arange(-_VIEW, _VIEW + 0.1, 1.0)
    heights = np.linspace(0.04, 0.9, 300)
    patterns = [_pattern(_unroll(p, c, outline, angles, heights)) for p, c in zip(photos, cameras, strict=True)]
    count = len(photos)
    ways = []
    for usual in (way * 360 / count,) if way else (360 / count, -360 / count):
        matches = [_match(patterns[i], patterns[(i + 1) % count], angles, usual, len(heights), reach) for i in range(count)]
        ways.append((float(np.mean([m.trust for m in matches])), usual, matches))
    trust, usual, matches = max(ways, key=lambda way: way[0])
    turns, rises = _around(matches, usual)
    steps = (np.diff([*turns, turns[0] + math.copysign(360, usual)])) * math.copysign(1, usual)
    if steps.min() < 0.3 * abs(usual) or steps.max() > 1.8 * _VIEW:
        trust = 0.0  # a part of the bottle is missing
    return turns, rises * (heights[-1] - heights[0]), trust


def _settle(bottle: Bottle, zoom: float, first: float) -> None:
    """Move every photo a little until its print lies on that of its neighbours."""
    angles, heights = np.arange(-_VIEW, _VIEW + 0.1, 1.0), np.linspace(0.04, 0.96, 260)
    count = len(bottle.photos)

    def pattern(i: int, pose: Array) -> Array:
        camera = camera_of(bottle.photos[i], pose, zoom)
        return _pattern(_unroll(bottle.photos[i], camera, bottle.outline, angles, heights - bottle.rises[i]))

    known = [pattern(i, bottle.photos[i].pose) for i in range(count)]
    # The last number turns the bottle, in steps of 0.3 degrees.
    kinds = ((1, 1, 0, 0, 0, 0), (1, -1, 0, 0, 0, 0), (0, 0, 1, 1, 0, 0), (0, 0, 1, 0, 0, 0), (0, 0, 0, 1, 0, 0), (0, 0, 0, 0, 2, 0), (0, 0, 0, 0, 0, 1))
    moves = [np.array(kind, dtype=float) for kind in kinds]
    rows = np.arange(len(heights))[:, None]
    for i in range(count):
        near = [(i - 1) % count, (i + 1) % count]
        start = np.append(bottle.photos[i].pose, bottle.turns[i] / 0.3)

        def fit(state: Array, i: int = i, near: list[int] = near, start: Array = start) -> float:
            mine, score = pattern(i, state[:5]), 0.0
            for other in near:
                where = (angles + state[5] * 0.3 - bottle.turns[other] + 180) % 360 - 180 + _VIEW
                both = (where >= 0) & (where <= len(angles) - 1.01)
                if both.sum() < 8:
                    continue
                shape = (len(rows), int(both.sum()))
                theirs = _sample(known[other], np.broadcast_to(where[both], shape), np.broadcast_to(rows, shape))
                ours = mine[:, both]
                power = math.sqrt(float((ours * ours).sum() * (theirs * theirs).sum())) + 40.0 * ours.size
                score += float((ours * theirs).sum()) / power
            return score - 0.0006 * float(np.abs(state - start).sum())  # where nothing is printed, nothing moves

        state, step = start, first
        now = fit(state)
        while step >= 0.5:
            better = False
            for move in moves if i else moves[:-1]:
                for sign in (step, -step):
                    while (new := fit(state + sign * move)) > now + 2e-4:
                        state, now, better = state + sign * move, new, True
            if not better:
                step /= 2
        photo = bottle.photos[i]
        photo.pose, bottle.turns[i] = state[:5], state[5] * 0.3
        bottle.cameras[i], known[i] = camera_of(photo, photo.pose, zoom), pattern(i, photo.pose)


def measure(images: Sequence[bytes], boxes: Sequence[Box]) -> Bottle:
    """From photos in the order they were taken, each after turning the bottle a bit further, the first from the front."""
    photos = [load(data, box) for data, box in zip(images, boxes, strict=True)]
    shares = [(b[2] - b[0]) * p.edges.shape[1] / ((b[3] - b[1]) * p.edges.shape[0]) for p, b in zip(photos, boxes, strict=True)]
    widest = float(np.median(shares)) / 2
    if not 0.08 < widest < 0.4:
        raise NotRound("not the shape of a bottle")

    def look(zoom: float, rounds: Sequence[float]) -> tuple[Array, list[Camera]]:
        cameras = [camera_of(p, p.pose, zoom) for p in photos]
        outline = _outline(photos, cameras, widest)
        for step in rounds:
            for photo in photos:
                _place(photo, outline, zoom, step)
            cameras = [camera_of(p, p.pose, zoom) for p in photos]
            outline = _outline(photos, cameras, widest)
        return outline, cameras

    def tilt(pitch: float) -> None:
        for photo in photos:
            photo.pose[4] = pitch / _TILT

    look(1, (24.0, 12.0, 6.0))
    # How the camera was held shows in how the printed lines bend.
    zooms = (1.0,) if all(photo.known for photo in photos) else (1.0, 2.0)
    tried = {}
    way = 0
    for zoom in zooms:
        for pitch in (-0.04, 0.02, 0.08, 0.15):
            tilt(pitch)
            outline, cameras = look(zoom, ())
            turns, _, trust = _join(photos, cameras, outline, way=way)
            way = way or (1 if turns[1] > 0 else -1)
            tried[pitch, zoom] = trust - 0.03 * (zoom - 1)
    logger.debug("tilt and zoom: %s", tried)
    pitch, zoom = max(tried, key=lambda option: tried[option])
    tilt(pitch)
    outline, cameras = look(zoom, ())
    # Most photos agree where the floor is; the print shows which ones took a line on the table for it.
    for reach, step in ((15, 6.0), (10, 3.0)):
        rises = _join(photos, cameras, outline, reach, way)[1]
        for photo, rise in zip(photos, rises, strict=True):
            photo.pose[2:4] += rise * (photo.pose[3] - photo.pose[2])
        outline, cameras = look(zoom, (step,))
    turns, rises, trust = _join(photos, cameras, outline, way=way)
    bottle = Bottle(outline, photos, cameras, turns, rises, trust)
    for first in (6.0, 2.0):
        _settle(bottle, zoom, first)
    # The tilt is known better now, and with it the outline.
    bottle.outline = _outline(photos, bottle.cameras, widest)
    return bottle


def _light(strips: Sequence[Array], turns: Array, opaque: NDArray[np.bool_], angles: Array) -> list[Array]:
    """The brightness of every photo by angle, from what two photos show of the same spot on a label.

    The lamp does not turn with the bottle, so all photos share one curve and differ by their exposure.
    """
    count, step = len(strips), 2.0
    knots = np.arange(-_VIEW, _VIEW + 0.1, step)
    width = opaque.shape[1]
    logs = [np.log(np.maximum(8.0, strip.mean(axis=2))) for strip in strips]
    lines, values = [], []

    def line(photo: int, angle: float) -> Array:
        result = np.zeros(len(knots) + count)
        at = (angle + _VIEW) / step
        low = min(len(knots) - 2, max(0, int(at)))
        result[low], result[low + 1], result[len(knots) + photo] = 1 - (at - low), at - low, 1
        return result

    for i in range(count):
        other = (i + 1) % count
        for angle in np.arange(-_VIEW, _VIEW + 0.1, step):
            there = (angle + turns[i] - turns[other] + 180) % 360 - 180
            if abs(there) > _VIEW:
                continue
            rows = opaque[:, int(round((angle + turns[i] + 180) / 360 * width)) % width]
            if rows.sum() < 0.04 * len(rows):
                continue
            here = logs[i][rows, int(np.abs(angles - angle).argmin())]
            other_side = logs[other][rows, int(np.abs(angles - there).argmin())]
            lines.append(line(i, angle) - line(other, there))
            values.append(float(np.median(here - other_side)))
    for k in range(1, len(knots) - 1):  # a smooth curve
        bend = np.zeros(len(knots) + count)
        bend[k - 1 : k + 2] = (1.0, -2.0, 1.0)
        lines.append(bend * 3)
        values.append(0.0)
    small = np.eye(len(knots) + count) * 0.05
    solution = np.linalg.lstsq(np.stack([*lines, *small]), np.array([*values, *([0.0] * len(small))]), rcond=None)[0]
    curve = np.interp(angles, knots, solution[: len(knots)])
    middle = float(np.median(curve))
    return [np.exp(np.clip(curve - middle + solution[len(knots) + i], -0.7, 0.7)) for i in range(count)]


def sheet_of(bottle: Bottle, opaque: NDArray[np.bool_] | None = None) -> Array:
    """The bottle's surface, unrolled: the first photo in the middle, the floor at the bottom.

    `opaque` = where labels and cap are (any size); with it the light is evened out.
    """
    angles = np.arange(-_VIEW, _VIEW + 0.01, 1 / _FINE)
    heights = np.linspace(1, 0, SHEET_HEIGHT)
    width = 360 * _FINE
    strips = [
        _unroll(photo, camera, bottle.outline, angles, heights - rise)
        for photo, camera, rise in zip(bottle.photos, bottle.cameras, bottle.rises, strict=True)
    ]
    if opaque is not None and opaque.any():
        rows = np.linspace(0, opaque.shape[0] - 1, SHEET_HEIGHT).round().astype(np.intp)
        light = _light(strips, bottle.turns, opaque[rows], angles)
        strips = [strip / bright[None, :, None] for strip, bright in zip(strips, light, strict=True)]
    total, weights = np.zeros((SHEET_HEIGHT, width, 3)), np.zeros(width)
    for strip, turn in zip(strips, bottle.turns, strict=True):
        weight = np.exp(-np.abs(angles) / 1.5)
        # Every column of the sheet from between two columns of the strip.
        columns = np.arange(math.ceil((turn - _VIEW + 180) * _FINE), math.floor((turn + _VIEW + 180) * _FINE) + 1)
        at = np.clip((columns / _FINE - 180 - turn + _VIEW) * _FINE, 0, len(angles) - 1.001)
        low, part = at.astype(np.intp), (at % 1)
        share = weight[low] * (1 - part) + weight[low + 1] * part
        total[:, columns % width] += (strip[:, low] * (1 - part)[None, :, None] + strip[:, low + 1] * part[None, :, None]) * share[None, :, None]
        weights[columns % width] += share
    result: Array = total / np.maximum(weights, 1e-12)[None, :, None]
    rim = round(0.018 * SHEET_HEIGHT)  # the last bit of the cap may show what is behind it
    result[:rim] = result[rim]
    return result


def _over_the_seam(boxes: Sequence[Box]) -> list[Box]:
    """A label on the back is cut by the edges of the sheet: its two boxes become one that goes on past the right edge."""
    ends = [box for box in boxes if box[2] > 0.98 and box[0] > 0.02]
    starts = [box for box in boxes if box[0] < 0.02 and box[2] < 0.98]
    result = [box for box in boxes if box not in ends and box not in starts]
    for end in ends:
        other = next((s for s in starts if min(s[3], end[3]) - max(s[1], end[1]) > 0.5 * (end[3] - end[1])), None)
        if other:
            starts.remove(other)
            result.append((end[0], min(end[1], other[1]), 1 + other[2], max(end[3], other[3])))
        else:
            result.append(end)
    return result + starts


def opaque_in(sheet: Array, boxes: Sequence[Box], cap_bottom: float) -> NDArray[np.bool_]:
    """Where labels and cap are. Boxes are rectangles; what looks like the glass around them at their edges is left out."""
    height, width = sheet.shape[:2]
    result = np.zeros((height, width), dtype=np.bool_)
    result[: round(cap_bottom * height)] = True
    for left, top, right, bottom in _over_the_seam(boxes):
        # A little wider, so that the edge of the label is certainly inside.
        x0, x1 = round((left - 0.012) * width), round((right + 0.012) * width)
        y0, y1 = max(0, round((top - 0.012) * height)), min(height, round((bottom + 0.012) * height))
        columns = np.arange(x0, x1) % width
        part = sheet[y0:y1:2, columns[::2]]
        if part.shape[0] < 12 or part.shape[1] < 12:
            continue
        glass = np.zeros(part.shape[:2], dtype=np.bool_)
        beside = [np.median(part[:, :3], axis=1), np.median(part[:, -3:], axis=1)]
        above = [np.median(part[:3], axis=0), np.median(part[-3:], axis=0)]
        like = np.zeros_like(glass)
        paper = np.median(part.reshape(-1, 3), axis=0)  # a box that is too small has paper at its edges, not glass
        for side in beside:
            like |= (np.abs(part - side[:, None]).max(axis=2) < 26) & (np.abs(side - paper).max(axis=1) > 40)[:, None]
        for side in above:
            like |= (np.abs(part - side[None]).max(axis=2) < 26) & (np.abs(side - paper).max(axis=1) > 40)[None]
        glass[[0, -1]] = like[[0, -1]]
        glass[:, [0, -1]] = like[:, [0, -1]]
        for _ in range(sum(glass.shape)):  # spread from the edge as far as it looks like glass
            wider = glass.copy()
            wider[1:] |= glass[:-1]
            wider[:-1] |= glass[1:]
            wider[:, 1:] |= glass[:, :-1]
            wider[:, :-1] |= glass[:, 1:]
            wider &= like
            if (wider == glass).all():
                break
            glass = wider
        label = ~glass
        if label.mean() < 0.35:  # a label in the colour of the whisky: better the whole box
            label[:] = True
        full = np.repeat(np.repeat(label, 2, axis=0), 2, axis=1)[: y1 - y0, : len(columns)]
        result[y0:y1, columns] |= full
    return result


def picture_of(sheet: Array) -> Image.Image:
    return Image.fromarray(np.clip(sheet, 0, 255).astype(np.uint8))


def skin_of(sheet: Array, opaque: NDArray[np.bool_]) -> bytes:
    """The file the 3D bottle is dressed with: the sheet and, to its right, white where it is opaque."""
    height, width = opaque.shape
    page = Image.new("RGB", (2 * width, height))
    page.paste(picture_of(sheet), (0, 0))
    mask = Image.fromarray(opaque.astype(np.uint8) * 255).filter(ImageFilter.MedianFilter(5)).filter(ImageFilter.GaussianBlur(0.8))
    page.paste(mask.convert("RGB"), (width, 0))
    out = io.BytesIO()
    page.save(out, "JPEG", quality=88)
    return out.getvalue()


def outline_of(bottle: Bottle) -> list[float]:
    """Radii from the floor to the top, as the 3D bottle needs them."""
    at = np.linspace(0, len(bottle.outline) - 1, OUTLINE_POINTS)
    return [round(float(r), 4) for r in np.interp(at, np.arange(len(bottle.outline)), bottle.outline)]
