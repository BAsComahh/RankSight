# Mini-rulebook geometry prototype

`validate_scene`, `measure_distance`, `line_of_sight`, `line_of_sight_many`, and `reachable_poses`
accept plain scene dictionaries. The core planar geometry uses the Python
standard library. The movement module imports NumPy to pack compact `SpanBatch`
results. Queries load no model, UI or GPU backend. Distances use millimetres
internally and 25.4 mm/inch.
The screen plane is x-right/y-down. `heading_deg` describes the outward normal
of the declared front edge, clockwise from screen-right. Corners retain their
cyclic order and original front-edge index after a rotation.

Queries include `tray_provenance` keyed by unit ID, even when unavailable.
Distance includes only its endpoints. Both LOS modes and Move include the whole
scene. Each entry carries a nonempty `tray_source` string or null (including
legacy `accepted`) and a boolean or null `needs_review`. Missing fields stay
unknown. Only explicit true flags contribute to the combined review warning.

The frontend keeps original-video pixel anchors for trays, terrain and facing.
`RuleState.scene(..., source_to_plane=...)` projects those anchors into one
current millimetre plane before calling these queries. Pixel distance is never
used as physical distance; calibration versions remain attached to observations.

```powershell
python tools/query_rules.py scene.json --mode distance --units A1 B1
python tools/query_rules.py scene.json --mode los --units A1 B1 --output los.json
python tools/query_rules.py scene.json --mode movement --units A1 --order double
```

The JSON scene has `ruleset: "kow4-mini"`, positive `board_size_mm: [width,
depth]`, `units`, and `terrain`. Units carry `unit_id`, four cyclic rectangular
`corners_mm`, `front_edge` (0..3 or null), `height`, `speed_in`, `side`,
`unit_kind` (`ordinary`, `war_engine`, `individual`, or null), `special_rules`,
and `state: {engaged, wavering}`. Missing numeric facts become null. Missing
state flags remain unknown in the validated scene. The Move preview alone
assumes missing Engaged and Wavering are false and a missing kind is ordinary,
with a warning for each assumption. Terrain carries
`terrain_id`, a simple `polygon_mm`, `kind` (`blocking`, `difficult`,
`obstacle`, `hill`, `decorative`), and `height`. Obstacle height defaults to 1
when missing or null, and explicit values other than 1 are invalid. Heights are agreed game height
levels, not physical millimetres. Metadata, including `snapshot`, warnings and
facing provenance, is preserved; scene validation never recovers IDs.

Distances are exact base-to-base polygon geometry, including zero for touching
or overlapping bases. LOS requires known base and effective heights for both
endpoints. Missing heights return `unavailable` with the affected unit IDs.
LOS clips the target against the front edge and two
45-degree rays from its front corners. A partly intersecting target qualifies;
LOS then searches from the observer front edge to all target base edges.
Blockers matter when at least as tall as both effective endpoint heights.
Unit height gains its hill height when its centre lies on the hill; Leaper
adds one to the observer only. Multiple overlapping hills have unknown
effective height rather than an invented stacking convention. Terrain is
ignored for the particular rays originating/ending in its footprint, as on
mini-book p25. Unknown heights obstruct candidate rays conservatively.
One clear sampled ray proves a witness under the registered scene; failure
returns `uncertain`. Only an analytically disjoint front arc yields `blocked`.
Tangency is treated conservatively as a LOS obstruction. This is LOS only,
not cover, ranged-attack permission, or charge eligibility.

## Movement preview

`reachable_poses(scene, unit_id, order='advance', angle_step_deg=7.5, distance_steps=None, *, front_edge=None, cancel=None, station_step_mm=None, min_angle_step_deg=3.75, discontinuity_distance_mm=25.4, frontier_cell_mm=25.4, frontier_heading_bin_deg=15.0, frontier_rounds=1, max_second_stations=None, max_rays=None, refine_second_pivot=True, compact=False)`
uses a temporary front edge (0–3), falling back to the registered edge when omitted.
Cancellation returns `None`. Results include the chosen edge, retained IDs and scene
completeness even for unavailable orders.

Each `spans` entry describes one continuous interval of legal landing distances.
A moving separating-axis test limits straight travel against enemies, unknown
sides and blocking terrain. Friendly overlap excludes landings only. Contact is
allowed. The hull of the two endpoint rectangles describes that interval's
footprint. Neither gaps between intervals nor rotational sweeps are filled.
The starting pose may be noisy. An overlap warning names the conflict and Halt
has no certified landing there. A pivot that ends clear can still succeed.

Advance allows two turns of up to 90° and one Speed of total translation.
Double allows one turn and twice Speed. Back and either Sidestep allow one
turn and half Speed, relative to the new heading. Pivot stations include
both ends, interior overlap events and evenly spaced subdivisions at most
12.7 mm apart by default, including stations inside friendly overlap. Explicit
`distance_steps` (1–20) uses at least six divisions and excludes `station_step_mm`.
The base grid includes straight travel and both 90° limits. Change Facing also
includes all cardinal turns and reuses the zero sample at 360°. After the base
scan, changes in clearance, blocker, legal interval topology, terrain piece,
entry or exit axis, or contact order trigger bisection down to 3.75°. So do
jumps above 25.4 mm in the travel limit, either endpoint of any legal
interval or a terrain contact within travel range. Each sweep triangulates
all terrain once. Passable pieces affect sampling only. Illegal pivot
endpoints inform subdivision and cannot become path witnesses. Disable `refine_second_pivot` to keep
the base resolution for second turns.

Advance considers consecutive and terminal pivots. Only exactly equal normalized
poses compete on remaining distance. Half-open 25.4 mm × 25.4 mm × 15° cells
schedule one station per cell per round. The heading bin width must be between
0.25° and 360° inclusive and divide 360° evenly. Each bin includes its lower
edge and excludes its upper edge. Within a cell, origin, terminal and
boundary stations take priority, then greater remaining distance. The default
is one round. Set `frontier_rounds=None` to exhaust the queues. Optional
`max_second_stations` and `max_rays` limit counts without a time cutoff.
`pivot2_raw_candidates` (alias `pivot2_candidates`) counts all candidates.
Subtract `pivot2_exact_duplicates` and `pivot2_selected` to get `pivot2_pruned`
(alias `pruned_pivot2_stations`). A partially cast station counts as selected.
`truncated` means a ray was refused or a unique station was skipped. Even an
exhaustive pass over this grid can miss a narrow gap.
Only real pivot endpoints and final landings must clear every obstacle.
The order constraints and sampled stations make this an estimate.
Unexplored paths may exist.

`path_prefix`, `travel_dir`, `s_mm` and `e_mm` reconstruct any landing on the
span. `max_reach_mm` measures cumulative translation along the longest sampled
legal path. The legacy `poses` list samples at most 400 witnesses. Use `spans`
for all sampled intervals and `stats` for ray and pruning counts.

The default result uses JSON-compatible dictionaries. Live uses `compact=True`
and receives an immutable `SpanBatch`. Its contiguous arrays use read-only bytes
backing. Split `hull_points` by `hull_counts` for individual convex polygons.
Call `spans.path_prefix(i)` to reconstruct one path from a shared pre-turn
prefix and the signed final pivot. An unavailable order has zero spans.
See [the design and controlled comparisons](../../项目思路.md#live-move-stage2).

Other units with Yielding are listed in a warning. Ordinary collision checks
remain in force and can underestimate reach.

Engaged permits only Halt here. Wavering permits Halt, Change Facing and Back.
Only translations require positive Speed. Individuals use the selected facing,
with a reminder about free pre-order turning. Fly ignores traversal but must
land clear of units and blocking terrain. Its intermediate pivots conservatively
require clearance too. Double treats obstacles and difficult terrain as blocking.
Pathfinder exempts only the latter. War Engines cannot Double and always treat
obstacles as blocking. Other special rules, including Leaper for movement,
trigger warnings. Charge and combat resolution remain outside scope.

Sources: supplied *Kings of War IV Mini Rulebook*, printed pp10–12 (arc,
height, LOS, distance), pp14–15 (orders/interpenetration), p19 (Engaged),
pp24–25 (terrain/hills), p33 (Wavering), p35 (War Engines/Individuals), and
pp37–38 (Fly, Pathfinder, Leaper). The front-facing LOS interpretation also
agrees with [Mantic's fourth-edition ranged-phase article](https://www.manticgames.com/news/kings-of-war-4th-edition-the-ranged-phase/).
This implements that mini-book subset; it is not verified against every
current FAQ or the complete fourth-edition rulebook. Supplied scene warnings
must travel with results: omitted trays, unregistered objects, stale positions,
estimated front direction and 180-degree facing ambiguity remain limitations
of the observation. No accuracy result is claimed.
