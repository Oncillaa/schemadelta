import os
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from schemadelta.diff import compare, json_report, markdown_report
from schemadelta.snapshot import SchemaError, _connection, snapshot

PROJECT = Path(__file__).resolve().parents[1]


def codes(result):
    return {item["code"] for item in result["changes"]}


class SchemaTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.before = self.root / "before.db"
        self.after = self.root / "after.db"

    def db(self, path, sql):
        conn = sqlite3.connect(path)
        try:
            conn.executescript(sql)
        finally:
            conn.close()

    def compare_sql(self, before, after):
        self.db(self.before, before)
        self.db(self.after, after)
        return compare(snapshot(self.before), snapshot(self.after))

    def cli(self, *args):
        return subprocess.run([sys.executable, "-B", "-m", "schemadelta", *map(str, args)],
                              cwd=PROJECT, capture_output=True, text=True, check=False)

    def test_equal_schema_different_rows(self):
        result = self.compare_sql(
            "CREATE TABLE a(x TEXT); INSERT INTO a VALUES ('PRIVATE_ROW_ONE');",
            "CREATE TABLE a(x TEXT); INSERT INTO a VALUES ('PRIVATE_ROW_TWO');",
        )
        self.assertEqual(result["result"], "same")
        self.assertNotIn("PRIVATE_ROW", json_report(result))

    def test_tables_added_and_removed(self):
        result = self.compare_sql("CREATE TABLE a(x);", "CREATE TABLE b(x);")
        self.assertEqual(codes(result), {"table_added", "table_removed"})
        self.assertEqual(result["result"], "breaking")

    def test_added_nullable_column(self):
        result = self.compare_sql("CREATE TABLE a(x);", "CREATE TABLE a(x, label TEXT);")
        self.assertEqual(codes(result), {"column_added", "table_definition_changed"})
        self.assertEqual(result["result"], "review")

    def test_required_column_without_default(self):
        result = self.compare_sql("CREATE TABLE a(x);", "CREATE TABLE a(x, label TEXT NOT NULL);")
        self.assertEqual(result["result"], "breaking")
        self.assertIn("column_added", codes(result))

    def test_deleted_column(self):
        result = self.compare_sql("CREATE TABLE a(x, y);", "CREATE TABLE a(x);")
        self.assertEqual(result["result"], "breaking")
        self.assertIn("column_removed", codes(result))

    def test_type_and_notnull_flags(self):
        result = self.compare_sql("CREATE TABLE a(x INTEGER);", "CREATE TABLE a(x TEXT NOT NULL);")
        fields = {item["field"] for item in result["changes"] if item["code"] == "column_changed"}
        self.assertEqual(fields, {"type", "not_null_flag"})
        self.assertEqual(result["result"], "breaking")

    def test_default_values_and_check_sql_not_exposed(self):
        result = self.compare_sql(
            "CREATE TABLE a(x TEXT DEFAULT 'SECRET_ONE' CHECK(x != 'CHECK_ONE'));",
            "CREATE TABLE a(x TEXT DEFAULT 'SECRET_TWO' CHECK(x != 'CHECK_TWO'));",
        )
        self.assertEqual(result["result"], "review")
        self.assertIn("default", {item.get("field") for item in result["changes"]})
        for result_text in (json_report(result), markdown_report(result)):
            self.assertNotIn("SECRET_", result_text)
            self.assertNotIn("CHECK_", result_text)

    def test_html_report_matches_metadata_and_escapes_identifiers(self):
        self.db(self.before, "CREATE TABLE a(x TEXT DEFAULT 'DUMMY_LITERAL_ONE'); INSERT INTO a VALUES ('DUMMY_ROW_ONE');")
        self.db(self.after, 'CREATE TABLE "<script>alert(1)</script>" (x TEXT DEFAULT \'DUMMY_LITERAL_TWO\');')
        html = self.cli(self.before, self.after, "--format", "html")
        self.assertEqual(html.returncode, 1)
        self.assertIn("&lt;script&gt;alert(1)&lt;/script&gt;", html.stdout)
        self.assertNotIn("<script>", html.stdout)
        for marker in ("DUMMY_LITERAL_", "DUMMY_ROW_", str(self.before), str(self.after)):
            self.assertNotIn(marker, html.stdout)
        self.assertIn("default-src 'none'", html.stdout)
        self.assertIn("RESULT: BREAKING", html.stdout)
        self.assertIn("table removed", html.stdout)
        self.assertIn("table added", html.stdout)
        self.assertEqual(self.cli(self.before, self.after, "--format", "html", "--fail-on", "none").returncode, 0)

    def test_html_report_equal_schema_has_no_changes(self):
        self.db(self.before, "CREATE TABLE a(x); INSERT INTO a VALUES ('DUMMY_ROW_ONE');")
        self.db(self.after, "CREATE TABLE a(x); INSERT INTO a VALUES ('DUMMY_ROW_TWO');")
        html = self.cli(self.before, self.after, "--format", "html")
        self.assertEqual(html.returncode, 0)
        self.assertIn("No differences found", html.stdout)
        self.assertNotIn("DUMMY_ROW_", html.stdout)

    def test_removing_required_column_default_breaks_omitted_insert(self):
        old = "CREATE TABLE a(id INTEGER PRIMARY KEY, label TEXT NOT NULL DEFAULT 'x');"
        self.db(self.before, old)
        self.db(self.after, "CREATE TABLE a(id INTEGER PRIMARY KEY, label TEXT NOT NULL);")
        result = compare(snapshot(self.before), snapshot(self.after))
        self.assertIn({"level": "breaking", "code": "column_changed", "object": "a",
                       "member": "label", "field": "default"}, result["changes"])
        self.assertEqual(self.cli(self.before, self.after).returncode, 1)

    def test_required_column_null_default_is_breaking(self):
        self.db(self.before, "CREATE TABLE a(id INTEGER PRIMARY KEY);")
        for index, default in enumerate(("NULL", "((null))", "(/* comment */ NULL)")):
            with self.subTest(default=default):
                after = self.root / f"after-{index}.db"
                self.db(after, f"CREATE TABLE a(id INTEGER PRIMARY KEY, required TEXT NOT NULL DEFAULT {default});")
                result = compare(snapshot(self.before), snapshot(after))
                self.assertIn({"level": "breaking", "code": "column_added", "object": "a",
                               "member": "required"}, result["changes"])
                self.assertEqual(self.cli(self.before, after).returncode, 1)

    def test_changing_required_default_to_null_breaks_but_quoted_null_does_not(self):
        self.db(self.before, "CREATE TABLE a(id INTEGER PRIMARY KEY, label TEXT NOT NULL DEFAULT 'x');")
        for index, (default, expected) in enumerate((("((NULL))", "breaking"), ("'NULL'", "review"))):
            with self.subTest(default=default):
                after = self.root / f"after-{index}.db"
                self.db(after, f"CREATE TABLE a(id INTEGER PRIMARY KEY, label TEXT NOT NULL DEFAULT {default});")
                result = compare(snapshot(self.before), snapshot(after))
                self.assertEqual(result["result"], expected)
                self.assertEqual(sum(item["code"] == "column_changed" for item in result["changes"]), 1)

    def test_generated_column_without_default_is_not_mandatory_input(self):
        result = self.compare_sql("CREATE TABLE a(x);",
                                  "CREATE TABLE a(x,y INTEGER AS (x+1) VIRTUAL NOT NULL);")
        self.assertIn({"level": "review", "code": "column_added", "object": "a", "member": "y"},
                      result["changes"])

    def test_primary_key_order(self):
        result = self.compare_sql("CREATE TABLE a(x,y,PRIMARY KEY(x,y));",
                                  "CREATE TABLE a(x,y,PRIMARY KEY(y,x));")
        self.assertIn("primary_key_order", {item.get("field") for item in result["changes"]})
        self.assertEqual(result["result"], "breaking")

    def test_autoindex_name_not_matched_by_generated_ordinal(self):
        result = self.compare_sql("CREATE TABLE a(x UNIQUE, y UNIQUE);",
                                  "CREATE TABLE a(x,y, UNIQUE(y),UNIQUE(x));")
        self.assertEqual(codes(result), {"table_definition_changed"})

    def test_unique_added(self):
        result = self.compare_sql("CREATE TABLE a(x,y);", "CREATE TABLE a(x,y,UNIQUE(x,y));")
        self.assertIn("key_constraint_set_changed", codes(result))
        self.assertEqual(result["result"], "breaking")

    def test_expression_index_partial_changed(self):
        result = self.compare_sql(
            "CREATE TABLE a(x); CREATE INDEX i ON a(lower(x)) WHERE x IS NOT NULL;",
            "CREATE TABLE a(x); CREATE INDEX i ON a(upper(x)) WHERE x IS NOT NULL;",
        )
        self.assertEqual(codes(result), {"index_changed"})
        self.assertEqual(result["result"], "review")

    def test_added_regular_and_unique_indexes(self):
        result = self.compare_sql("CREATE TABLE a(x,y);",
                                  "CREATE TABLE a(x,y); CREATE INDEX i ON a(x); CREATE UNIQUE INDEX u ON a(y);")
        self.assertEqual(codes(result), {"index_added"})
        self.assertEqual(result["result"], "breaking")

    def test_foreign_key_actions(self):
        prefix = "CREATE TABLE a(x PRIMARY KEY); "
        result = self.compare_sql(prefix + "CREATE TABLE b(y REFERENCES a(x) ON DELETE RESTRICT);",
                                  prefix + "CREATE TABLE b(y REFERENCES a(x) ON DELETE CASCADE);")
        self.assertIn("foreign_key_set_changed", codes(result))
        self.assertEqual(result["result"], "breaking")

    def test_strict_and_without_rowid(self):
        result = self.compare_sql("CREATE TABLE a(x INTEGER PRIMARY KEY);",
                                  "CREATE TABLE a(x INTEGER PRIMARY KEY) STRICT, WITHOUT ROWID;")
        flags = {item["field"] for item in result["changes"] if item["code"] == "table_option_changed"}
        self.assertEqual(flags, {"strict", "without_rowid"})

    def test_generated_columns(self):
        result = self.compare_sql("CREATE TABLE a(x INTEGER,y INTEGER AS (x+1) VIRTUAL);",
                                  "CREATE TABLE a(x INTEGER,y INTEGER AS (x+1) STORED);")
        self.assertIn("kind", {item.get("field") for item in result["changes"]})
        self.assertEqual(result["result"], "breaking")

    def test_views_and_triggers_not_executed(self):
        prefix = "CREATE TABLE a(x); CREATE TABLE b(x); "
        result = self.compare_sql(
            prefix + "CREATE VIEW v AS SELECT x FROM b;"
            "CREATE TRIGGER t AFTER INSERT ON a BEGIN INSERT INTO b VALUES(111); END;",
            prefix + "CREATE VIEW v AS SELECT x+1 FROM b;"
            "CREATE TRIGGER t AFTER INSERT ON a BEGIN INSERT INTO b VALUES(222); END;",
        )
        self.assertEqual(codes(result), {"view_definition_changed", "trigger_definition_changed"})
        self.assertEqual(result["result"], "review")

    def test_invalid_view_is_metadata_only(self):
        result = self.compare_sql("CREATE TABLE a(x);", "CREATE TABLE a(x); CREATE VIEW v AS SELECT * FROM missing;")
        self.assertEqual(codes(result), {"view_added"})

    def test_authorizer_denies_data_queries_mutations_and_attach(self):
        self.db(self.before, "CREATE TABLE a(x); INSERT INTO a VALUES ('sample');")
        with _connection(self.before) as conn:
            for sql in ("SELECT x FROM a", "UPDATE a SET x=1", "DROP TABLE a",
                        "ATTACH DATABASE ':memory:' AS otherdb", "SELECT load_extension('example')",
                        "PRAGMA query_only=OFF", "PRAGMA integrity_check"):
                with self.subTest(sql=sql), self.assertRaises(sqlite3.DatabaseError):
                    conn.execute(sql)

    def test_quoted_identifier_and_unicode_and_markdown(self):
        sql = "CREATE TABLE \"a\"\"; x\n```雪\" (id INT);"
        result = self.compare_sql("CREATE TABLE a(x);", sql)
        markdown = markdown_report(result)
        self.assertEqual(sum(line.startswith("```") for line in markdown.splitlines()), 2)
        self.assertIn("\\n", markdown)
        self.assertIn("\\u96ea", markdown)

    def test_virtual_tables_rejected_if_module_available(self):
        try:
            self.db(self.before, "CREATE VIRTUAL TABLE demo USING fts5(x);")
        except sqlite3.OperationalError:
            self.skipTest("FTS5 not available")
        with self.assertRaisesRegex(SchemaError, "virtual"):
            snapshot(self.before)

    def test_sidecar_is_refused_and_not_changed(self):
        self.db(self.before, "CREATE TABLE a(x);")
        companion = Path(str(self.before) + "-wal")
        companion.write_bytes(b"fixture")
        with self.assertRaisesRegex(SchemaError, "sidecar"):
            snapshot(self.before)
        self.assertEqual(companion.read_bytes(), b"fixture")

    def test_non_database_and_nonexistent_are_errors(self):
        self.before.write_text("not DB", encoding="utf-8")
        with self.assertRaises(SchemaError):
            snapshot(self.before)
        with self.assertRaises(OSError):
            snapshot(self.after)
        self.assertFalse(self.after.exists())

    def test_db_filename_question_hash_and_space(self):
        name = "question?# space.db" if os.name != "nt" else "hash# space.db"
        path = self.root / name
        self.db(path, "CREATE TABLE a(x);")
        self.assertIn("a", snapshot(path)["tables"])

    def test_sqlite_symlink_refused(self):
        self.db(self.before, "CREATE TABLE a(x);")
        try:
            self.after.symlink_to(self.before)
        except (OSError, NotImplementedError):
            self.skipTest("symlinks unavailable")
        with self.assertRaises(SchemaError):
            snapshot(self.after)

    def test_limit_enforced(self):
        self.db(self.before, "CREATE TABLE a(x);")
        with patch("schemadelta.snapshot.MAX_ROWS", 1), self.assertRaises(SchemaError):
            snapshot(self.before)

    def test_reports_deterministic_and_file_unchanged(self):
        self.db(self.before, "CREATE TABLE a(x);")
        self.db(self.after, "CREATE TABLE a(x,y TEXT);")
        files = {path.name: path.read_bytes() for path in self.root.iterdir()}
        first = self.cli(self.before, self.after, "--format", "markdown")
        second = self.cli(self.before, self.after, "--format", "markdown")
        self.assertEqual(first.returncode, 0)
        self.assertEqual(first.stdout, second.stdout)
        self.assertEqual(files, {path.name: path.read_bytes() for path in self.root.iterdir()})

    def test_cli_exit_codes(self):
        self.db(self.before, "CREATE TABLE a(x);")
        self.db(self.after, "CREATE TABLE a(x,y);")
        self.assertEqual(self.cli(self.before, self.before).returncode, 0)
        self.assertEqual(self.cli(self.before, self.after).returncode, 0)
        self.assertEqual(self.cli(self.before, self.after, "--fail-on", "review").returncode, 1)
        self.assertEqual(self.cli(self.after, self.before).returncode, 1)
        self.assertEqual(self.cli(self.after, self.before, "--fail-on", "none").returncode, 0)
        self.assertEqual(self.cli(self.before, self.root / "absent").returncode, 2)


if __name__ == "__main__":
    unittest.main()
