"""Generate a sample report using only disposable synthetic databases."""

import sqlite3
import tempfile
from pathlib import Path

from schemadelta.diff import compare, markdown_report
from schemadelta.snapshot import snapshot

OLD = """
CREATE TABLE notes(id INTEGER PRIMARY KEY, title TEXT NOT NULL, body TEXT);
CREATE INDEX title_idx ON notes(title);
"""
NEW = """
CREATE TABLE notes(id INTEGER PRIMARY KEY, title TEXT NOT NULL, tags TEXT);
CREATE UNIQUE INDEX title_idx ON notes(title);
CREATE TABLE folders(id INTEGER PRIMARY KEY, name TEXT NOT NULL);
"""


def main():
    with tempfile.TemporaryDirectory(prefix="schemadelta-demo-") as temp:
        before, after = Path(temp) / "before.db", Path(temp) / "after.db"
        for path, statements in ((before, OLD), (after, NEW)):
            conn = sqlite3.connect(path)
            try:
                conn.executescript(statements)
            finally:
                conn.close()
        print(markdown_report(compare(snapshot(before), snapshot(after))), end="")


if __name__ == "__main__":
    main()
