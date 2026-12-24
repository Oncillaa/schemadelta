"""Structural and conservative text-fingerprint schema differences."""

from __future__ import annotations

import json
from collections import Counter

SEVERITY = {"info": 1, "review": 2, "breaking": 3}
SCOPE = (
    "Potential compatibility changes only; not a migration generator, data audit, "
    "SQL equivalence checker or guarantee of compatibility."
)


def compare(old: dict, new: dict) -> dict:
    changes = []

    def add(level, code, table, obj=None, field=None):
        # No raw SQL, expression/default values, user rows or absolute file paths.
        item = {"level": level, "code": code, "object": table}
        if obj is not None:
            item["member"] = obj
        if field is not None:
            item["field"] = field
        changes.append(item)

    left_tables, right_tables = old["tables"], new["tables"]
    for table in sorted(left_tables.keys() - right_tables.keys()):
        add("breaking", "table_removed", table)
    for table in sorted(right_tables.keys() - left_tables.keys()):
        add("info", "table_added", table)
    for table in sorted(left_tables.keys() & right_tables.keys()):
        left, right = left_tables[table], right_tables[table]
        for flag in ("strict", "without_rowid"):
            if left[flag] != right[flag]:
                add("breaking" if right[flag] else "review", "table_option_changed", table, field=flag)
        if left["definition"] != right["definition"]:
            add("review", "table_definition_changed", table)

        lcols, rcols = left["columns"], right["columns"]
        for col in sorted(lcols.keys() - rcols.keys()):
            add("breaking", "column_removed", table, col)
        for col in sorted(rcols.keys() - lcols.keys()):
            item = rcols[col]
            if item["primary_key_order"] or (
                item["kind"] == 0 and item["not_null_flag"] and item["default_nullish"]
            ):
                level = "breaking"
            elif item["kind"] or item["default"] is not None:
                level = "review"
            else:
                level = "info"
            add(level, "column_added", table, col)
        for col in sorted(lcols.keys() & rcols.keys()):
            before, after = lcols[col], rcols[col]
            for field in sorted(before):
                if field == "default_nullish" or before[field] == after[field]:
                    continue
                if field in {"type", "primary_key_order", "kind"}:
                    level = "breaking"
                elif field == "not_null_flag":
                    level = "breaking" if after[field] else "review"
                elif (
                    field == "default" and after["kind"] == 0 and after["not_null_flag"]
                    and not before["default_nullish"] and after["default_nullish"]
                ):
                    # Previously omitted values could be supplied by a default;
                    # absence/literal NULL now violates ordinary NOT NULL columns.
                    level = "breaking"
                else:
                    level = "review"
                add(level, "column_changed", table, col, field)

        lidx, ridx = left["indexes"], right["indexes"]
        for index in sorted(lidx.keys() - ridx.keys()):
            add("review", "index_removed", table, index)
        for index in sorted(ridx.keys() - lidx.keys()):
            add("breaking" if ridx[index]["unique"] else "info", "index_added", table, index)
        for index in sorted(lidx.keys() & ridx.keys()):
            if lidx[index] != ridx[index]:
                # A changed unique index may alter the accepted data set.
                add("breaking" if ridx[index]["unique"] else "review", "index_changed", table, index)

        for field, code in (("autoindexes", "key_constraint_set"), ("foreign_keys", "foreign_key_set")):
            before, after = left[field], right[field]
            if before != after:
                # A newly imposed constraint can reject formerly accepted writes.
                added = Counter(map(_canonical, after)) - Counter(map(_canonical, before))
                add("breaking" if added else "review", code + "_changed", table)

    for category in ("views", "triggers"):
        kind = category[:-1]
        left, right = old[category], new[category]
        for name in sorted(left.keys() - right.keys()):
            add("breaking" if kind == "view" else "review", kind + "_removed", name)
        for name in sorted(right.keys() - left.keys()):
            add("review", kind + "_added", name)
        for name in sorted(left.keys() & right.keys()):
            if left[name] != right[name]:
                add("review", kind + "_definition_changed", name)

    changes.sort(key=lambda item: (-SEVERITY[item["level"]], item["code"], item["object"],
                                   item.get("member", ""), item.get("field", "")))
    return {
        "schema": 1,
        "result": changes[0]["level"] if changes else "same",
        "summary": {
            level: sum(item["level"] == level for item in changes)
            for level in sorted(SEVERITY)
        },
        "changes": changes,
        "scope": SCOPE,
    }


def _canonical(item: dict) -> str:
    return json.dumps(item, ensure_ascii=True, sort_keys=True)


def json_report(result: dict) -> str:
    return json.dumps(result, ensure_ascii=True, indent=2, sort_keys=True) + "\n"


def markdown_report(result: dict) -> str:
    lines = ["# SchemaDelta report", "", f"**Result:** {result['result'].upper()}", "", SCOPE, "",
             "## Summary", ""]
    lines += [f"- {level}: {number}" for level, number in result["summary"].items()]
    lines += ["", "## Changes", ""]
    if not result["changes"]:
        lines += ["No differences found."]
    else:
        # Fixed prefixes and JSON escaping keep names in literal text even
        # when schema identifiers contain Markdown, newline or control syntax.
        lines += ["```text"]
        for item in result["changes"]:
            labels = " / ".join(json.dumps(item[field], ensure_ascii=True)
                                for field in ("object", "member", "field") if field in item)
            lines.append(f"{item['level'].upper()} {item['code']} {labels}")
        lines += ["```"]
    return "\n".join(lines) + "\n"
