"""Base-to-base distance and Kings of War line-of-sight queries."""

import math
from dataclasses import dataclass, field
from fractions import Fraction
from itertools import chain

from . import geometry as g
from .scene import find_unit, rule_warnings, special_rules, tray_provenance, validate_scene


def measure_distance(scene, a_id, b_id):
    scene = validate_scene(scene)
    a, b = find_unit(scene, a_id), find_unit(scene, b_id)
    p, q = g.closest_points(a['corners_mm'], b['corners_mm'])
    distance = math.dist(p, q)
    retained = list(dict.fromkeys(unit['unit_id'] for unit in (a, b) if unit.get('tray_source') == 'retained'))
    warnings = list(dict.fromkeys(scene['warnings']))
    for uid in retained:
        message = f'{uid}: using occluded (retained) tray position.'
        if message not in warnings:
            warnings.append(message)
    return {'status': 'ok', 'distance_mm': distance, 'distance_in': distance / 25.4,
            'point_a_mm': p, 'point_b_mm': q, 'retained_units': retained,
            'tray_provenance': tray_provenance((a, b), warnings), 'warnings': warnings}


def _height(unit, scene, warnings, observer=False):
    height = unit['height']
    hills = [t for t in scene['terrain'] if t['kind'] == 'hill' and g.inside(g.center(unit['corners_mm']), t['polygon_mm'])]
    if len(hills) > 1:
        warnings.append(f"{unit['unit_id']}: overlapping hill footprints; effective height is unknown.")
        return None
    if hills:
        extra = hills[0]['height']
        height = None if height is None or extra is None else height + extra
    if observer and height is not None and 'leaper' in special_rules(unit):
        height += 1
    return height


def _samples(a, b, count):
    return [[a[k] + i / (count - 1) * (b[k] - a[k]) for k in (0, 1)] for i in range(count)]


def _edge_samples(a, b, count, terrain):
    values = _samples(a, b, count)
    # Add footprint intersections so even a narrow terrain-contained endpoint is tried.
    for t in terrain:
        for p, q in g.edges(t['polygon_mm']):
            hit = g.segment_hit(a, b, p, q)
            if hit is not None:
                values.append(hit)
    return values


def line_of_sight(scene, a_id, b_id, samples=9):
    scene = validate_scene(scene)
    a, b = find_unit(scene, a_id), find_unit(scene, b_id)
    warnings = rule_warnings(scene, scene['units'])
    warnings.append('LOS searches finite front-edge/base-edge samples; a clear ray is a witness, unsuccessful sampling is inconclusive.')
    result = {'status': 'unavailable', 'reason': '', 'warnings': warnings,
              'tray_provenance': tray_provenance(scene['units'], warnings),
              'retained_units': [unit['unit_id'] for unit in scene['units'] if unit.get('tray_source') == 'retained']}
    if isinstance(samples, bool) or not isinstance(samples, int) or not 2 <= samples <= 101:
        raise ValueError('samples must be an integer from 2 to 101')
    if a_id == b_id:
        result['reason'] = 'LOS requires two distinct units.'
        return result
    missing = [unit['unit_id'] for unit in (a, b) if unit['height'] is None]
    if missing:
        result['reason'] = f"Enter Height for {', '.join(missing)} to check LOS."
        return result
    if a['front_edge'] is None:
        result['reason'] = 'Observer front_edge is unknown.'
        return result
    ah, bh = _height(a, scene, warnings, True), _height(b, scene, warnings)
    unknown = [uid for uid, height in ((a_id, ah), (b_id, bh)) if height is None]
    if unknown:
        result['reason'] = f"Effective Height is unknown for {', '.join(unknown)}. Check the hill heights and footprints."
        return result
    if not g.front_arc_clip(b['corners_mm'], a['corners_mm'], a['front_edge']):
        result.update(status='blocked', reason='The entire target base is outside the 45-degree arc from the observer front corners.')
        return result
    blockers = []
    for unit in scene['units']:
        if unit['unit_id'] not in (a_id, b_id):
            blockers.append((unit['corners_mm'], _height(unit, scene, warnings), False))
    for t in scene['terrain']:
        if t['kind'] != 'decorative':
            blockers.append((t['polygon_mm'], t['height'], True))
    relevant = []
    for poly, height, terrain in blockers:
        if height is not None and max(ah, bh) > height:
            continue
        relevant.append((poly, height is not None, terrain))
    edge = a['front_edge']
    origins = _edge_samples(a['corners_mm'][edge], a['corners_mm'][(edge + 1) % 4], samples, scene['terrain'])
    targets = [p for c, d in g.edges(b['corners_mm']) for p in _edge_samples(c, d, samples, scene['terrain'])]
    unknown_hit = False
    for p in origins:
        for q in targets:
            obstructed = False
            for poly, known, terrain in relevant:
                if terrain and (g.inside(p, poly) or g.inside(q, poly)):
                    continue
                if g.ray_hits(p, q, poly):
                    obstructed = True
                    unknown_hit |= not known
                    break
            if not obstructed:
                if scene.get('geometry_complete') is False:
                    result.update(status='uncertain', reason='A registered unit has no valid tray; occlusion geometry is incomplete.')
                    return result
                result.update(status='clear', reason='A sampled front-facing-to-target-base ray is clear under the registered scene and supported mini-rulebook assumptions.', line_mm=[p, q])
                return result
    result.update(status='uncertain', reason='No clear sampled ray was found; sampling cannot prove complete occlusion.' + (' Heights are unknown for some intersecting geometry.' if unknown_hit else ''))
    return result


def _at(a, b, t):
    if t == 0:
        return a
    if t == 1:
        return b
    return [a[i] + t * (b[i] - a[i]) for i in (0, 1)]


def _aabb(points):
    x, y = zip(*points)
    return min(x), min(y), max(x), max(y)


def _boxes_meet(box, other):
    return all(box[i] <= other[i + 2] + g.EPS and other[i] <= box[i + 2] + g.EPS for i in (0, 1))


def _convex_sign(poly):
    vectors = [g.sub(b, a) for a, b in g.edges(poly)]
    turns = [g.cross(a, b) for a, b in g.edges(vectors)]
    if any(turn == 0 and g.dot(a, b) < 0 for turn, (a, b) in zip(turns, g.edges(vectors))):
        return 0
    if min(turns) >= 0 and max(turns) > 0:
        return 1
    if max(turns) <= 0 and min(turns) < 0:
        return -1
    return 0


@dataclass(frozen=True)
class _Blocker:
    uid: str
    polygon: list
    height: float
    is_terrain: bool = False
    box: tuple = field(init=False)
    pieces: list = field(init=False)
    exact_polygon: tuple = field(init=False)

    def __post_init__(self):
        object.__setattr__(self, 'box', _aabb(self.polygon))
        exact = tuple(map(_exact_point, self.polygon))
        pieces = [(self.polygon, exact, self.box)]
        if self.is_terrain and not _convex_sign(exact):
            pieces = [(poly, tuple(map(_exact_point, poly)), _aabb(poly))
                      for poly in g.triangles(self.polygon) if g.area(poly) != 0]
        object.__setattr__(self, 'pieces', pieces)
        object.__setattr__(self, 'exact_polygon', exact)

    def contains_endpoint(self, point):
        x, y = float(point[0]), float(point[1])
        left, top, right, bottom = self.box
        if not (left - g.EPS <= x <= right + g.EPS and top - g.EPS <= y <= bottom + g.EPS):
            return False
        return _inside_exact(_exact_point(point), self.exact_polygon)


def _exact_point(point):
    return tuple(map(Fraction, point))


def _inside_exact(point, polygon):
    x, y = point
    inside = False
    for a, b in g.edges(polygon):
        direction = g.sub(b, a)
        turn = g.cross(direction, g.sub(point, a))
        if turn == 0 and min(a[0], b[0]) <= x <= max(a[0], b[0]) and min(a[1], b[1]) <= y <= max(a[1], b[1]):
            return True
        if (a[1] > y) != (b[1] > y) and (turn > 0) == (direction[1] > 0):
            inside = not inside
    return inside


def _board_ray(origin, direction, size):
    """Slab-clip a half-line, retaining the front corner when it is on the board."""
    first, last = 0.0, math.inf
    anchor = [max(0.0, min(limit, p)) for p, limit in zip(origin, size)]
    for p, v, limit in zip(origin, direction, size):
        if v == 0:
            if p < 0 or p > limit:
                return [anchor, anchor]
            continue
        lo, hi = sorted((-p / v, (limit - p) / v))
        first, last = max(first, lo), min(last, hi)
    if first > last:
        return [anchor, anchor]
    return [[max(0.0, min(limit, p + t * v)) for p, v, limit in zip(origin, direction, size)]
            for t in (first, last)]


def _segment_interval(a, b, polygon):
    """Parametric clipping of a segment against a convex polygon (closed)."""
    first, last = 0, 1
    sign = 1 if g.area(polygon) > 0 else -1
    for c, d in g.edges(polygon):
        vector = g.sub(d, c)
        x = sign * g.cross(vector, g.sub(a, c))
        y = sign * g.cross(vector, g.sub(b, c))
        if x < 0 and y < 0:
            return None
        if x < 0:
            first = max(first, x / (x - y))
        elif y < 0:
            last = min(last, x / (x - y))
        if first > last:
            return None
    return first, last


def _split_parameters(a, b, blockers, *, exact=False):
    """Keep both ends of collinear intersections as well as crossing points."""
    if exact:
        a, b = _exact_point(a), _exact_point(b)
    direction = g.sub(b, a)
    length_sq = g.dot(direction, direction)
    values = {Fraction(0), Fraction(1)} if exact else {0.0, 1.0}
    if length_sq:
        box = _aabb((a, b))
        for blocker in blockers:
            if not _boxes_meet(box, blocker.box):
                continue
            polygon = blocker.exact_polygon if exact else blocker.polygon
            for c, d in g.edges(polygon):
                edge, offset = g.sub(d, c), g.sub(c, a)
                den = g.cross(direction, edge)
                if den:
                    t = g.cross(offset, edge) / den
                    u = g.cross(offset, direction) / den
                    if 0 <= t <= 1 and 0 <= u <= 1:
                        values.add(t)
                elif g.cross(offset, direction) == 0:
                    for p in (c, d):
                        t = g.dot(g.sub(p, a), direction) / length_sq
                        if 0 <= t <= 1:
                            values.add(t)
    return sorted(values)


def _cells(segments, terrain):
    result = {}
    half = Fraction(1, 2)
    for a, b in segments:
        a, b = _exact_point(a), _exact_point(b)
        points = [_at(a, b, t) for t in _split_parameters(a, b, terrain, exact=True)]
        for p, q in chain(zip(points, points[1:]), ((p, p) for p in points)):
            key = tuple(sorted((tuple(p), tuple(q))))
            if key not in result:
                mid = _at(p, q, half)
                exempt = {item.uid for item in terrain if item.contains_endpoint(mid)}
                result[key] = p, q, exempt
    return list(result.values())


def _ray_clear(p, q, blockers):
    pf, qf = [float(v) for v in p], [float(v) for v in q]
    box = _aabb((pf, qf))
    for item in blockers:
        if not _boxes_meet(box, item.box):
            continue
        if item.is_terrain and (item.contains_endpoint(p) or item.contains_endpoint(q)):
            continue
        if g.ray_hits(pf, qf, item.polygon):
            return False
    return True


def _clip_polygon(polygon, boundary, sign):
    for a, b in g.edges(boundary):
        vector = g.sub(b, a)
        clipped = []
        for x, y in g.edges(polygon):
            vx = sign * g.cross(vector, g.sub(x, a))
            vy = sign * g.cross(vector, g.sub(y, a))
            if vx >= 0:
                clipped.append(x)
            if (vx < 0) != (vy < 0):
                clipped.append(_at(x, y, vx / (vx - vy)))
        polygon = clipped
        if not polygon:
            break
    return polygon


def _distance_sq(a, b):
    delta = g.sub(a, b)
    return g.dot(delta, delta)


def _shadow(p, c, d, polygon):
    """Return the closed shadow and squared distance to its closest occluding point."""
    if _segment_interval(p, p, polygon) is not None:
        return (0, 1), 0
    if c == d:
        hit = _segment_interval(p, c, polygon)
        return ((0, 1), hit[0] ** 2 * _distance_sq(p, c)) if hit is not None else None
    pc, pd = g.sub(c, p), g.sub(d, p)
    orientation = g.cross(pc, pd)
    if orientation == 0:
        # On the target's supporting line, a blocker casts a shadow only past
        # its nearest intersection on either side of the origin.
        cd = g.sub(d, c)
        t = g.dot(g.sub(p, c), cd) / g.dot(cd, cd)
        start, end = min(t, 0), max(t, 1)
        hit = _segment_interval(_at(c, d, start), _at(c, d, end), polygon)
        if hit is None:
            return None
        lo, hi = (start + u * (end - start) for u in hit)
        if hi < t:
            return (0, max(0, min(1, hi))), (t - hi) ** 2 * g.dot(cd, cd)
        if lo > t:
            return (max(0, min(1, lo)), 1), (lo - t) ** 2 * g.dot(cd, cd)
        return (0, 1), 0
    sign = 1 if orientation > 0 else -1
    clipped = _clip_polygon(polygon, (p, c, d), sign)
    projections = []
    for v in clipped:
        pv = g.sub(v, p)
        toward_d = max(0, sign * g.cross(pc, pv))
        toward_c = max(0, sign * g.cross(pv, pd))
        if toward_c + toward_d > 0:
            projections.append(toward_d / (toward_c + toward_d))
    if not projections:
        return None
    nearest = min(_distance_sq(p, a if a == b else g.nearest(p, a, b)) for a, b in g.edges(clipped))
    return (min(projections), max(projections)), nearest


def _tangent_vertices(point, polygon):
    if _segment_interval(point, point, polygon) is not None:
        return polygon
    first = last = polygon[0]
    # From an exterior point the directions to a convex polygon span less
    # than a half-turn, so cross products order them without angle rounding.
    for vertex in polygon[1:]:
        ray = g.sub(vertex, point)
        if g.cross(ray, g.sub(first, point)) > 0:
            first = vertex
        if g.cross(g.sub(last, point), ray) > 0:
            last = vertex
    return first, last


def _critical_parameters(a, b, c, d, polygons, cancelled):
    if a == b:
        return [0]
    direction = g.sub(b, a)
    values = {0, 1}

    def add_line(x, y):
        vector = g.sub(y, x)
        denominator = g.cross(direction, vector)
        if denominator:
            t = g.cross(g.sub(x, a), vector) / denominator
            if 0 < t < 1:
                values.add(t)
        elif g.cross(g.sub(x, a), direction) == 0:
            # Collinear events where the origin passes an endpoint or vertex.
            t = g.dot(g.sub(x, a), direction) / g.dot(direction, direction)
            if 0 < t < 1:
                values.add(t)

    add_line(c, d)
    add_line(d, c)
    vertices = []
    for polygon in polygons:
        # An origin entering or leaving a piece changes its own full shadow.
        contact = _segment_interval(a, b, polygon)
        if contact is not None:
            values.update(contact)
        for endpoint in (c, d):
            for vertex in _tangent_vertices(endpoint, polygon):
                add_line(endpoint, vertex)
        # Target-line intersections can become fixed shadow endpoints when
        # tested against the shadow of another convex piece.
        points = list(polygon)
        contact = _segment_interval(c, d, polygon)
        if contact is not None:
            points.extend(_at(c, d, u) for u in contact)
        vertices.append(points)
    for index, points in enumerate(vertices):
        if cancelled():
            return None
        for v in points:
            if cancelled():
                return None
            for x in chain.from_iterable(vertices[index + 1:]):
                add_line(v, x)
    return sorted(values)


def _target_segments(target, terrain):
    exact_target = tuple(map(_exact_point, target))
    segments = list(g.edges(exact_target))
    for item in terrain:
        for a, b in g.edges(item.exact_polygon):
            ends = _segment_interval(a, b, exact_target)
            if ends is not None:
                segments.append(tuple(_at(a, b, t) for t in ends))
    return segments


_SHADOW_JOIN_TOLERANCE = 1e-9


def _merge_shadows(shadows, *, join_tolerance=0):
    merged = []
    for lo, hi in sorted(shadows):
        if join_tolerance:
            lo = 0 if lo <= join_tolerance else lo
            hi = 1 if hi >= 1 - join_tolerance else hi
        if merged and lo <= merged[-1][1] + join_tolerance:
            start, end = merged[-1]
            merged[-1] = start, max(end, hi)
        else:
            merged.append((lo, hi))
    return merged


def _open_gaps(merged):
    covered = 0
    for lo, hi in chain(merged, ((1, 1),)):
        if lo > covered:
            yield covered, lo
        covered = hi


def _cover_has_margin(intervals):
    """Require overlap on every join used to cover the segment."""
    covered = 0
    for lo, hi in sorted(intervals):
        if lo > 0 and lo >= covered - _SHADOW_JOIN_TOLERANCE:
            break
        covered = max(covered, hi)
        if covered == 1:
            return True
    return False


def _blocker_shadows(p, c, d, active):
    ranked = []
    for uid, pieces in active:
        for polygon in pieces:
            hit = _shadow(p, c, d, polygon)
            if hit is not None:
                interval, distance_sq = hit
                ranked.append((distance_sq, uid, interval))
    return [(uid, interval) for _, uid, interval in sorted(ranked)]


def _covering_blockers(shadows, *, join_tolerance=0):
    """Use the nearest blockers that expand the union until coverage is complete."""
    covered, selected = [], []
    for uid, interval in shadows:
        updated = _merge_shadows(chain(covered, (interval,)), join_tolerance=join_tolerance)
        if updated != covered:
            selected.append((uid, interval))
            covered = updated
            if covered == [(0, 1)]:
                break
    return selected


def _chord_boundary(a, b, c, d):
    """Return the outer sides of an exact convex sightline region."""
    for c, d in ((c, d), (d, c)):
        boundary = tuple(dict.fromkeys((a, b, d, c)))
        if (len(boundary) == 4 or (len(boundary) == 3 and (a == b or c == d))) and _convex_sign(boundary):
            return boundary, ((a, c), (b, d))
    base, tip = min(a, b, c, d), max(a, b, c, d)
    if all(g.cross(g.sub(tip, base), g.sub(p, base)) == 0 for p in (a, b, c, d)):
        if max(a, b) <= min(c, d):
            return (), ((max(a, b), min(c, d)),)
        if max(c, d) <= min(a, b):
            return (), ((max(c, d), min(a, b)),)
    return (), ()


def _separating_blocker(a, b, c, d, active):
    a, b, c, d = map(_exact_point, (a, b, c, d))
    boundary, sides = _chord_boundary(a, b, c, d)
    boundary_sign = _convex_sign(boundary) if boundary else 0
    front_box, target_box = _aabb((a, b)), _aabb((c, d))
    candidates = []
    for uid, pieces in active:
        for _, polygon, bounds in pieces:
            origin = _segment_interval(a, b, polygon) if _boxes_meet(front_box, bounds) else None
            target = _segment_interval(c, d, polygon) if _boxes_meet(target_box, bounds) else None
            # A convex blocker joining both outer sides separates the origin
            # and target sides. A triangular fan and a common collinear
            # segment give the same certificate when a side degenerates.
            if origin == (0, 1) or target == (0, 1) or (
                    sides and all(_segment_interval(p, q, polygon) is not None for p, q in sides)):
                candidates.append((uid, polygon, origin))
    if not candidates:
        return None

    def cone_distance(polygon, origin):
        if origin is not None:
            return Fraction(0)
        if not boundary:
            seg = sides[0] if sides else (c, d)
            hit = _segment_interval(*seg, polygon)
            if hit is None:
                return None
            p, q = seg
            lo, hi = hit
            return min(_distance_sq(a, _at(p, q, lo)), _distance_sq(a, _at(p, q, hi)),
                       _distance_sq(b, _at(p, q, lo)), _distance_sq(b, _at(p, q, hi)))
        clipped = _clip_polygon(polygon, boundary, boundary_sign)
        if not clipped:
            return None
        distances = (_distance_sq(p, x if x == y else g.nearest(p, x, y))
                     for p in (a, b) for x, y in g.edges(clipped))
        vertices = (_distance_sq(p, a if a == b else g.nearest(p, a, b)) for p in clipped)
        return min(chain(distances, vertices))

    best_dist, best_uid = min((cone_distance(polygon, origin), uid) for uid, polygon, origin in candidates)
    certifiers = {uid for uid, _, _ in candidates}
    # If any nearer non-certifying blocker enters the sight cone ahead of the
    # certifier, let the sweep compute the true foreground union attribution.
    if best_dist > 0:
        for uid, pieces in active:
            if uid in certifiers:
                continue
            for _, polygon, bounds in pieces:
                origin = _segment_interval(a, b, polygon) if _boxes_meet(front_box, bounds) else None
                other_dist = cone_distance(polygon, origin)
                if other_dist is not None and other_dist <= best_dist:
                    return None
    return best_uid


def _sweep_cell(a, b, c, d, active, blockers, cancelled):
    for exact in (False, True):
        half = Fraction(1, 2) if exact else 0.5
        if exact:
            # Repeat the whole cell. Converting an already rounded origin
            # cannot recover an interval that float interpolation collapsed.
            sa, sb, sc, sd = map(_exact_point, (a, b, c, d))
        else:
            sa, sb, sc, sd = (tuple(map(float, p)) for p in (a, b, c, d))
        pieces = [(uid, [rational if exact else poly for poly, rational, _ in rows]) for uid, rows in active]
        polygons = [poly for _, rows in pieces for poly in rows]
        critical = _critical_parameters(sa, sb, sc, sd, polygons, cancelled)
        if critical is None:
            return None
        contributors, uncertain_slit = set(), False
        for t in chain(((lo + hi) * half for lo, hi in zip(critical, critical[1:])), critical):
            if cancelled():
                return None
            p = _at(sa, sb, t)
            shadows = _blocker_shadows(p, sc, sd, pieces)
            gaps = list(_open_gaps(_merge_shadows(interval for _, interval in shadows)))
            for lo, hi in gaps:
                q = _at(sc, sd, (lo + hi) * half)
                if _ray_clear(p, q, blockers):
                    return 'clear', [list(map(float, p)), list(map(float, q))], []
            if exact and gaps:
                uncertain_slit = True
                continue
            selected = _covering_blockers(shadows)
            if not exact:
                robust = not gaps and _cover_has_margin(interval for _, interval in selected)
                if not robust or selected != _covering_blockers(shadows, join_tolerance=_SHADOW_JOIN_TOLERANCE):
                    break
            contributors.update(uid for uid, _ in selected)
        else:
            if uncertain_slit:
                return 'uncertain', None, []
            return 'blocked', None, contributors


def _active_pieces(origin, target, blockers):
    a, b, origin_exempt = origin
    c, d, target_exempt = target
    box = _aabb((a, b, c, d))
    return [(item.uid, [piece for piece in item.pieces if _boxes_meet(box, piece[2])])
            for item in blockers if _boxes_meet(box, item.box)
            and (not item.is_terrain or (item.uid not in origin_exempt and item.uid not in target_exempt))]


def _subcell(cell, original):
    a, b, exemptions = cell
    c, d, old_exemptions = original
    return exemptions == old_exemptions and ((a == c and b == d) or (a == b and a in (c, d)))


def _find_sightline(front, target, arc, blockers, samples, cancelled):
    terrain = [item for item in blockers if item.is_terrain]
    segments = _target_segments(target, terrain)
    a, b = front
    contact = _segment_interval(a, b, target)
    if contact is not None:
        p, q = (_at(a, b, t) for t in contact)
        stops = _split_parameters(p, q, blockers)
        for t in chain(stops, ((lo + hi) / 2 for lo, hi in zip(stops, stops[1:]))):
            point = _at(p, q, t)
            if _ray_clear(point, point, blockers):
                return 'clear', [point, point], []

    origin_cells, target_cells = _cells([front], terrain), _cells(segments, terrain)
    pairs = [(origin, base) for origin in origin_cells for base in target_cells]
    pairs.sort(key=lambda pair: sum(start == end for start, end, _ in pair))
    proofs = {}
    for index, (origin, base) in enumerate(pairs):
        if cancelled():
            return None
        # A certified segment also proves its endpoint cells when the
        # per-endpoint terrain exemptions are the same.
        uid = next((uid for old, uid in proofs.items()
                    if _subcell(origin, pairs[old][0]) and _subcell(base, pairs[old][1])), None)
        if uid is None:
            active = _active_pieces(origin, base, blockers)
            uid = _separating_blocker(*origin[:2], *base[:2], active)
        if uid is None:
            break
        proofs[index] = uid
    else:
        return 'blocked', None, sorted(set(proofs.values()))

    steps = sorted((i / (samples - 1) for i in range(samples)), key=lambda t: abs(t - 0.5))
    half = Fraction(1, 2)
    origins = [_at(a, b, t) for t in steps]
    origins.extend(_at(p, q, half) for p, q, _ in origin_cells)
    endpoints = {}
    for c, d in g.edges(arc):
        for t in steps:
            q = _at(c, d, t)
            if g.inside(q, target):
                endpoints.setdefault(tuple(q), None)
    for c, d in segments:
        cf, df = [float(v) for v in c], [float(v) for v in d]
        for t in steps:
            endpoints.setdefault(tuple(_at(cf, df, t)), None)
    for c, d, _ in target_cells:
        endpoints.setdefault(tuple(_at(c, d, half)), None)
    for p in origins:
        if cancelled():
            return None
        for q in endpoints:
            if _ray_clear(p, q, blockers):
                return 'clear', [list(map(float, p)), list(map(float, q))], []

    contributors, uncertain_slit = set(proofs.values()), False
    for index, (origin, base) in enumerate(pairs[len(proofs):], len(proofs)):
        if cancelled():
            return None
        active = _active_pieces(origin, base, blockers)
        if index != len(proofs):
            uid = _separating_blocker(*origin[:2], *base[:2], active)
            if uid is not None:
                contributors.add(uid)
                continue
        result = _sweep_cell(*origin[:2], *base[:2], active, blockers, cancelled)
        if result is None:
            return None
        status, _, covered_by = result
        if status == 'clear':
            return result
        uncertain_slit |= status == 'uncertain'
        contributors.update(covered_by)
    if uncertain_slit:
        return 'uncertain', None, []
    return 'blocked', None, sorted(contributors)


def line_of_sight_many(scene, observer_id, *, front_edge=None, samples=13, cancel=None):
    """Find a witness or classify occlusion for each known enemy in a live scene."""
    cancelled = cancel.is_set if cancel is not None else lambda: False
    if cancelled():
        return None
    scene = validate_scene(scene)
    observer = find_unit(scene, observer_id)
    if isinstance(samples, bool) or not isinstance(samples, int) or not 2 <= samples <= 101:
        raise ValueError('samples must be an integer from 2 to 101')
    edge = observer['front_edge'] if front_edge is None else front_edge
    if edge is not None and (isinstance(edge, bool) or not isinstance(edge, int) or edge not in range(4)):
        raise ValueError('front_edge must be 0..3 or null')
    complete = scene.get('geometry_complete', True)
    warnings = rule_warnings(scene, scene['units'])
    if not complete:
        warnings.append('A registered unit has no valid tray; occlusion geometry is incomplete.')
    provenance = tray_provenance(scene['units'], warnings)
    observer_retained = observer.get('tray_source') == 'retained'
    unavailable = {'status': 'unavailable', 'mode': 'los_many', 'observer_id': observer_id,
                   'tray_provenance': provenance, 'observer_retained': observer_retained, 'geometry_complete': complete, 'warnings': warnings}
    side = observer['side']
    if side is None:
        return dict(unavailable, reason=f'Enter Side for {observer_id} to check enemy LOS.')
    ah = _height(observer, scene, warnings, observer=True)
    if observer['height'] is None:
        return dict(unavailable, reason=f'Enter Height for {observer_id} to check LOS.')
    if ah is None:
        return dict(unavailable, reason=f'Effective Height is unknown for {observer_id}. Check the hill heights and footprints.')
    if edge is None:
        return dict(unavailable, reason='Observer front edge is unknown. Choose a direction to check LOS.')

    corners = observer['corners_mm']
    a, b = corners[edge], corners[(edge + 1) % 4]
    _, tangent, normal, _ = g.front_frame(corners, edge)
    board = scene['board_size_mm']
    arc_rays = {'edge': [a, b], 'left_ray': _board_ray(a, g.sub(normal, tangent), board),
                'right_ray': _board_ray(b, [n + t for n, t in zip(normal, tangent)], board)}
    blockers, targets, enemies = [], [], []
    ignored_units, ignored_terrain, ignored = [], [], []
    side_warnings, height_warnings = [], []
    for unit in scene['units']:
        if unit is observer:
            continue
        if cancelled():
            return None
        uid, unit_side, polygon = unit['unit_id'], unit['side'], unit['corners_mm']
        retained = unit.get('tray_source') == 'retained'
        height = _height(unit, scene, height_warnings)
        enemy = unit_side is not None and unit_side != side
        if enemy:
            enemies.append((uid, polygon, height, retained))
        if unit_side is None:
            side_warnings.append(f'{uid}: side is unknown; omitted from enemy LOS targets.')
        if height is not None:
            blockers.append(_Blocker(uid, polygon, height))
        else:
            height_warnings.append(f'{uid}: Height is unknown; ignored as a LOS blocker.')
            if not enemy:
                ignored_units.append({'unit_id': uid, 'corners_mm': polygon, 'side': unit_side, 'retained': retained})
                ignored.append(uid)
    for item in scene['terrain']:
        if cancelled():
            return None
        if item['kind'] == 'decorative':
            continue
        uid, height = item['terrain_id'], item['height']
        if height is None:
            ignored_terrain.append(uid)
            ignored.append(uid)
            height_warnings.append(f'{uid}: terrain Height is unknown; ignored as a LOS blocker.')
        else:
            blockers.append(_Blocker(uid, item['polygon_mm'], height, is_terrain=True))
    warnings.extend(height_warnings)
    warnings.extend(side_warnings)

    for uid, polygon, height, retained in enemies:
        if cancelled():
            return None
        distance = math.dist(*g.closest_points(corners, polygon)) / 25.4
        status, line, blocked_by = 'no_height', None, []
        if height is not None:
            arc = g.front_arc_clip(polygon, corners, edge)
            status = 'out_of_arc'
            if arc:
                relevant = [item for item in blockers if item.height >= max(ah, height)
                            and (item.is_terrain or item.uid != uid)]
                sightline = _find_sightline((a, b), polygon, arc, relevant, samples, cancelled)
                if sightline is None:
                    return None
                status, line, blocked_by = sightline
                if status == 'clear' and not complete:
                    status, line = 'uncertain', None
        targets.append({'unit_id': uid, 'status': status, 'corners_mm': polygon, 'line_mm': line,
                        'distance_in': distance, 'blocked_by': blocked_by, 'effective_height': height,
                        'retained': retained})

    if cancelled():
        return None
    visible = sum(target['status'] == 'clear' for target in targets)
    blocked = sum(target['status'] == 'blocked' for target in targets)
    return {'status': 'ok', 'mode': 'los_many', 'observer_id': observer_id, 'front_edge': edge,
            'tray_provenance': provenance, 'observer_retained': observer_retained, 'observer_height': ah,
            'observer_corners_mm': corners, 'front_arc_mm': arc_rays,
            'geometry_complete': complete, 'targets': targets, 'ignored_no_height_units': ignored_units,
            'ignored_no_height_terrain': ignored_terrain, 'ignored_no_height': ignored, 'warnings': warnings,
            'reason': f'{visible} visible, {blocked} blocked.' if targets else 'No enemies with known Side are available.'}
