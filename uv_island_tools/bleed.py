"""Pixel-space clearance between UV islands, independent of editor zoom."""

from dataclasses import dataclass
from functools import cached_property
from math import inf

from .packing import Triangle, _proper_crossing, _tree, bounds, box_distance_sq, cross


@dataclass(frozen=True)
class Edge:
    a: complex
    b: complex

    @cached_property
    def box(self):
        return bounds((self.a, self.b))

    def project(self, point):
        vector = self.b - self.a
        length_sq = abs(vector) ** 2
        if not length_sq:
            return self.a
        t = ((point - self.a) * vector.conjugate()).real / length_sq
        return self.a + min(1.0, max(0.0, t)) * vector


def closest_points(first, second):
    a, b, c, d = first.a, first.b, second.a, second.b
    if _proper_crossing(a, b, c, d):
        point = a + (b - a) * (cross(c - a, d - c) / cross(b - a, d - c))
        return 0.0, point
    candidates = ((a, second.project(a)), (b, second.project(b)),
                  (first.project(c), c), (first.project(d), d))
    left, right = min(candidates, key=lambda pair: abs(pair[0] - pair[1]))
    return abs(left - right), (left + right) / 2


def _nearby(tree, box, limit):
    """Query the packer's bounding volume tree using a shrinking search radius."""
    index = 0
    while index < len(tree):
        node = tree[index]
        if box_distance_sq(box, node.box) > limit() ** 2:
            index = node.skip
            continue
        if node.triangle >= 0:
            yield node.triangle
        index += 1


class Footprint:
    def __init__(self, island, width, height):
        self.island = island

        def pixels(point):
            return complex(point.real * width, point.imag * height)

        self.edges = tuple(Edge(pixels(a), pixels(b)) for a, b in island.boundary)
        if not self.edges:
            self.edges = tuple(Edge(pixels(p), pixels(p)) for _, p in island.topology.vertices)
        self.box = bounds([p for edge in self.edges for p in (edge.a, edge.b)])
        self.outline = frozenset(frozenset((edge.a, edge.b)) for edge in self.edges)
        self.triangles = tuple(Triangle.from_points(tuple(map(pixels, points))) for points in island.triangles)

    @cached_property
    def edge_tree(self):
        return _tree(self.edges)

    @cached_property
    def triangle_tree(self):
        return _tree(self.triangles)

    def contains(self, point):
        box = bounds((point,))
        for index in _nearby(self.triangle_tree, box, lambda: 0):
            triangle = self.triangles[index]
            a, b, c = triangle.points
            if triangle.nondegenerate and all(cross(v - u, point - u) >= 0 for u, v in ((a, b), (b, c), (c, a))):
                return True
        return False


@dataclass(frozen=True)
class Risk:
    distance: float
    midpoint: complex
    islands: tuple


class Preview:
    def __init__(self, islands, width, height, gap, ignore_stacks=False):
        self.width, self.height = width, height
        self.safe_gap = max(1, gap)
        self.minimum = inf
        self.risks = []
        self.intersections = []
        self.contained = []
        self.ignored = 0
        self.footprints = [Footprint(i, width, height) for i in islands if i.visible_faces]
        if len(self.footprints) < 2:
            return
        tree = _tree(self.footprints)

        def cutoff():
            return max(self.safe_gap, self.minimum)

        for index, first in enumerate(self.footprints):
            for other in _nearby(tree, first.box, cutoff):
                if other <= index:
                    continue
                second = self.footprints[other]
                snap_id = first.island.snap_id
                if (snap_id and snap_id == second.island.snap_id) or (
                        ignore_stacks and first.outline == second.outline):
                    self.ignored += 1
                    continue
                self._compare(first, second, cutoff)
        self.risks.sort(key=lambda risk: risk.distance)

    def _compare(self, first, second, cutoff):
        distance = inf
        midpoint = None
        for edge in first.edges:
            for index in _nearby(second.edge_tree, edge.box, cutoff):
                other = second.edges[index]
                gap, point = closest_points(edge, other)
                if gap < self.safe_gap:
                    self.intersections.append((edge, other))
                if gap < distance:
                    distance, midpoint = gap, point
                    self.minimum = min(self.minimum, gap)

        # A fully enclosed island can overlap another without crossing its boundary.
        if distance > 0 and box_distance_sq(first.box, second.box) == 0:
            for inner, outer in ((first, second), (second, first)):
                point = inner.edges[0].a
                if outer.contains(point):
                    distance, midpoint = 0, point
                    self.minimum = 0
                    self.contained.extend(inner.triangles)
                    break
        if distance < self.safe_gap:
            self.risks.append(Risk(distance, midpoint, (first.island, second.island)))

    @property
    def problem_islands(self):
        return list({island.key: island for risk in self.risks for island in risk.islands}.values())
