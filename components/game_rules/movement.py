"""Witnessed movement. Continuous translation per ray, sampled turn stations and angles."""

from collections import deque
from dataclasses import dataclass
from itertools import chain
from numbers import Real
import math

import numpy as np

from . import geometry as g
from .scene import find_unit, special_rules, tray_provenance, validate_scene

ORDERS = ('advance', 'double', 'back', 'sidestep_left', 'sidestep_right', 'change_facing', 'halt')
INCH = 25.4
MAX_POSES = 400


def _angles(step):
    positive = [i * step for i in range(1, math.ceil(90 / step))] + [90.]
    return [-v for v in reversed(positive)] + [0.] + positive


def _advance(center, direction, distance):
    return center[0] + distance * direction[0], center[1] + distance * direction[1]


def _bounds(points):
    xs, ys = zip(*points)
    return min(xs), min(ys), max(xs), max(ys)


def _obstacles(scene, unit, order, rules, cancel):
    fly = 'fly' in rules
    for other in scene['units']:
        if other is unit:
            continue
        friendly = unit['side'] is not None and unit['side'] == other['side']
        channel = 'landing' if friendly or fly else 'travel'
        yield other['unit_id'], other['corners_mm'], channel, None
    for item in scene['terrain']:
        kind = item['kind']
        engine = unit['unit_kind'] == 'war_engine' and kind == 'obstacle'
        double = order == 'double' and (kind == 'obstacle' or
                                         kind == 'difficult' and 'pathfinder' not in rules)
        channel = 'sampling'
        if engine or kind == 'blocking' or double:
            channel = 'travel' if engine or not fly else 'landing'
        triangles = g.triangles(item['polygon_mm'], cancel=cancel)
        if triangles is None:
            return
        for index, poly in enumerate(triangles):
            yield 'terrain ' + item['terrain_id'], poly, channel, (item['terrain_id'], index)


@dataclass
class _Ray:
    center: tuple
    heading: float
    offsets: tuple
    direction: tuple
    limit: float
    blocker: str | None
    intervals: list
    events: list
    contacts: list

    @property
    def clear(self):
        return bool(self.intervals and self.intervals[0][0] == 0)

    def stations(self, distance_steps=None, station_step_mm=12.7):
        if self.limit <= 0:
            return [0.]
        if distance_steps is not None:
            divisions = max(6, distance_steps)
        else:
            q = self.limit / station_step_mm
            nearest = round(q)
            divisions = max(1, nearest if abs(q - nearest) <= 1e-12 * max(1., q) else math.ceil(q))
        return sorted({0., self.limit, *(self.limit * i / divisions for i in range(1, divisions)),
                       *(t for t in self.events if 0 < t < self.limit)})

    def point(self, distance):
        return _advance(self.center, self.direction, distance)


class _Sweep:
    def __init__(self, scene, unit, order, rules, center, heading, cancel=None, max_rays=None):
        self.cancel = cancel
        self.max_rays = max_rays
        self.stopped = False
        self.board = scene['board_size_mm']
        self.order = order
        self.heading = heading
        self.offsets = [g.sub(p, center) for p in unit['corners_mm']]
        self.obstacles = [(name, poly, channel, piece, _bounds(poly), tuple(g.sat_axes(poly)))
                          for name, poly, channel, piece in _obstacles(scene, unit, order, rules, cancel)]
        self.slices = {}
        self.count = 0

    def _slice(self, heading):
        angle = math.radians(heading - self.heading)
        c, s = math.cos(angle), math.sin(angle)
        offsets = tuple((c*x - s*y, s*x + c*y) for x, y in self.offsets)
        theta = math.radians(heading)
        x, y = math.cos(theta), math.sin(theta)
        direction = {'back': (-x, -y), 'sidestep_left': (y, -x),
                     'sidestep_right': (-y, x)}.get(self.order, (x, y))
        return offsets, _bounds(offsets), tuple(g.sat_axes(offsets))[:2], direction, {}

    def cast(self, center, heading, budget, conflicts=None):
        if ((self.cancel is not None and self.cancel.is_set()) or
                (self.max_rays is not None and self.count >= self.max_rays)):
            self.stopped = True
            return None
        self.count += 1
        heading %= 360
        if heading not in self.slices:
            self.slices[heading] = self._slice(heading)
        offsets, bounds, axes, direction, cache = self.slices[heading]
        left, top, right, bottom = bounds
        x, y = center
        dx, dy = direction
        limit, blocker = budget, None
        off_board = False
        for gap, speed in ((x + left, -dx), (y + top, -dy),
                           (self.board[0] - x - right, dx), (self.board[1] - y - bottom, dy)):
            if gap < -g.EPS:
                off_board = True
                limit, blocker = 0., 'board edge'
                if conflicts is not None:
                    conflicts.add(blocker)
            elif speed > 1e-14 and gap < speed * limit:
                limit, blocker = max(0., gap / speed), 'board edge'

        # Reject distant polygons before building heading-specific slabs.
        x0, x1 = x + left + min(0., dx*limit), x + right + max(0., dx*limit)
        y0, y1 = y + top + min(0., dy*limit), y + bottom + max(0., dy*limit)
        exclusions, events, hits = [], [], []
        for i, (name, poly, channel, piece, (l, t, r, b), fixed) in enumerate(self.obstacles):
            if r < x0 or l > x1 or b < y0 or t > y1:
                continue
            if i not in cache:
                cache[i] = tuple(g.sweep_slabs(poly, fixed, offsets, axes, direction))
            hit = g.overlap_interval(cache[i], center)
            if hit is None:
                continue
            start, end, enter_axis, leave_axis = hit
            if end <= 0 or start > limit:
                continue
            if piece is not None:
                hits.append((start, end, (*piece, enter_axis, leave_axis)))
            if channel == 'sampling':
                continue
            if start < 0 and conflicts is not None:
                conflicts.add(name)
            if channel == 'travel':
                if start < 0:
                    exclusions.append((start, end))
                if start < limit:
                    limit, blocker = max(0., start), name
            else:
                exclusions.append((start, end))
                if piece is None:
                    events.extend((start, end))

        # A later travel blocker can hide earlier hits. Clip only sampling
        # evidence, never the open intervals used to decide landing legality.
        contacts = []
        for start, end, signature in hits:
            if start <= limit:
                lo, hi = max(0., start), min(limit, end)
                contacts.append((signature, start < 0, end > limit + g.EPS, lo, hi))
                events.extend((lo, hi))
        legal = [] if off_board else list(g.landing_intervals(limit, exclusions))
        return _Ray(center, heading, offsets, direction, limit, blocker, legal, events, contacts)


def _contact_order(contacts):
    """Order entry and exit boundaries, grouping coincident contacts."""
    boundaries = sorted((hit[j], i, j) for i, hit in enumerate(contacts) for j in (3, 4))
    groups = []
    for distance, piece, edge in boundaries:
        if not groups or distance - start > g.EPS:
            start = distance
            groups.append(set())
        groups[-1].add((piece, edge))
    return groups


def _different(a, b, threshold):
    if (a.clear != b.clear or a.blocker != b.blocker or abs(a.limit - b.limit) > threshold
            or len(a.intervals) != len(b.intervals) or len(a.contacts) != len(b.contacts)):
        return True
    for (s, e), (u, v) in zip(a.intervals, b.intervals):
        if ((e - s <= g.EPS) != (v - u <= g.EPS)
                or (a.limit - e <= g.EPS) != (b.limit - v <= g.EPS)
                or abs(s - u) > threshold or abs(e - v) > threshold):
            return True
    # Piece order is stable within a sweep. Compare discrete features exactly,
    # but let continuous distances vary up to the physical jump threshold.
    for left, right in zip(a.contacts, b.contacts):
        if (left[:3] != right[:3] or abs(left[3] - right[3]) > threshold
                or abs(left[4] - right[4]) > threshold):
            return True
    return len(a.contacts) > 1 and _contact_order(a.contacts) != _contact_order(b.contacts)


def _fan(sweep, center, heading, remaining, angles, min_step, threshold, initial=None):
    """Finish the base grid before refining discontinuities, including the circular seam."""
    rays, boundary = {}, set()
    if initial is not None:
        rays[0.] = rays[360.] = initial

    def sample(turn):
        ray = sweep.cast(center, heading + turn, remaining)
        if ray is None:
            return False
        # Illegal pivots still carry contact signatures for refinement.
        rays[turn] = ray
        return True

    for angle in angles:
        if angle not in rays and not sample(angle):
            break

    def refine(a, b):
        if sweep.stopped or not _different(rays[a], rays[b], threshold):
            return
        boundary.update((a, b))
        mid = (a + b) / 2
        if b - a >= 2 * min_step and a < mid < b and sample(mid):
            boundary.add(mid)
            refine(a, mid)
            refine(mid, b)

    for a, b in zip(angles, angles[1:]):
        if sweep.stopped:
            break
        refine(a, b)
    for angle, ray in sorted(rays.items()):
        if angle and angle != 360 and ray.clear:
            yield angle if angle <= 180 else angle - 360, ray, angle in boundary


def _waypoint(center, heading, turn=0.):
    return dict(center_mm=list(center), heading_deg=heading, pivot_deg=turn)


def _path(before, center, heading, turn):
    path = [_waypoint((x, y), h, t) for x, y, h, t in before]
    if turn:
        path.append(_waypoint(center, heading, turn))
    return path


def _leg(prefix, ray, distance):
    if distance == 0:
        return prefix
    return prefix + ((*ray.point(distance), ray.heading, 0.),)


def _rectangle(center, offsets):
    return [(center[0] + x, center[1] + y) for x, y in offsets]


def _readonly_array(array, dtype, shape=None):
    arr = np.ascontiguousarray(array, dtype=dtype)
    return np.frombuffer(arr.tobytes(), dtype=dtype).reshape(arr.shape if shape is None else shape)


@dataclass(frozen=True, eq=False)
class SpanBatch:
    """Immutable packed landing intervals shared by the worker and Live consumers."""
    hull_points: np.ndarray
    hull_counts: np.ndarray
    start_mm: np.ndarray
    end_mm: np.ndarray
    travel_dir: np.ndarray
    heading_deg: np.ndarray
    s_mm: np.ndarray
    e_mm: np.ndarray
    base_distance_mm: np.ndarray
    front_edge: int
    pre_prefixes: tuple[tuple[tuple[float, float, float, float], ...], ...]
    pre_prefix_ids: np.ndarray
    pivot_center_mm: np.ndarray
    pivot_deg: np.ndarray

    def __len__(self) -> int:
        return int(self.hull_counts.shape[0])

    def path_prefix(self, index):
        return _path(self.pre_prefixes[self.pre_prefix_ids[index]], self.pivot_center_mm[index].tolist(),
                     float(self.heading_deg[index]), float(self.pivot_deg[index]))

    @classmethod
    def pack(cls, spans, edge):
        prefixes = {}
        ids = [prefixes.setdefault(p.before, len(prefixes)) for p in spans]
        counts = [len(p.hull) for p in spans]
        points = np.fromiter(chain.from_iterable(point for p in spans for point in p.hull),
                             dtype=np.float64, count=2 * sum(counts))

        def pairs(values):
            return _readonly_array(values, np.float64, (-1, 2))

        return cls(hull_points=pairs(points), hull_counts=_readonly_array(counts, np.int32),
                   start_mm=pairs([p.start for p in spans]), end_mm=pairs([p.end for p in spans]),
                   travel_dir=pairs([p.direction for p in spans]),
                   heading_deg=_readonly_array([p.heading for p in spans], np.float64),
                   s_mm=_readonly_array([p.s for p in spans], np.float64),
                   e_mm=_readonly_array([p.e for p in spans], np.float64),
                   base_distance_mm=_readonly_array([p.base for p in spans], np.float64),
                   front_edge=edge, pre_prefixes=tuple(prefixes),
                   pre_prefix_ids=_readonly_array(ids, np.int32),
                   pivot_center_mm=pairs([p.center for p in spans]),
                   pivot_deg=_readonly_array([p.turn for p in spans], np.float64))


@dataclass(slots=True)
class _Span:
    hull: list
    start: tuple
    end: tuple
    direction: tuple
    heading: float
    s: float
    e: float
    base: float
    before: tuple
    center: tuple
    turn: float

    def path(self):
        return _path(self.before, self.center, self.heading, self.turn)

    def as_dict(self, edge):
        return dict(hull_mm=self.hull, start_mm=self.start, end_mm=self.end,
                    heading_deg=self.heading, front_edge=edge, travel_dir=self.direction,
                    s_mm=self.s, e_mm=self.e, base_distance_mm=self.base, path_prefix=self.path())


class _Footprints:
    def __init__(self, edge):
        self.edge = edge
        self.spans = []
        self.representatives = []
        self.reach = 0.

    def add(self, ray, base, before, turn, priority=False):
        for s, e in ray.intervals:
            start, end = ray.point(s), ray.point(e)
            corners = _rectangle(end, ray.offsets)
            hull = corners if s == e else g.hull(_rectangle(start, ray.offsets) + corners)
            self.spans.append(_Span(hull, start, end, ray.direction, ray.heading, s, e, base,
                                    before, ray.center, turn))
            self.reach = max(self.reach, base + e)
            self.representatives.append((priority or len(ray.intervals) > 1, corners))

    def poses(self):
        # Every interval carries its own witness. Limit only the legacy JSON sample.
        count = len(self.spans)
        indices = range(count)
        if count > MAX_POSES:
            essential, rest = [], []
            for i, (priority, _) in enumerate(self.representatives):
                (essential if priority else rest).append(i)
            if len(essential) >= MAX_POSES:
                essential, rest = [], essential
            n = MAX_POSES - len(essential)
            indices = sorted(essential + [rest[i * len(rest) // n] for i in range(n)])
        for i in indices:
            span = self.spans[i]
            path = span.path()
            end, heading = span.end, span.heading
            pivots = sum(bool(p['pivot_deg']) for p in path)
            if span.e:
                path = path + [_waypoint(end, heading)]
            yield dict(center_mm=end, corners_mm=self.representatives[i][1],
                       front_edge=self.edge, heading_deg=heading,
                       distance_mm=span.base + span.e, pivots=pivots, path=path)


@dataclass
class _Station:
    ray: _Ray
    distance: float
    remaining: float
    prefix: tuple
    turn: float

    @property
    def center(self):
        return self.ray.point(self.distance)


def _second_stations(candidates, cell_mm, num_bins, rounds, max_stations, stats):
    """Only identical continuous poses dominate. Cells schedule the remaining work."""
    unique = {}
    for index, (station, special) in enumerate(candidates):
        x, y = station.center
        pose = x + 0., y + 0., station.ray.heading % 360. + 0.
        tie = -abs(station.turn), station.turn < 0, index
        rank = -station.remaining, not special, *tie
        if pose not in unique or rank < unique[pose][0]:
            unique[pose] = rank, station

    cells = {}
    for (x, y, heading), (rank, station) in unique.items():
        # Use the normalized heading's exact ratio so rounding cannot cross a bin edge.
        num, den = heading.as_integer_ratio()
        heading_bin = (num * num_bins // (360 * den)) % num_bins
        key = (math.floor(x / cell_mm), math.floor(y / cell_mm), heading_bin)
        neg_remaining, ordinary, *tie = rank
        cells.setdefault(key, []).append(((ordinary, neg_remaining, *tie), station))
    stats.update(pivot2_candidates=len(candidates), pivot2_raw_candidates=len(candidates),
                 pivot2_exact_duplicates=len(candidates) - len(unique), pivot2_cells=len(cells))

    queues = [deque(sorted(cells[key])) for key in sorted(cells)]
    selected = []
    while queues and (rounds is None or rounds > 0):
        for queue in queues:
            selected.append(queue.popleft()[1])
            if len(selected) == max_stations:
                return selected
        queues = [queue for queue in queues if queue]
        if rounds is not None:
            rounds -= 1
    return selected


def _number(name, value, low=0., high=math.inf):
    if (isinstance(value, bool) or not isinstance(value, (int, float)) or
            not low <= value <= high or value <= 0 or value == math.inf):
        raise ValueError(f'{name} must be finite, positive and in [{low}, {high}]')
    try:
        return float(value)
    except OverflowError as error:
        raise ValueError(f'{name} is too large') from error


def _positive_count(name, value, maximum=None):
    if (isinstance(value, bool) or not isinstance(value, int) or value < 1
            or maximum is not None and value > maximum):
        raise ValueError(f'{name} must be a positive integer' +
                         (f' up to {maximum}' if maximum else ''))


def reachable_poses(scene, unit_id, order='advance', angle_step_deg=7.5, distance_steps=None, *,
                    front_edge=None, cancel=None, station_step_mm=None, min_angle_step_deg=3.75,
                    discontinuity_distance_mm=25.4, frontier_cell_mm=25.4, frontier_heading_bin_deg=15.,
                    frontier_rounds=1, max_second_stations=None, max_rays=None,
                    refine_second_pivot=True, compact=False):
    cancelled = cancel.is_set if cancel is not None else lambda: False
    if cancelled():
        return None
    if order not in ORDERS:
        raise ValueError(f"order must be one of {', '.join(ORDERS)}")
    angle_step_deg = _number('angle_step_deg', angle_step_deg, 1, 180)
    min_angle_step_deg = _number('min_angle_step_deg', min_angle_step_deg, .25, 180)
    threshold = _number('discontinuity_distance_mm', discontinuity_distance_mm)
    if distance_steps is not None:
        if station_step_mm is not None:
            raise ValueError('distance_steps and station_step_mm are mutually exclusive')
        _positive_count('distance_steps', distance_steps, 20)
    else:
        station_step_mm = _number('station_step_mm', 12.7 if station_step_mm is None else station_step_mm,
                                  .5, 10000)
    cell = _number('frontier_cell_mm', frontier_cell_mm, 1, 10000)
    q = 360. / _number('frontier_heading_bin_deg', frontier_heading_bin_deg, .25, 360.)
    num_bins = round(q)
    if abs(q - num_bins) > 1e-9:
        raise ValueError('frontier_heading_bin_deg must evenly divide 360')
    for name, count in (('frontier_rounds', frontier_rounds), ('max_second_stations', max_second_stations),
                        ('max_rays', max_rays)):
        if count is not None:
            _positive_count(name, count)
    if not isinstance(refine_second_pivot, bool) or not isinstance(compact, bool):
        raise ValueError('refine_second_pivot and compact must be booleans')
    # Validation elsewhere intentionally rejects negative Speed. For Move only,
    # a nonpositive Speed disables translation but leaves stationary orders usable.
    if isinstance(scene, dict) and isinstance(scene.get('units'), list):
        for i, candidate in enumerate(scene['units']):
            if isinstance(candidate, dict) and candidate.get('unit_id') == unit_id:
                speed = candidate.get('speed_in')
                if isinstance(speed, Real) and math.isfinite(speed) and speed < 0:
                    units = scene['units'].copy()
                    units[i] = dict(candidate, speed_in=0)
                    scene = dict(scene, units=units)
                break
    scene = validate_scene(scene, cancel=cancel)
    if scene is None or cancelled():
        return None
    unit = find_unit(scene, unit_id)
    edge = unit['front_edge'] if front_edge is None else front_edge
    if edge is not None and (isinstance(edge, bool) or not isinstance(edge, int) or edge not in range(4)):
        raise ValueError('front_edge must be 0..3 or null')

    warnings = list(scene['warnings'])
    complete = scene.get('geometry_complete', True)
    retained = sorted(u['unit_id'] for u in scene['units'] if u.get('tray_source') == 'retained')
    if retained:
        warnings.append('Occluded units use retained trays: ' + ', '.join(retained))
    if not complete:
        warnings.append('Incomplete geometry. Missing trays may invalidate paths.')
    state, kind, rules = unit['state'], unit['unit_kind'], special_rules(unit)
    for flag in ('engaged', 'wavering'):
        if state[flag] is None:
            warnings.append(f'{flag} unknown. Assuming false for this preview.')
    if kind is None:
        warnings.append('unit_kind unknown. Assuming an ordinary unit.')
    if kind == 'individual' or 'individual' in rules:
        warnings.append('Unengaged Individuals may freely pivot in any direction before an order. '
                        'Only the chosen facing is evaluated.')
    yielding = sorted({other['unit_id'] for other in scene['units']
                       if other is not unit and 'yielding' in special_rules(other)})
    if yielding:
        warnings.append(f"Yielding units ({', '.join(yielding)}) may be ignored during movement, "
                        "but the final position must be clear. This preview applies ordinary collision "
                        "rules and may underestimate reach.")
    unsupported = sorted(rules - {'fly', 'pathfinder'})
    if unsupported:
        warnings.append('Unsupported movement rules: ' + ', '.join(unsupported))
    if 'fly' in rules:
        warnings.append('Fly ignores traversal. Intermediate pivot endpoints conservatively require clearance.')
    if any(u['side'] is None for u in scene['units']):
        warnings.append('Unknown-side units count as enemies for traversal.')

    corners = unit['corners_mm']
    center = tuple(g.center(corners))
    stats = dict(rays_evaluated=0, spans_count=0, poses_count=0, pivot2_candidates=0,
                 pivot2_raw_candidates=0, pivot2_exact_duplicates=0, pivot2_cells=0,
                 pivot2_selected=0, pivot2_pruned=0, pruned_pivot2_stations=0, truncated=False)
    result = dict(status='unavailable', mode='move', unit_id=unit_id, unit_retained=unit_id in retained,
                  tray_provenance=tray_provenance(scene['units'], warnings),
                  retained_units=retained, geometry_complete=complete, order=order, front_edge=edge,
                  front_edge_mm=None, warnings=warnings, poses=[], spans=[], stats=stats,
                  origin_center_mm=center, origin_corners_mm=corners, origin_heading_deg=None,
                  budget_mm=0., max_reach_mm=0.)

    def unavailable(reason):
        if compact:
            result['spans'] = SpanBatch.pack([], edge if edge is not None else -1)
        return None if cancelled() else dict(result, reason=reason)

    if edge is None:
        return unavailable('Choose a front edge for this unit.')
    _, _, normal, width = g.front_frame(corners, edge)
    heading = math.degrees(math.atan2(normal[1], normal[0])) % 360
    result.update(front_edge_mm=[corners[edge], corners[(edge + 1) % 4]],
                  origin_heading_deg=heading, half_width_mm=width / 2)
    if state['engaged'] and order != 'halt':
        return unavailable('Engaged units can only Halt among the supported orders.')
    if state['wavering'] and order not in ('halt', 'back', 'change_facing'):
        return unavailable('Wavering units may only Halt, Change Facing or Back.')
    if kind == 'war_engine' and order == 'double':
        return unavailable('War Engines cannot move At the Double.')
    budget = 0.
    if order not in ('halt', 'change_facing'):
        if not unit['speed_in']:
            return unavailable('Enter a positive Speed for this order.')
        budget = unit['speed_in'] * INCH * {'advance': 1, 'double': 2}.get(order, 0.5)

    sweep = _Sweep(scene, unit, order, rules, center, heading, cancel, max_rays)
    conflicts = set()
    initial = sweep.cast(center, heading, budget, conflicts)
    if initial is None:
        return None
    if conflicts:
        warnings.append('Initial overlap or off-board footprint: ' + ', '.join(sorted(conflicts)))
    footprints = _Footprints(edge)
    prefix = ((*center, heading, 0.),)
    footprints.add(initial, 0., prefix, 0., True)
    if order == 'change_facing':
        angles = sorted({0., 90., 180., 270., 360.,
                         *(i * angle_step_deg for i in range(1, math.ceil(360 / angle_step_deg))
                           if i * angle_step_deg < 360.)})
        for angle, ray, _ in _fan(sweep, center, heading, 0., angles, min_angle_step_deg, threshold, initial):
            footprints.add(ray, 0., prefix, angle)
    elif order != 'halt':
        angles = _angles(angle_step_deg)
        candidates = []
        for d0 in initial.stations(distance_steps, station_step_mm):
            if sweep.stopped:
                break
            at = initial.point(d0)
            before = _leg(prefix, initial, d0)
            for angle, ray, boundary in _fan(sweep, at, heading, budget - d0, angles,
                                              min_angle_step_deg, threshold):
                footprints.add(ray, d0, before, angle, True)
                if order == 'advance':
                    path = before + ((*at, ray.heading, angle),)
                    for d1 in ray.stations(distance_steps, station_step_mm):
                        rem = budget - d0 - d1
                        special = (d0 == d1 == 0 or rem == 0 or
                                   (boundary or ray.blocker is not None) and d1 == ray.limit)
                        candidates.append((_Station(ray, d1, rem, path, angle), special))
        if cancelled():
            return None
        selected = _second_stations(candidates, cell, num_bins, frontier_rounds, max_second_stations, stats)
        minimum = min_angle_step_deg if refine_second_pivot else angle_step_deg
        for station in selected:
            if sweep.stopped:
                break
            before = _leg(station.prefix, station.ray, station.distance)
            count = sweep.count
            for angle, ray, boundary in _fan(sweep, station.center, station.ray.heading, station.remaining,
                                             angles, minimum, threshold):
                footprints.add(ray, budget - station.remaining, before, angle, abs(angle) == 90 or boundary)
            if sweep.count > count:
                stats['pivot2_selected'] += 1
        pruned = len(candidates) - stats['pivot2_exact_duplicates'] - stats['pivot2_selected']
        stats.update(pivot2_pruned=pruned, pruned_pivot2_stations=pruned)
    if cancelled():
        return None
    poses = list(footprints.poses())
    spans = (SpanBatch.pack(footprints.spans, edge) if compact
             else [span.as_dict(edge) for span in footprints.spans])
    if cancelled():
        return None
    stats.update(rays_evaluated=sweep.count, spans_count=len(spans), poses_count=len(poses),
                 truncated=sweep.stopped or stats['pivot2_pruned'] > 0)
    if order == 'halt':
        reason = 'Halt in place.' if poses else 'Halt is available, but the current footprint is not clear.'
    elif poses:
        reason = 'Estimated footprint union from sampled pivots. Hover to inspect a witness path.'
    else:
        reason = 'No clear landing found in this sample. Unexplored paths may exist.'
    return dict(result, status='estimated', reason=reason, poses=poses, spans=spans,
                budget_mm=budget, max_reach_mm=footprints.reach)
