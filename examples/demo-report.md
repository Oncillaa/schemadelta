# SchemaDelta report

**Result:** BREAKING

Potential compatibility changes only; not a migration generator, data audit, SQL equivalence checker or guarantee of compatibility.

## Summary

- breaking: 2
- info: 2
- review: 1

## Changes

```text
BREAKING column_removed "notes" / "body"
BREAKING index_changed "notes" / "title_idx"
REVIEW table_definition_changed "notes"
INFO column_added "notes" / "tags"
INFO table_added "folders"
```
