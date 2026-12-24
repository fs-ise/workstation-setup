---
name: bibliographic-records
description: 'Use this skill when the user wants to load, convert, combine, or export bibliographic records with the bibliography-io Python package, for example converting RIS to BibTeX, combining search exports, or writing references to CSV or Excel. Supported formats include BibTeX, RIS, EndNote, NBIB, Web of Science, CSV, Excel, JSON, XML, and CFF. Do not use it to format citations in a document, to look up or complete metadata, or to remove duplicates.'
license: MIT
compatibility: 'Requires Python 3.10 or later and bibliography-io 0.6.0 or later. Runs through uv.'
---

# Bibliographic records with bibliography-io

Load, convert, combine, and export bibliographic records with [bibliography-io](https://colrev-environment.github.io/bibliography-io/).
The package has no command-line interface, so write a short Python script.

## 1. Run bibliography-io

Run scripts with `uv`, so nothing is installed into the user's environment:

```sh
uv run --no-project --with 'bibliography-io>=0.6.0' python - <<'PY'
from bibliography_io import load, write

records = load("references.ris")
write(records, path="references.bib")
PY
```

Some formats need an extra:

| Format | Package spec |
| --- | --- |
| Excel (`.xlsx`, `.xls`) | `bibliography-io[excel]` |
| Citation File Format (`.cff`) | `bibliography-io[cff]` |
| Markdown reference lists | `bibliography-io[markdown]`, plus a running GROBID service |

If the project already depends on bibliography-io, use the project's environment instead.

## 2. Choose the interface

| Task | Functions |
| --- | --- |
| Read exported or downloaded files, such as search results | `load(path, format=...)` |
| Read and save the curated BibTeX file of a review project | `load_primary(path)`, `write_primary(records, path=...)`, `update(path, records)` |
| Convert or export, for example to RIS, CSV, Excel, or EndNote | `write(records, path=...)` |
| Count the records in a file | `get_nr_records(path)` |

- All functions use records as a dictionary keyed by record ID.
  Each record has an `ID`, an `ENTRYTYPE`, and string fields.
- `write()` infers the format from the file suffix.
  Pass `format=...` when the suffix is ambiguous.
- RIS exports with a `.txt` suffix need `load(path, format="ris")`.
  Otherwise, `.txt` is read as EndNote tagged text.
- Use `load()` for conversion between formats.
  `load_raw()` returns the source tags, such as `TI` and `AU`, which other formats cannot use.
- Some formats are load-only: `.enw`, `.txt`, `.ciw`, `.tsv`, `.xml`, `.rdf`, `.cff`, and `.xls`.

## 3. Combine files

Record IDs must be unique.
`load()` assigns sequential IDs, such as `000001`, so IDs from different files can collide.
Dictionary unpacking keeps only the last record with each ID, so check for collisions first:

```python
from bibliography_io import load, write_primary

a = load("source_a.ris")
b = load("source_b.csv")
collisions = a.keys() & b.keys()
if collisions:
    b = {f"b_{record_id}": {**record, "ID": f"b_{record_id}"} for record_id, record in b.items()}
records = {**a, **b}
write_primary(records, path="records.bib")
```

Tell the user how you renamed the IDs.

## 4. Rules

- Write to a new file.
  Do not overwrite input files unless the user asks for it.
- `fix_bib_file()` changes the file in place without a backup.
  Ask the user before you use it, and run it on a copy.
- Compare the number of records in the input and output files, and report the counts.
- `write()` warns when a field does not exist in the target format and skips it.
  Report the skipped fields to the user.
- Records loaded with `load()` do not round-trip exactly.
  Only records written with `write_primary()` or `update()` and read with `load_primary()` round-trip.
- bibliography-io does not complete metadata or remove duplicates.
  For those tasks, tell the user to use a dedicated tool, such as [CoLRev](https://github.com/CoLRev-Environment/colrev) or [BibDedupe](https://github.com/CoLRev-Environment/bib-dedupe).

## References

- [bibliography-io documentation](https://colrev-environment.github.io/bibliography-io/)
- [bibliography-io API reference](https://colrev-environment.github.io/bibliography-io/api.html)
- [bibliography-io on PyPI](https://pypi.org/project/bibliography-io/)
