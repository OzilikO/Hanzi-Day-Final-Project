"""Find the strokes of a character in the ink on the paper.

A photo shows only where the ink is, not which stroke it belongs to. The
character is known, so its model strokes are laid over the thin middle line of
the ink and pulled towards it, first all together, then each on its own, at last
bent a little. This is the idea of Coherent Point Drift (Myronenko & Song,
2010): every point of the ink belongs to all strokes near it, more to those that
run in the same direction, and "near" gets smaller step by step.

Nothing is trained. The numbers were chosen on 6,763 characters with known
strokes and on scans of real handwriting, see docs/report-notes.md.
"""

from dataclasses import dataclass
from itertools import pairwise

import cv2
import numpy as np

STEP = 0.03  # distance of the points of a model stroke; the character is 1 wide
ROUNDS, BENDING_ROUNDS = 24, 6
FAR, NEAR = 0.11, 0.022  # what "near" means in the first and the last round
SAME_WAY = 1.5  # how much the direction counts
TOGETHER, ALONE = 30.0, 4.0  # how strongly a stroke keeps to the others
STIFF, HOLD = 20.0, 0.3  # how little a stroke can bend

# What speaks for a missing stroke: ink that no stroke explains, strokes without
# ink, strokes far from their place, and bent strokes.
WEIGHTS = np.array([2.45, 0.43, 0.16, 0.41])
BETTER = 0.1  # leaving a stroke out must explain the ink so much better
BETTER_EMPTY = 0.03  # the same when a stroke has hardly any ink
MUCH_BETTER = 0.4  # or this part of the cost is left
THIN, EMPTY = 0.6, 0.2  # ink of a stroke, compared with its length
STRIDE = 0.02  # how far the end of a stroke looks for more ink
SPARE = 0.055  # ink so far from all strokes does not belong to them


@dataclass(frozen=True)
class Found:
    """The strokes in the ink, in pixels of the picture."""

    strokes: list[np.ndarray | None]  # of the character, in its order
    extra: list[np.ndarray]  # lines that belong to no stroke

    @property
    def missing(self) -> int:
        return sum(stroke is None for stroke in self.strokes)


def find_strokes(mask: np.ndarray, model: list[np.ndarray]) -> Found:
    """`model`: the middle lines of the strokes, y down, 1 is the full width."""
    line = middle_line(mask)
    mixed = np.random.default_rng(0).permutation(line)
    ink = mixed[:300]  # enough to lay the strokes over it
    worth = 1.1 * len(line) / len(ink)  # pixels of the line per point of the ink
    kept = list(range(len(model)))
    best = _Fit(ink, model, worth)
    while len(kept) > 1 and best.cost > BETTER_EMPTY:
        fits = [_Fit(ink, [model[k] for k in kept if k != out], worth) for out in kept]
        n = min(range(len(fits)), key=lambda i: fits[i].cost)
        if not _is_missing(best, fits[n].cost):
            break
        best = fits[n]
        del kept[n]
    strokes: list[np.ndarray | None] = [None] * len(model)
    for k, stroke in zip(kept, _to_the_ends(best, mixed[:1500]), strict=True):
        strokes[k] = best.to_picture(stroke)
    return Found(strokes, _extra(mask.shape, line, best))


def _is_missing(fit: "_Fit", cost_without: float) -> bool:
    """Should the stroke be left out that explains the ink worst?"""
    thinnest = fit.inked.min()
    better = fit.cost - cost_without
    if thinnest < THIN and better > (BETTER_EMPTY if thinnest < EMPTY else BETTER):
        return True
    return better > BETTER and cost_without < MUCH_BETTER * fit.cost


def middle_line(mask: np.ndarray) -> np.ndarray:
    """The points (x, y) of the ink, thinned to lines of one pixel."""
    thin = cv2.ximgproc.thinning(mask, thinningType=cv2.ximgproc.THINNING_GUOHALL)
    y, x = np.nonzero(thin)
    return np.c_[x, y].astype(float)


def evenly(line: np.ndarray, count: int | None = None) -> np.ndarray:
    """The same line with points at equal distances."""
    steps = np.hypot(*np.diff(line, axis=0).T)
    along = np.r_[0, np.cumsum(steps)]
    count = count or max(4, round(along[-1] / STEP) + 1)
    at = np.linspace(0, along[-1], count)
    return np.c_[np.interp(at, along, line[:, 0]), np.interp(at, along, line[:, 1])]


def length(line: np.ndarray) -> float:
    return float(np.hypot(*np.diff(line, axis=0).T).sum())


class _Fit:
    """The model strokes laid over the ink."""

    def __init__(self, ink: np.ndarray, model: list[np.ndarray], worth: float):
        self._lay_box_over_box(ink, np.vstack(model))
        self.ink = (ink - self._ink_middle) / self._scale + self._middle
        lines = [evenly(stroke) for stroke in model]
        ends = np.cumsum([0] + [len(line) for line in lines])
        self._parts = [slice(a, b) for a, b in pairwise(ends)]
        self._move(lines)
        self._judge(worth / np.sqrt(self._scale.prod()))

    def _lay_box_over_box(self, ink: np.ndarray, model: np.ndarray) -> None:
        size = np.ptp(model, axis=0)
        scale = np.ptp(ink, axis=0) / np.maximum(size, 1e-6)
        if size.min() < 0.2:  # 一 has no height: the width decides alone
            scale[:] = scale[size.argmax()]
        self._scale = np.maximum(scale, 1e-3)
        self._middle = (model.min(axis=0) + model.max(axis=0)) / 2
        self._ink_middle = (ink.min(axis=0) + ink.max(axis=0)) / 2

    def to_picture(self, points: np.ndarray) -> np.ndarray:
        return (points - self._middle) * self._scale + self._ink_middle

    def _move(self, lines: list[np.ndarray]) -> None:
        start, parts = np.vstack(lines), self._parts
        ways = [np.gradient(line, axis=0) for line in lines]
        centers = [line.mean(axis=0) for line in lines]
        homes = [np.c_[x - c, np.ones(len(x))] for x, c in zip(lines, centers)]
        everything = np.c_[start, np.ones(len(start))]
        whole = np.array([[1.0, 0], [0, 1], [0, 0]])  # how the character moves
        moves = [whole] * len(lines)  # how every stroke moves
        ink_ways = _directions(self.ink)
        points = start.copy()
        for n in range(ROUNDS):
            done = n / (ROUNDS - 1)
            near = FAR * (NEAR / FAR) ** done
            together = TOGETHER * (ALONE / TOGETHER) ** done
            way = np.vstack([w @ m[:2] for w, m in zip(ways, moves, strict=True)])
            way /= np.maximum(np.hypot(*way.T), 1e-9)[:, None]
            double = np.c_[way[:, 0] ** 2 - way[:, 1] ** 2, 2 * way[:, 0] * way[:, 1]]
            same = SAME_WAY * (double @ ink_ways.T - 1)
            share, weight, target = self._share(points, near, same)
            whole = _solve(everything, weight, target, whole, (0.1, 0.1, 0.5))
            pull = (0.04 * together, 0.04 * together, 0.3 * together)
            for k, part in enumerate(parts):
                usual = np.vstack([whole[:2], centers[k] @ whole[:2] + whole[2]])
                moves[k] = _solve(homes[k], weight[part], target[part], usual, pull)
                points[part] = homes[k] @ moves[k]
        straight = points.copy()
        for _ in range(BENDING_ROUNDS):
            share, weight, target = self._share(points, NEAR, same)
            for part in parts:
                base, w = straight[part], weight[part]
                bend = np.diff(np.eye(len(base)), 2, axis=0)
                hold = np.diag(w + HOLD) + STIFF * bend.T @ bend
                move = np.linalg.solve(hold, w[:, None] * (target[part] - base))
                points[part] = base + move
        self._points, self._shares = points, share
        self._straight, self._usual = straight, everything @ whole
        self.strokes = [points[part] for part in parts]

    def _share(self, points: np.ndarray, near: float, same: np.ndarray):
        """How much every ink point belongs to every stroke point, and where the
        ink pulls the stroke points to."""
        share = np.exp(-_far(points, self.ink) / (2 * near * near) + same)
        share /= share.sum(axis=0) + 0.05
        weight = share.sum(axis=1)
        return share, weight, share @ self.ink / np.maximum(weight, 1e-9)[:, None]

    def _judge(self, worth: float) -> None:
        lengths = np.array([max(length(stroke), 0.04) for stroke in self.strokes])
        ink = np.array([self._shares[part].sum() for part in self._parts])
        self.inked = ink * worth / lengths  # 1: as much ink as the stroke is long

        def apart(other: np.ndarray) -> np.ndarray:
            square = ((self._points - other) ** 2).sum(axis=1)
            return np.array([np.sqrt(square[part].mean()) for part in self._parts])

        spare = (_far(self._points, self.ink).min(axis=0) > 0.045**2).mean()
        moved = np.minimum(4, (apart(self._usual) / 0.1) ** 2)
        bent = np.minimum(4, (apart(self._straight) / 0.03) ** 2)
        empty = np.clip(1 - self.inked, 0, 1)
        self.cost = float(
            WEIGHTS
            @ [
                spare * lengths.sum(),
                lengths @ empty,
                lengths @ moved,
                lengths @ bent,
            ]
        )


def _far(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    """Squared distances of all points to all others."""
    return np.maximum((a**2).sum(1)[:, None] + (b**2).sum(1) - 2 * a @ b.T, 0)


def _directions(points: np.ndarray) -> np.ndarray:
    """Which way the line runs around every point: (cos 2a, sin 2a), because a
    line has no beginning; shorter where lines cross."""
    near = (_far(points, points) < 0.06**2).astype(float)
    count = near.sum(axis=1)
    x, y = points.T
    mean_x, mean_y = near @ x / count, near @ y / count
    xx = near @ (x * x) / count - mean_x**2
    yy = near @ (y * y) / count - mean_y**2
    xy = near @ (x * y) / count - mean_x * mean_y
    return np.c_[xx - yy, 2 * xy] / np.maximum(xx + yy, 1e-9)[:, None]


def _solve(home, weight, target, usual, pull) -> np.ndarray:
    """The move (3 x 2) that brings `home` to `target`, pulled to the usual one."""
    weighted = (home * weight[:, None]).T
    pulls = np.diag(pull)
    return np.linalg.solve(weighted @ home + pulls, weighted @ target + pulls @ usual)


def _to_the_ends(fit: _Fit, ink: np.ndarray) -> list[np.ndarray]:
    """Strokes keep about the length of the model. Here every end is cut off
    where its ink ends, or follows the ink that no other stroke runs along."""
    ink = (ink - fit._ink_middle) / fit._scale + fit._middle
    ways = _directions(ink)
    ends = [_ways(stroke) for stroke in fit.strokes]
    result = []
    for k, stroke in enumerate(fit.strokes):
        others = [n for n in range(len(ends)) if n != k]
        points = np.vstack([fit.strokes[n] for n in others] or [[[9.0, 9.0]]])
        taken = np.vstack([ends[n] for n in others] or [[[0.0, 0.0]]])
        for _ in range(2):  # the end, then the beginning
            stroke = _to_the_end(stroke, ink, ways, points, taken)[::-1]
        result.append(stroke)
    return result


def _to_the_end(stroke, ink, ways, points, taken) -> np.ndarray:
    def inked(point, way, near) -> np.ndarray | None:
        """The ink at the point that runs the same way."""
        here = ((ink - point) ** 2).sum(axis=1) < near * near
        here &= ways @ _double(way) > 0.3
        return ink[here].mean(axis=0) if here.sum() >= 2 else None

    line = list(stroke)
    while len(line) > 3 and inked(line[-1], line[-1] - line[-3], 0.03) is None:
        line.pop()
    if len(line) < len(stroke):
        return np.array(line)
    for _ in range(40):
        way = line[-1] - line[-min(4, len(line))]
        way = way / max(np.hypot(*way), 1e-9)
        target = inked(line[-1] + STRIDE * way, way, 0.02)
        if target is None:
            break
        by_others = ((points - target) ** 2).sum(axis=1) < 0.04**2
        if (by_others & (taken @ _double(way) > 0.5)).any():
            break
        ahead = float((target - line[-1]) @ way)
        if ahead < STRIDE / 3:
            break
        line.append((target + line[-1] + STRIDE * way) / 2)
    return np.array(line)


def _ways(line: np.ndarray) -> np.ndarray:
    way = np.gradient(line, axis=0)
    return _double(way / np.maximum(np.hypot(*way.T), 1e-9)[:, None])


def _double(way: np.ndarray) -> np.ndarray:
    """(cos 2a, sin 2a) of a direction, the same for both ways along a line."""
    way = way / max(np.hypot(*way.T).max(), 1e-9)
    x, y = way.T
    return np.stack([x * x - y * y, 2 * x * y], axis=-1)


def _extra(shape: tuple[int, int], line: np.ndarray, fit: _Fit) -> list[np.ndarray]:
    """Connected ink that is far from all strokes and long enough to be one."""
    ink = (line - fit._ink_middle) / fit._scale + fit._middle
    spare = line[_far(ink, np.vstack(fit.strokes)).min(axis=1) > SPARE**2]
    size = np.ptp(line, axis=0).max()
    picture = np.zeros(shape, np.uint8)
    picture[spare[:, 1].astype(int), spare[:, 0].astype(int)] = 255
    count, labels = cv2.connectedComponents(picture, connectivity=8)
    found = []
    for n in range(1, count):
        y, x = np.nonzero(labels == n)
        points = np.c_[x, y].astype(float)
        if len(points) < 0.1 * size:
            continue
        # From one end to the other along its longest direction.
        _, _, ways = np.linalg.svd(points - points.mean(axis=0), full_matrices=False)
        found.append(points[np.argsort(points @ ways[0])][:: max(1, len(points) // 16)])
    return found
