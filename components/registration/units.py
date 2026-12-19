"""One ID per army-list selection, or reusable types for generic catalogs."""

from collections import Counter
from copy import deepcopy
import json
from math import isfinite
from pathlib import Path


def _records(rows, key, name):
    if not isinstance(rows, list) or not rows:
        raise ValueError(f"{name} must be a non-empty list")
    records = {}
    for row in rows:
        if isinstance(row, str):
            row = {key: row}
        if not isinstance(row, dict):
            raise ValueError(f"Every {name} entry must be an object")
        value = row.get(key)
        if not isinstance(value, str) or not value.strip() or value != value.strip():
            raise ValueError(f"Every {name} entry needs a non-empty {key} without surrounding spaces")
        if value in records:
            raise ValueError(f"Duplicate {key}: {value}")
        if not isinstance(row.get("attributes", {}), dict):
            raise ValueError(f"attributes must be an object: {value}")
        records[value] = deepcopy(row)
    return records


def _list_metadata(payload, source):
    return {"source": str(source) if source is not None else None,
            "metadata": {key: deepcopy(value) for key, value in payload.items()
                         if key not in ("unit_types", "units", "lists")}}


def _source_position(entry):
    if isinstance(entry, dict):
        position = tuple(entry.get(key) for key in ("source_index", "page", "line"))
        if (all(type(n) is int for n in position)
                and position[0] >= 0 and position[1] > 0 and position[2] > 0):
            return position
    return None


def _source_list(payload, list_id=None):
    if list_id is not None and isinstance(payload.get("lists", {}).get(list_id), dict):
        metadata = payload["lists"][list_id].get("metadata", {})
    else:
        metadata = payload
    if not isinstance(metadata, dict) or "sources" not in metadata:
        return None
    sources = metadata["sources"]
    if not isinstance(sources, list):
        raise ValueError("sources in an imported catalog must be a list.")
    return sources


def _expand_side_records(records, list_id, *, source_count=None):
    """Restore global PDF order even when an old type grouped non-adjacent rows."""
    positioned, unpositioned = {}, []
    for record in records:
        originals = record.get("source_entries", [])
        if not isinstance(originals, list):
            raise ValueError(f"source_entries for {record['type_id']} must be a list.")
        has_count = "listed_count" in record
        count = record["listed_count"] if has_count else None
        if has_count and (type(count) is not int or count < 1):
            raise ValueError(f"Invalid listed_count={count!r} for {record['type_id']}.")
        if not originals:
            if has_count and count != 1:
                raise ValueError(f"Cannot expand {record['type_id']} with listed_count={count!r} "
                                 "without source_entries. Import the original PDF.")
            unpositioned.append(deepcopy(record))
            continue
        if has_count and count != len(originals):
            raise ValueError(f"listed_count={count} does not match {len(originals)} source_entries "
                             f"for {record['type_id']}.")
        fields = {key: value for key, value in record.items() if key != "source_entries"}
        for entry in originals:
            position = _source_position(entry)
            if position is None:
                raise ValueError(f"Invalid source_index, page or line for {record['type_id']}.")
            if source_count is not None and position[0] >= source_count:
                raise ValueError(f"Invalid PDF source_index {position[0]} for list {list_id}.")
            if position in positioned:
                raise ValueError(f"Duplicate source position {position} in list {list_id}.")
            positioned[position] = dict(deepcopy(fields), listed_count=1, source_entries=[deepcopy(entry)])
    expanded = [positioned[key] for key in sorted(positioned)] + unpositioned
    for index, record in enumerate(expanded, 1):
        record.setdefault("source_type_id", record["type_id"])
        record.update(type_id=f"{list_id}{index}", list_id=list_id, type_number=index)
        record.setdefault("attributes", {})["side"] = list_id
    return expanded


def _registration_entries(types, payload):
    """Flatten the saved PDF source positions while keeping the catalogue grouped."""
    entries = []
    for side in ("A", "B"):
        metadata = payload.get("lists", {}).get(side, {}).get("metadata", payload)
        sources = metadata.get("sources", ()) if isinstance(metadata, dict) else ()
        pdf_rows, type_rows = [], []
        for type_id, row in types.items():
            if row.get("list_id", "A") != side:
                continue
            positions = set()
            originals = row.get("source_entries", ())
            if isinstance(originals, list):
                for original in originals:
                    if (position := _source_position(original)) is not None:
                        positions.add(position)
            if not positions:
                type_rows.append((type_id, ""))
            for source, page, line in positions:
                origin = sources[source] if isinstance(sources, list) and source < len(sources) else None
                fingerprint = origin.get("sha256", "") if isinstance(origin, dict) else ""
                entry_id = f"{type_id}:{fingerprint}:{source}:{page}:{line}"
                pdf_rows.append(((source, page, line), type_id, entry_id))
        entries.extend((type_id, entry_id) for _, type_id, entry_id in sorted(pdf_rows))
        entries.extend(type_rows)
    return tuple(entries)


class UnitRoster:
    def __init__(self, payload, *, source=None):
        if not isinstance(payload, dict):
            raise ValueError("Unit file must contain a JSON object")
        list_metadata = payload.get("lists", {})
        if not isinstance(list_metadata, dict) or any(key not in ("A", "B") or not isinstance(value, dict)
                                                     for key, value in list_metadata.items()):
            raise ValueError("lists must map A/B to metadata objects")
        self.types = _records(payload.get("unit_types"), "type_id", "unit_types")
        for type_id, record in self.types.items():
            if record.get("list_id") not in (None, "A", "B"):
                raise ValueError(f"list_id for {type_id} must be A or B")
            if record.get("list_id") is None:
                record.pop("list_id", None)
            dimension = record.get("dimension")
            if dimension is not None:
                if not isinstance(dimension, dict) or not all(key in dimension for key in ("width_mm", "depth_mm")):
                    raise ValueError(f"dimension for {type_id} must contain width_mm and depth_mm")
                for key in ("width_mm", "depth_mm"):
                    value = dimension[key]
                    if isinstance(value, bool) or not isinstance(value, (int, float)) or not isfinite(value) or value <= 0:
                        raise ValueError(f"dimension.{key} for {type_id} must be finite and positive")
        self.payload = deepcopy(payload)
        # Instances are produced by registration, including for older files
        # that still happen to contain a predeclared units list.
        self.payload.pop("units", None)
        self.source = source
        self.registration_entries = _registration_entries(self.types, self.payload)
        self.units = {}
        self.bindings = {}
        self.counters = {}

    @classmethod
    def load(cls, path):
        path = Path(path).resolve()
        try:
            payload = json.loads(path.read_text(encoding="utf-8-sig"))
        except (UnicodeError, json.JSONDecodeError) as error:
            raise ValueError(f"Invalid unit JSON: {path}: {error}") from error
        return cls(payload, source=str(path))

    @classmethod
    def from_cli_catalog(cls, payload, *, source=None):
        """Prepare a fresh registration without retaining raw PDF type IDs."""
        roster = cls(payload, source=source)
        rows = list(roster.types.values())
        is_top_pdf = payload.get("format") == "mantic-companion-pdf-catalog-v1" and not payload.get("lists")
        if not is_top_pdf:
            has_nested_pdf = any(
                isinstance(entry.get("metadata"), dict)
                and entry["metadata"].get("format") == "mantic-companion-pdf-catalog-v1"
                for entry in roster.payload.get("lists", {}).values()
            )
            if any("list_id" in row for row in rows) or has_nested_pdf:
                return roster.normalized_for_registration()
            return roster

        sources = _source_list(payload)
        if sources is None:
            sources = []
        labels = []
        for row in rows:
            list_side = row.get("list_id")
            attr_side = row.get("attributes", {}).get("side")
            if list_side is not None and attr_side is not None and attr_side != list_side:
                raise ValueError(f"Conflicting list_id {list_side} and side {attr_side} for {row['type_id']}.")
            labels.append(list_side if list_side is not None else attr_side)
        if all(label in ("A", "B") for label in labels):
            groups = {side: [row for row, label in zip(rows, labels) if label == side]
                      for side in ("A", "B")}
        elif len(sources) <= 1 and all(label == labels[0] for label in labels):
            groups = {"A": rows}
        else:
            raise ValueError("Export the PDF catalog with --sides A B or import one PDF per side in the UI.")

        records, lists = [], {}
        seen_positions, seen_sources = set(), set()
        for side, group in groups.items():
            if not group:
                continue
            expanded = _expand_side_records(group, side, source_count=len(sources))
            originals = [entry for row in expanded for entry in row.get("source_entries", [])]
            for entry in originals:
                position = _source_position(entry)
                if position in seen_positions:
                    raise ValueError(f"Duplicate source position {position} across lists A and B.")
                seen_positions.add(position)
            indices = sorted({entry["source_index"] for entry in originals})
            if not indices and len(sources) == 1:
                indices = [0]
            for idx in indices:
                if idx in seen_sources:
                    raise ValueError(f"PDF source_index {idx} cannot be shared across lists A and B.")
                origin = sources[idx]
                if isinstance(origin, dict) and origin.get("side") not in (None, side) and all(label in ("A", "B") for label in labels):
                    raise ValueError(f"PDF source_index {idx} belongs to side {origin.get('side')}, not list {side}.")
                seen_sources.add(idx)
            local_indices = {old: new for new, old in enumerate(indices)}
            for entry in originals:
                entry["source_index"] = local_indices[entry["source_index"]]
            side_sources = [sources[i] for i in indices]
            metadata = {**payload, "sources": side_sources}
            if "summary" in payload:
                summary = {"unit_types": len(expanded), "units": len(expanded)}
                for key in ("points", "unit_strength"):
                    values = [row["attributes"].get(key) for row in expanded]
                    if all(type(value) is int for value in values):
                        summary[key] = sum(values)
                metadata["summary"] = summary
            lists[side] = _list_metadata(metadata, source)
            records.extend(expanded)
        return cls({"unit_types": records, "lists": lists}, source=source)

    def normalized_for_registration(self):
        """Validate the next unbound roster before clearing an active match."""
        if self.payload.get("format") == "mantic-companion-pdf-catalog-v1" and not self.payload.get("lists"):
            return UnitRoster.from_cli_catalog(self.payload, source=self.source)
        unlisted = [row for row in self.types.values() if "list_id" not in row]
        lists_meta = self.payload.get("lists", {})
        pdf_sides = [
            side for side in ("A", "B")
            if isinstance(lists_meta.get(side, {}).get("metadata"), dict)
            and lists_meta[side]["metadata"].get("format") == "mantic-companion-pdf-catalog-v1"
        ]
        legacy_pdf_side = None
        if unlisted and pdf_sides:
            missing_listed = [side for side in pdf_sides
                              if not any(row.get("list_id") == side for row in self.types.values())]
            if len(missing_listed) > 1:
                raise ValueError("Ambiguous legacy multi-army metadata. Re-import list A and list B.")
            if len(missing_listed) == 1:
                legacy_pdf_side = missing_listed[0]
        if legacy_pdf_side is not None:
            sources_side = _source_list(self.payload, legacy_pdf_side)
            unlisted_sides = set()
            for row in unlisted:
                raw_side = row.get("attributes", {}).get("side")
                if raw_side is not None:
                    if not isinstance(raw_side, str) or not raw_side.strip():
                        raise ValueError("Side labels in the imported catalog must be non-empty strings.")
                    unlisted_sides.add(raw_side.strip())
            other_side = "B" if legacy_pdf_side == "A" else "A"
            if (sources_side is not None and len(sources_side) > 1) or len(unlisted_sides) > 1 or other_side in unlisted_sides:
                raise ValueError(f"Ambiguous legacy multi-army metadata under list {legacy_pdf_side}. "
                                 "Re-import list A and list B.")
        records = [] if legacy_pdf_side is not None else list(unlisted)
        for side in ("A", "B"):
            group = [row for row in self.types.values() if row.get("list_id") == side]
            if side == legacy_pdf_side:
                group = unlisted + group
            if not group:
                continue
            side_sources = _source_list(self.payload, side)
            source_count = len(side_sources) if side_sources is not None else None
            records.extend(_expand_side_records(group, side, source_count=source_count))
        return UnitRoster({**self.payload, "unit_types": records}, source=self.source)

    @classmethod
    def from_snapshot(cls, payload):
        """Restore generated instance identities without allocating new numbers."""
        roster = cls(payload["roster"], source=payload.get("source"))
        # Early snapshots stored the entire predeclared catalog inside roster.
        predeclared = "units" not in payload and "units" in payload["roster"]
        units = payload["roster"]["units"] if predeclared else payload.get("units")
        roster.units = {} if isinstance(units, list) and not units else _records(units, "unit_id", "saved units")
        list_counts = Counter()
        for uid, unit in roster.units.items():
            type_id = unit.get("type_id")
            if type_id not in roster.types:
                raise ValueError(f"Unknown saved type for {uid}")
            unit.setdefault("attributes", {})
            is_list = "list_id" in roster.types[type_id]
            if is_list:
                list_counts[type_id] += 1
                if uid == type_id:
                    continue
            prefix = type_id + ("." if is_list else "")
            serial = uid.removeprefix(prefix) if uid.startswith(prefix) else ""
            if not serial.isdecimal() or int(serial) < 1:
                raise ValueError(f"Invalid saved unit ID: {uid}")
        for type_id, count in list_counts.items():
            if count > 1 and roster.units.get(type_id, {}).get("type_id") == type_id:
                raise ValueError(f"Duplicate or mixed saved unit IDs for {type_id}")
        rows = payload.get("bindings")
        if not isinstance(rows, list):
            raise ValueError("Saved bindings must be a list")
        for row in rows:
            if not isinstance(row, dict):
                raise ValueError("Invalid saved object binding")
            obj, uid = row.get("object_id"), row.get("unit_id")
            if (isinstance(obj, bool) or not isinstance(obj, int) or obj < 1 or obj in roster.bindings
                    or uid not in roster.units or uid in roster.bindings.values()):
                raise ValueError("Saved bindings contain invalid or duplicate identities")
            roster.bindings[obj] = uid
        if predeclared:
            roster.units = {uid: roster.units[uid] for uid in roster.bindings.values()}
        if set(roster.bindings.values()) != set(roster.units):
            raise ValueError("Each saved unit must have exactly one object binding")
        counters = payload.get("counters", {})
        if not isinstance(counters, dict) or any(key not in roster.types or isinstance(value, bool)
                or not isinstance(value, int) or value < 0 for key, value in counters.items()):
            raise ValueError("Invalid saved instance counters")
        roster.counters = dict(counters)
        return roster

    def _next(self, type_id):
        if type_id not in self.types:
            raise ValueError(f"Unknown type: {type_id}")
        number = self.counters.get(type_id, 0) + 1
        while f"{type_id}{number}" in self.units or f"{type_id}{number}" in self.types:
            number += 1
        return number, f"{type_id}{number}"

    def bind(self, object_id, type_id, *, source_entry_id=None):
        object_id = int(object_id)
        if type_id not in self.types:
            raise ValueError(f"Unknown type: {type_id}")
        if source_entry_id is not None and (type_id, source_entry_id) not in self.registration_entries:
            raise ValueError("This entry no longer matches the selected army list. Choose its card again.")
        if source_entry_id is None:
            entries = [entry for key, entry in self.registration_entries if key == type_id and entry]
            if len(entries) == 1:
                source_entry_id = entries[0]
        current = self.bindings.get(object_id)
        is_list = self.types[type_id].get("list_id") is not None
        if current is not None and self.units[current]["type_id"] == type_id and (not is_list or current == type_id):
            unit_id = current
        else:
            if is_list:
                if type_id in self.units:
                    owner = self.object_for(type_id)
                    if owner is None or self.units[type_id]["type_id"] != type_id:
                        raise ValueError(f"{type_id} is already in use. Choose another unit.")
                displaced = [obj for obj, uid in self.bindings.items()
                             if obj != object_id and (uid == type_id or self.units[uid]["type_id"] == type_id)]
                for old_obj in displaced:
                    self.unbind(old_obj)
                number, unit_id = 1, type_id
            else:
                number, unit_id = self._next(type_id)
            self.unbind(object_id)
            self.counters[type_id] = number
            self.units[unit_id] = {"unit_id": unit_id, "type_id": type_id, "attributes": {}}
            self.bindings[object_id] = unit_id
        if source_entry_id is not None:
            self.units[unit_id]["source_entry_id"] = source_entry_id
        return unit_id

    def unbind(self, object_id):
        unit_id = self.bindings.pop(object_id, None)
        if unit_id is not None:
            unit = self.units.pop(unit_id)
            type_id = unit["type_id"]
            if unit_id == type_id:
                self.counters[type_id] = 0
                return
            number = int(unit_id[len(type_id):].removeprefix("."))
            self.counters[type_id] = min(self.counters.get(type_id, 0), number - 1)

    def reset_bindings(self):
        self.bindings.clear()
        self.units.clear()
        self.counters.clear()

    def retain_bindings(self, previous, *, type_ids=None):
        """Keep generated IDs for types still available after catalog reload."""
        allowed = set(self.types) if type_ids is None else set(type_ids) & self.types.keys()
        self.counters = {key: value for key, value in previous.counters.items() if key in allowed}
        for object_id, unit_id in previous.bindings.items():
            unit = previous.units[unit_id]
            if unit["type_id"] in allowed:
                self.units[unit_id] = deepcopy(unit)
                entry = unit.get("source_entry_id")
                if entry and (unit["type_id"], entry) not in self.registration_entries:
                    self.units[unit_id].pop("source_entry_id")
                self.bindings[object_id] = unit_id

    def with_list(self, list_id, payload, *, source=None):
        """Return a validated replacement for one side, preserving the other side's bindings."""
        if list_id not in ("A", "B"):
            raise ValueError("Choose list A or B.")
        incoming = UnitRoster(payload, source=source)
        side_values = [record.get("attributes", {}).get("side") for record in incoming.types.values()
                       if record.get("attributes", {}).get("side") is not None]
        if any(not isinstance(side, str) or not side.strip() for side in side_values):
            raise ValueError("Side labels in the imported catalog must be non-empty strings.")
        sides = {side.strip() for side in side_values}
        lists = {record["list_id"] for record in incoming.types.values() if record.get("list_id")}
        incoming_lists = incoming.payload.get("lists", {})
        if len(sides) > 1 or len(lists) > 1 or len(incoming_lists) > 1:
            raise ValueError("Import one army per button. This JSON contains multiple sides; use a single-army catalog.")
        if len(incoming_lists) == 1 and "sources" not in incoming.payload:
            nested_side = next(iter(incoming_lists))
            nested_entry = incoming_lists[nested_side]
            nested_meta = nested_entry.get("metadata", {})
            if not isinstance(nested_meta, dict):
                raise ValueError("Invalid list metadata in imported catalog.")
            incoming_meta_payload = nested_meta
            incoming_meta_source = incoming.source or nested_entry.get("source")
        else:
            incoming_meta_payload = incoming.payload
            incoming_meta_source = incoming.source
        source_records = _source_list(incoming_meta_payload)
        if source_records is not None and len(source_records) > 1:
            raise ValueError("Import one army per button. This JSON contains multiple sides; use a single-army catalog.")
        source_count = len(source_records) if source_records is not None else None
        kept = {key: deepcopy(record) for key, record in self.types.items()
                if record.get("list_id", "A") != list_id}
        retained_unit_ids = {uid for uid, unit in self.units.items() if unit["type_id"] in kept}
        records = list(kept.values())
        for record in _expand_side_records(incoming.types.values(), list_id, source_count=source_count):
            type_id = record["type_id"]
            if type_id in retained_unit_ids:
                raise ValueError(f"List {list_id} would reuse unit ID {type_id}. "
                                 f"Unbind or reassign Mask {self.object_for(type_id)} first.")
            if type_id in kept:
                kept_side = kept[type_id].get("list_id", "A")
                raise ValueError(
                    f"List {list_id} would generate type ID {type_id}, already used by list {kept_side}. "
                    f"Use a catalog for list {kept_side} with a different ID for that type before importing list {list_id}."
                )
            records.append(record)
        metadata = deepcopy(self.payload.get("lists", {}))
        if kept and "A" not in metadata and any(row.get("list_id", "A") == "A" for row in kept.values()):
            metadata["A"] = _list_metadata(self.payload, self.source)
        metadata[list_id] = _list_metadata(incoming_meta_payload, incoming_meta_source)
        records.sort(key=lambda record: (record.get("list_id", "A"), record.get("type_number", 0)))
        roster = UnitRoster({"unit_types": records, "lists": metadata})
        roster.retain_bindings(self, type_ids=kept)
        return roster

    def object_for(self, unit_id):
        return next((key for key, value in self.bindings.items() if value == unit_id), None)

    def annotation(self, object_id):
        unit_id = self.bindings.get(object_id)
        if unit_id is None:
            raise ValueError(f"Mask {object_id} has no unit label")
        unit = self.units[unit_id]
        return {"unit_id": unit_id, "type_id": unit["type_id"], "unit": deepcopy(unit),
                "unit_type": deepcopy(self.types[unit["type_id"]])}

    def snapshot(self):
        return {"roster": deepcopy(self.payload), "source": self.source,
                "units": deepcopy(list(self.units.values())), "counters": dict(self.counters),
                "bindings": [{"object_id": key, "unit_id": value}
                             for key, value in self.bindings.items()]}
