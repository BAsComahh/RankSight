"""Profile fields, validation and appendix descriptions for the Qt unit form."""
from collections.abc import Mapping
import math
import re


_COMBAT_STATS = (
    ("Sp", "speed_in"), ("Me", "melee"), ("Sh", "shooting"), ("De", "defence"),
    ("US", "unit_strength"), ("Att", "attacks"), ("Ne", "nerve"), ("Ht", "height"),
)


def combat_stats(values):
    rows = []
    for label, key in _COMBAT_STATS:
        value = values.get(key)
        text = "—" if value is None else f"{value:g}″" if key == "speed_in" else str(value)
        rows.append(dict(label=label, value=text))
    return rows


def catalog_rows(roster, catalog, values):
    def records(entries):
        return [entry for entry in entries if isinstance(entry, Mapping)] if isinstance(entries, (list, tuple)) else []

    originals = records(catalog.get("source_entries"))
    original = originals[0] if originals else {}
    list_id = catalog.get("list_id", "A")
    payload = roster.payload
    payload = payload.get("lists", {}).get(list_id, {}).get("metadata", payload)
    sources = payload.get("sources") or ()
    index = original.get("source_index", 0)
    source = sources[index] if isinstance(sources, (list, tuple)) and isinstance(index, int) and 0 <= index < len(sources) else {}
    source = source if isinstance(source, Mapping) else {}
    appendix = source.get("appendix", {})
    appendix = appendix if isinstance(appendix, Mapping) else {}

    def row(label, value):
        return ("", label, value, "readonly", None)

    def names(entries):
        return {entry["name"].casefold(): entry for entry in records(entries) if isinstance(entry.get("name"), str)}

    def descriptions(labels, entries):
        lookup = names(entries)
        details = []
        for label in labels:
            key = label.casefold()
            base = re.sub(r"\s*\([^()]*\)$", "", key)
            definition = lookup.get(key) or lookup.get(base + " (n)") or lookup.get(base, {})
            if description := definition.get("description"):
                details.append(f"{label} — {description}")
        return "\n\n".join(details)

    rows = []
    title = catalog.get("unit_name") or catalog.get("name")
    points = values.get("points")
    heading = f"{title}  ·  {points} pts" if title and points is not None else title
    profile = "\n".join(filter(None, (heading, catalog.get("classification"))))
    if profile:
        rows.append(row("Unit profile", profile))
    if any(key in values for _, key in _COMBAT_STATS):
        rows.append(("", "Combat stats", combat_stats(values), "stats", None))
    summary, rows = rows, []
    if traits := values.get("traits"):
        rows.append(row("Traits", ", ".join(map(str, traits)) if isinstance(traits, (list, tuple)) else str(traits)))
    weapons = [f"{weapon['name']} ({weapon['range_in']:g} in)" for weapon in records(values.get("weapons"))
               if weapon.get("name") and isinstance(weapon.get("range_in"), (int, float))]
    if weapons:
        rows.append(row("Weapons", "\n".join(weapons)))
    for kind, section, label in (("", "", "Options"), ("spell", "spells", "Spells"),
                                 ("artefact", "artefacts", "Artefacts")):
        entries = names(appendix.get(section, ()))
        options = []
        for option in records(values.get("options")):
            if option.get("kind", "") != kind or not option.get("label"):
                continue
            heading = option["label"]
            if option.get("points") is not None:
                heading = f"{heading} · {option['points']} pts"
            definition = entries.get(str(option.get("name", "")).casefold(), {})
            notes = [f"Range: {definition['range']}" if definition.get("range") else "",
                     definition.get("targets"), definition.get("description")]
            options.append("\n".join(filter(None, (heading, *notes))))
        if options:
            rows.append(row(label, "\n\n".join(options)))
    rules = values.get("special_rules")
    if isinstance(rules, (list, tuple)) and (descriptions_text := descriptions(
            (rule for rule in rules if isinstance(rule, str)), appendix.get("special_rules", ()))):
        rows.append(row("Special rule reference", descriptions_text))
    if orders := [order for order in records(appendix.get("command_orders"))
                  if {"name", "target", "description"} <= order.keys()]:
        rows.append(row("Army command orders", "\n\n".join(
            f"{order['name']} · {order['target']}\n{order['description']}" for order in orders)))
    for label, details in (("Other unit notes", catalog.get("unparsed_details")),
                           ("Army list notes", appendix.get("unparsed_lines"))):
        if isinstance(details, (list, tuple)) and details:
            rows.append(row(label, "\n".join(map(str, details))))
    return summary, rows


def _build_fields(rows):
    return [
        dict(
            key=key,
            label=label,
            kind=field_kind,
            value=(
                bool(value) if field_kind == "bool"
                else list(value) if field_kind == "stats"
                else (", ".join(value) if isinstance(value, (tuple, list)) else str(value or "")) if field_kind == "rules"
                else ("" if value is None else str(value))
            ),
            options=[opt[0] for opt in options] if options else [],
            optionLabels=[opt[1] for opt in options] if options else [],
        )
        for key, label, value, field_kind, options in rows
    ]


def profile_fields(state, uid):
    unit = state.units.units.get(uid)
    if unit is None:
        return None
    catalog = state.units.types[unit["type_id"]]
    values = {**catalog.get("attributes", {}), **unit["attributes"]}
    summary, reference = catalog_rows(state.units, catalog, values)
    return _build_fields(summary + [
        ("speed_in", "Speed (inches)", values.get("speed_in"), "number", None),
        ("height", "Rule height", values.get("height"), "number", None),
        ("side", "Side / army", values.get("side"), "side", None),
        ("unit_kind", "Unit kind", values.get("unit_kind"), "choice",
         [("", "Unknown / Unset"), ("ordinary", "Ordinary"),
          ("war_engine", "War Engine"), ("individual", "Individual")]),
        ("special_rules", "Special rules (comma separated)", values.get("special_rules"), "rules", None),
        ("engaged", "Currently engaged", values.get("engaged"), "bool", None),
        ("wavering", "Currently wavering", values.get("wavering"), "bool", None),
    ] + reference)


def parse_profile(rows):
    values = {}
    for row in rows:
        if row["kind"] in ("readonly", "stats"):
            continue
        value = row["value"]
        if row["kind"] == "number":
            value = None if str(value).strip() == "" else float(value)
            if value is not None and (not math.isfinite(value) or value < 0):
                raise ValueError("Enter finite, non-negative numbers, or leave unknown values empty.")
        elif row["kind"] == "rules":
            value = [part.strip() for part in str(value).split(",") if part.strip()]
        elif row["kind"] != "bool":
            value = str(value).strip() or None
        values[row["key"]] = value
    return values
