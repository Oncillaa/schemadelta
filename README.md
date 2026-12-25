![SchemaDelta — Oncilla Digital Archive, illustrative cover](docs/brand/cover.jpg)

**[Interactive sample report](https://oncillaa.github.io/schemadelta/index.html)** · **[Download release v1.0.0](https://github.com/Oncillaa/schemadelta/releases/tag/v1.0.0)** · [CI tests](https://github.com/Oncillaa/schemadelta/actions/workflows/test.yml)

# SchemaDelta

**See what changed between SQLite releases — without looking at the rows.**

A local command-line utility for comparing the schema metadata of two explicitly
selected, stable SQLite database files. It is designed for migration reviews,
desktop and local-first applications, and AI-assisted development workflows.

[Russian README](README.ru.md) · [Example report](examples/demo-report.md) · [MIT](LICENSE)

| Review area | Checks |
|---|---|
| Tables and columns | Additions, removals, type declarations, nullability flags, column order, PK order, generated-column kinds, default changes |
| Keys and indexes | Unique and primary-key index definitions, key columns/order/collations, partial and expression index definition changes |
| Foreign keys | References, composite columns, target columns and declared actions |
| Other changes | STRICT and WITHOUT ROWID, view/trigger definition changes, conservative SQL-definition fingerprints |

No database writes, external services, runtime packages or generated migration SQL.
The report displays object names and change categories, not row values, raw
SQL definitions, literal defaults, hashes or absolute file paths.

## Visual review

![SchemaDelta reporting changes from two real disposable SQLite snapshots](docs/screenshot.png)

[Mobile screenshot](docs/screenshot-mobile.png) · [Download the standalone HTML demo](docs/demo-report.html)

Severity filters, the summary counters and change records reflect the actual computed comparison. The screenshot is generated from the included synthetic SQLite demo; no user records or raw SQL are embedded. The self-contained HTML works offline, has no external assets, and does not reopen either database. Identifiers remain visible and may be sensitive, so review before sharing.

## Quick start

Requirements: Python 3.11+ with SQLite 3.37+ (`python -c "import sqlite3; print(sqlite3.sqlite_version)"`).

Run the included disposable demo from the checkout; no setup:

```sh
python -m examples.demo
python -m examples.demo --format html > demo-report.html
```
Open `demo-report.html` in a browser. The HTML report uses the same comparison and severity gate as the command line; the synthetic demo does not gate its exit status.

Compare your own **closed, checkpointed offline snapshots**, not live DBs:

```sh
python -m schemadelta before.db after.db --format markdown
python -m schemadelta before.db after.db --fail-on review
python -m schemadelta before.db after.db --format json > schema-report.json
python -m schemadelta before.db after.db --format html --fail-on none > schema-report.html
```

`python -m pip install .` optionally installs the `schemadelta` command.

### CI gate

The default process exit code is 1 for a potentially breaking difference,
0 otherwise. `--fail-on review` also fails on review warnings.
`--fail-on change` fails on any reported change; `--fail-on none` makes comparison
report-only. Input errors always return 2.

| Level | Examples |
|---|---|
| `breaking` | Removed column, changed type declaration, tightened NOT NULL, required ordinary column with absent/literal NULL default, removed usable default from a NOT NULL column, new uniqueness or foreign-key requirement |
| `review` | Changed definition fingerprint, changed default, view/trigger changes, non-unique index removal, relaxed constraints |
| `info` | Added table, optional ordinary column, non-unique index addition |
| `same` | No difference was detected by these checks |

A table's exact SQL definition fingerprint can change for whitespace alone or
alongside a specific structural change. That is deliberately a separate review
warning. Renames are shown as additions and removals; no guessed rename logic.
Literal NULL defaults (including parentheses/comments) are recognized without
evaluating expressions. Other default expressions may also return NULL and
require review.

## Read-only scope

- Both files must be ordinary SQLite version 3 files on a local filesystem.
  Each is opened via an escaped SQLite URI with `mode=ro&immutable=1`. The latter
  avoids SQLite creating sidecar files; it requires stable snapshots and
  disables change detection/locking inside SQLite.
- Close and checkpoint the database using your normal workflow before copying
  it for comparison. SchemaDelta refuses accompanying WAL, journal or shared
  memory files, symbolic-link database files, virtual tables and shadow tables.
  It does not repair or checkpoint originals.
- `query_only=ON`, `trusted_schema=OFF` and an authorizer restrict queries to
  the main schema catalog and approved metadata PRAGMAs. It never issues a
  user-table query, DDL, ATTACH, extension load or view/trigger execution.
  Metadata collection is bounded; malformed or unsupported inputs fail closed.
- Do not use this as a sandbox for malicious databases: use up-to-date SQLite
  and your own trusted offline snapshots. File stat checks detect ordinary
  concurrent changes but cannot guarantee consistency against concurrent writers.
- No migration, row integrity, data compatibility or SQL equivalence guarantee.
  CHECK expressions, generated expressions, deferrability and collations
  embedded in column DDL are not semantically parsed. Exact definition changes
  are conservatively flagged. Object identifiers can themselves contain sensitive
  information; review any report before sharing.

## Why this project?

SQLite remains a widely used developer database; it ranked second in the
[2026 Stack Overflow technology survey](https://survey.stackoverflow.co/2026/technology).
A pre-release metadata comparison helps catch unintended schema changes without
passing production records into code review. See the primary SQLite
[metadata PRAGMAs](https://www.sqlite.org/pragma.html),
[URI filename documentation](https://www.sqlite.org/uri.html), and
[security guidance](https://www.sqlite.org/security.html) for the underlying model.
SchemaDelta is an independent utility, not affiliated with SQLite.

## Tests

`python -m unittest discover -s tests -v`

Tests create only disposable synthetic databases. There are no production data fixtures.
