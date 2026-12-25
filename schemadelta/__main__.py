"""CLI for comparing two explicit local SQLite database files."""

import argparse
import sqlite3
import sys
from pathlib import Path

from . import __version__
from .diff import SEVERITY, compare, json_report, markdown_report
from .snapshot import SchemaError, snapshot
from .report_html import html_report

GATE = {"change": 1, "review": 2, "breaking": 3, "none": 4}


def main(argv=None):
    parser = argparse.ArgumentParser(
        prog="schemadelta",
        description="Compare two stable SQLite snapshots using only schema metadata.",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    parser.add_argument("before", type=Path)
    parser.add_argument("after", type=Path)
    parser.add_argument("--format", choices=("json", "markdown", "html"), default="json")
    parser.add_argument("--fail-on", choices=tuple(GATE), default="breaking",
                        help="report severity that returns exit 1 (default: breaking)")
    options = parser.parse_args(argv)
    try:
        result = compare(snapshot(options.before), snapshot(options.after))
    except (OSError, sqlite3.Error, SchemaError, ValueError, KeyError, TypeError, RuntimeError) as error:
        # Avoid echoing raw SQLite error messages (which can include DDL literals).
        reason = str(error) if isinstance(error, SchemaError) else "unable to read/parse SQLite metadata"
        print(f"schemadelta: {reason}", file=sys.stderr)
        return 2
    sys.stdout.write({"markdown": markdown_report, "json": json_report, "html": html_report}[options.format](result))
    return int(SEVERITY.get(result["result"], 0) >= GATE[options.fail_on])


if __name__ == "__main__":
    raise SystemExit(main())
