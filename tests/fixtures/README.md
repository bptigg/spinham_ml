# Test fixture provenance

The files in this directory are purpose-built software test fixtures. They are
not retained production DFT output, records from the named open databases, or
evidence for scientific validation.

- `orca.out` and `vasp_OUTCAR.txt` are minimal, hand-authored snippets that
  exercise parser and unit-conversion branches. Names from those programs are
  used only to identify the text format under test.
- `minimal_qpod.db` is a hand-authored SQLite fixture with the small portion of
  the ASE database schema consumed by the QPOD ingestor.
- `adaq/records.json` and `jarvis_efg/records.json` are hand-authored records
  with synthetic IDs and values shaped like the corresponding adapter inputs.

All fixture values are synthetic and covered by this repository's
BSD-3-Clause licensing metadata. No proprietary, licensed, or downloaded DFT
output is redistributed here. Production parser validation remains blocked
until full versioned outputs and independently known expected tensors are
retained and reviewed.
