"""Find the handwriting in a photo of a sheet of paper."""

from dataclasses import dataclass

import cv2
import numpy as np
from PIL import Image

SIDE = 1000  # the photo is made this long: enough for a pen line
CLEAR = 0.82  # ink must be at least so much darker than the paper around it


class NoInk(ValueError):
    """There is no handwriting in the photo."""


@dataclass(frozen=True)
class Writing:
    """One piece of handwriting, cut out of the photo."""

    mask: np.ndarray  # 255: ink, 0: paper
    gray: np.ndarray  # black ink on white paper, without shadows


def find_ink(photo: Image.Image) -> Writing:
    """All handwriting in the photo."""
    image = np.asarray(photo.convert("RGB"))
    scale = SIDE / max(image.shape[:2])
    way = cv2.INTER_AREA if scale < 1 else cv2.INTER_LINEAR
    image = cv2.resize(image, None, fx=scale, fy=scale, interpolation=way)
    # The brightest of red, green and blue: the printed lines of an exercise
    # book are colored and nearly vanish. Too little contrast, as with a red
    # pen: the normal gray.
    for gray in (image.max(axis=2), cv2.cvtColor(image, cv2.COLOR_RGB2GRAY)):
        even = _without_shadows(gray)
        mask = _dark(even)
        if mask is None:
            continue
        mask = _without_specks(_without_edge(_without_lines(mask)))
        if mask.any():
            return cut(Writing(mask, even))
    raise NoInk("I can't see any writing. Use a dark pen on white paper.")


def cut(writing: Writing) -> Writing:
    """Only the box around the ink."""
    x, y, w, h = cv2.boundingRect(writing.mask)
    mask = writing.mask[y : y + h, x : x + w]
    gray = writing.gray[y : y + h, x : x + w].copy()
    near = cv2.dilate(mask, np.ones((7, 7), np.uint8))
    gray[near == 0] = 255
    return Writing(mask, gray)


def pieces(writing: Writing) -> list[Writing]:
    """The characters of a sheet with more than one: ink with a gap around it.
    How wide that gap is, nobody knows, so there are wide and narrow ones."""
    found, seen = [], set()
    side = max(writing.mask.shape)
    for gap in (0.08, 0.04, 0.02):
        size = max(3, round(side * gap))
        joined = cv2.dilate(writing.mask, np.ones((size, size), np.uint8))
        count, labels = cv2.connectedComponents(joined)
        for label in range(1, count):
            mask = np.where(labels == label, writing.mask, 0).astype(np.uint8)
            box = cv2.boundingRect(mask)
            if box in seen or max(box[2:]) < side * 0.1:
                continue
            seen.add(box)
            found.append(cut(Writing(mask, writing.gray)))
    found.sort(key=lambda piece: -max(piece.mask.shape))
    return found[:12]


def _without_shadows(gray: np.ndarray) -> np.ndarray:
    """Divided by the paper around every point: white paper becomes 255."""
    paper = cv2.dilate(gray, np.ones((45, 45), np.uint8))
    paper = cv2.GaussianBlur(paper, (0, 0), 20)
    return cv2.divide(cv2.GaussianBlur(gray, (3, 3), 0), paper, scale=255)


def _dark(even: np.ndarray) -> np.ndarray | None:
    limit, _ = cv2.threshold(even, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    limit = min(max(limit, 110), 255 * CLEAR)
    mask = (even < limit).astype(np.uint8) * 255
    # Noise and the weave of the paper are never clearly dark.
    dark = even[mask > 0]
    if dark.size < 50 or np.percentile(dark, 20) > 255 * (CLEAR - 0.1):
        return None
    return mask


def _without_lines(mask: np.ndarray) -> np.ndarray:
    """Ruled lines go from one edge of the paper to the other; strokes don't."""
    side = min(mask.shape)
    # The edge of the photo, or the dark table beside the paper.
    dark = cv2.morphologyEx(mask, cv2.MORPH_OPEN, np.ones((31, 31), np.uint8))
    table = cv2.subtract(dark, _without_edge(dark))
    table = cv2.dilate(table, np.ones((25, 25), np.uint8))
    edge = table.copy()
    edge[[0, -1]] = edge[:, [0, -1]] = 255
    to_edge = cv2.distanceTransform(255 - edge, cv2.DIST_L2, 5)
    found = cv2.HoughLinesP(
        mask, 1, np.pi / 720, 200, minLineLength=0.6 * side, maxLineGap=0.03 * side
    )
    lines = np.zeros_like(mask)
    for x1, y1, x2, y2 in [] if found is None else found.reshape(-1, 4):
        if max(to_edge[y1, x1], to_edge[y2, x2]) < 0.05 * side:
            cv2.line(lines, (int(x1), int(y1)), (int(x2), int(y2)), 255, 7)
    # The table stays in one piece, for _without_edge to remove.
    lines = cv2.subtract(lines, table)
    if not lines.any():
        return mask
    rest = cv2.bitwise_and(mask, cv2.bitwise_not(lines))
    # Strokes that crossed a line have a gap now.
    closed = cv2.morphologyEx(rest, cv2.MORPH_CLOSE, np.ones((13, 13), np.uint8))
    return cv2.bitwise_or(rest, cv2.bitwise_and(closed, mask))


def _without_edge(mask: np.ndarray) -> np.ndarray:
    """The table beside the paper, or a finger, touches the edge."""
    _, labels = cv2.connectedComponents(mask)
    edge = np.concatenate([labels[0], labels[-1], labels[:, 0], labels[:, -1]])
    inside = np.where(np.isin(labels, np.unique(edge)), 0, mask).astype(np.uint8)
    return inside


def _without_specks(mask: np.ndarray) -> np.ndarray:
    """Dirt is much smaller than a dot of the pen."""
    if not mask.any():
        return mask
    count, labels, stats, _ = cv2.connectedComponentsWithStats(mask)
    areas = stats[:, cv2.CC_STAT_AREA]
    pen = pen_width(mask)
    small = [n for n in range(1, count) if areas[n] < max(12, 0.6 * pen * pen)]
    return np.where(np.isin(labels, small), 0, mask).astype(np.uint8)


def pen_width(mask: np.ndarray) -> float:
    """How thick the lines are, in pixels."""
    depth = cv2.distanceTransform(mask, cv2.DIST_L2, 5)
    ridge = depth[(depth >= cv2.dilate(depth, np.ones((3, 3)))) & (depth > 0)]
    return 2 * float(np.percentile(ridge, 75)) if ridge.size else 1.0
