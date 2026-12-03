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

Reproduce the SQLite fixture from the repository root with:

```bash
python tests/fixtures/generate_minimal_qpod.py
```

Current synthetic fixture SHA-256 values:

| File | SHA-256 |
| --- | --- |
| `minimal_qpod.db` | `59d8d66536e58548b2e63a268ef57cf150f1b1375dadda1ba1265fe848ee0156` |
| `orca.out` | `5407902bab8bd94b510387db430f3fba3d35a250d362ee90bed141332aeed2c8` |
| `vasp_OUTCAR.txt` | `e28847104ae33f6423d7cd4b594f0dc95dd60a6581aa754645621bfd5021c307` |
| `adaq/records.json` | `18a4e2957fb4ac444fa41a08f28ee8955ecac2876afdd78ac3f0e7be269bad2a` |
| `jarvis_efg/records.json` | `2e508e874ac4392a7619f99ed3a5acd456d6568af8c3a4cab5bac1484de63a96` |

The four tracked PDF companions are development reference artifacts rather
than test data. Their provenance and release limitation are listed in
`docs/provenance_and_limitations.md`.
