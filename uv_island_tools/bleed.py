"""Pixel-space clearance between UV islands, independent of editor zoom."""

from dataclasses import dataclass
from collections import defaultdict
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


@dataclass(frozen=True)
class Island:
    key: tuple
    boundary: tuple
    triangles: tuple
    faces: tuple = ()


def _outline(edges):
    """Canonicalize straight subdivisions without rounding nearby positions together."""
    neighbors = defaultdict(set)
    for edge in edges:
        if edge.a != edge.b:
            neighbors[edge.a].add(edge.b)
            neighbors[edge.b].add(edge.a)
    for point, adjacent in neighbors.items():
        if len(adjacent) != 2:
            continue
        a, b = adjacent
        if cross(a - point, b - point) == 0 and ((a - point).conjugate() * (b - point)).real < 0:
            neighbors[a].remove(point)
            neighbors[b].remove(point)
            neighbors[a].add(b)
            neighbors[b].add(a)
            adjacent.clear()
    return frozenset(frozenset((a, b)) for a, adjacent in neighbors.items() for b in adjacent)


class Footprint:
    def __init__(self, island, width, height):
        self.island = island

        def pixels(point):
            return complex(point.real * width, point.imag * height)

        self.edges = tuple(Edge(pixels(a), pixels(b)) for a, b in island.boundary)
        if not self.edges:
            self.edges = tuple(Edge(pixels(p), pixels(p)) for tri in island.triangles for p in tri)
        self.box = bounds([p for edge in self.edges for p in (edge.a, edge.b)])
        self.outline = _outline(self.edges)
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


def count_risk_pairs(islands, width, height, gap):
    """Skip minimum distances, label positions and overlay geometry for a quick check."""
    stacks = {}
    for island in islands:
        shape = Footprint(island, width, height)
        stacks.setdefault(shape.outline or island.key, shape)
    shapes = list(stacks.values())
    if len(shapes) < 2:
        return 0
    tree = _tree(shapes)
    gap = max(1, gap)

    def limit():
        return gap

    def at_risk(first, second):
        for edge in first.edges:
            for index in _nearby(second.edge_tree, edge.box, limit):
                if closest_points(edge, second.edges[index])[0] < gap:
                    return True
        return box_distance_sq(first.box, second.box) == 0 and (
            first.contains(second.edges[0].a) or second.contains(first.edges[0].a))

    return sum(at_risk(first, shapes[j]) for i, first in enumerate(shapes)
               for j in _nearby(tree, first.box, limit) if j > i)


class Preview:
    def __init__(self, islands, width, height, gap, previous=None):
        self.width, self.height = width, height
        self.safe_gap = max(1, gap)
        self.minimum = inf
        self.risks = []
        self.intersections = []
        self.contained = []
        self.ignored = 0
        self.footprints = []
        self._shapes = {}
        self._pairs = {}
        if previous and (previous.width, previous.height, previous.safe_gap) != (width, height, self.safe_gap):
            previous = None
        stacks = {}
        members = defaultdict(list)
        for island in islands:
            shape = previous._shapes.get(island) if previous else None
            if shape is None:
                shape = Footprint(island, width, height)
            self._shapes[island] = shape
            key = shape.outline or island.key
            if key not in stacks:
                stacks[key] = shape
                self.footprints.append(shape)
            group = members[stacks[key]]
            self.ignored += len(group)
            group.append(island)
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
                key = (first, second)
                pair = previous._pairs.get(key) if previous else None
                if pair is None:
                    pair = self._compare(first, second, cutoff)
                distance, midpoint, intersections, contained = pair
                self.minimum = min(self.minimum, distance)
                if distance < self.safe_gap:
                    self._pairs[key] = pair
                    self.intersections.extend(intersections)
                    self.contained.extend(contained)
                    self.risks.append(Risk(distance, midpoint, tuple(members[first] + members[second])))
        self.risks.sort(key=lambda risk: risk.distance)

    def _compare(self, first, second, cutoff):
        distance = inf
        midpoint = None
        intersections = []
        contained = ()

        def limit():
            return min(cutoff(), max(self.safe_gap, distance))

        for edge in first.edges:
            for index in _nearby(second.edge_tree, edge.box, limit):
                other = second.edges[index]
                gap, point = closest_points(edge, other)
                if gap < self.safe_gap:
                    intersections.append((edge, other))
                if gap < distance:
                    distance, midpoint = gap, point

        # A fully enclosed island can overlap another without crossing its boundary.
        if distance > 0 and box_distance_sq(first.box, second.box) == 0:
            for inner, outer in ((first, second), (second, first)):
                point = inner.edges[0].a
                if outer.contains(point):
                    distance, midpoint = 0, point
                    contained = inner.triangles
                    break
        return distance, midpoint, intersections, contained

    @property
    def problem_islands(self):
        return list({island.key: island for risk in self.risks for island in risk.islands}.values())
