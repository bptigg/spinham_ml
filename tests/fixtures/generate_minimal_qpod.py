"""Regenerate the purpose-built QPOD adapter SQLite fixture."""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path


def main() -> None:
    path = Path(__file__).with_name("minimal_qpod.db")
    path.unlink(missing_ok=True)
    with sqlite3.connect(path) as connection:
        connection.execute(
            """
            CREATE TABLE systems (
                id INTEGER PRIMARY KEY,
                unique_id TEXT,
                numbers TEXT,
                positions TEXT,
                cell TEXT,
                pbc INTEGER,
                key_value_pairs TEXT,
                data TEXT
            )
            """
        )
        connection.execute(
            "INSERT INTO systems VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (
                1,
                "qpod-hbn-vb-001",
                json.dumps([5, 7], separators=(",", ":")),
                json.dumps(
                    [[0.0, 0.0, 0.0], [1.45, 0.0, 0.0]],
                    separators=(",", ":"),
                ),
                json.dumps(
                    [[12.0, 0.0, 0.0], [0.0, 12.0, 0.0], [0.0, 0.0, 20.0]],
                    separators=(",", ":"),
                ),
                1,
                json.dumps(
                    {
                        "source_id": "qpod-hbn-vb-001",
                        "structure_id": "hbn/vb/001",
                        "fidelity": "low",
                        "charge": 0,
                        "spin_multiplicity": 2,
                        "hyperfine_unit": "MHz",
                    },
                    separators=(",", ":"),
                ),
                json.dumps(
                    {
                        "labels": {
                            "hyperfine_principal_values": [
                                [10.0, 10.0, 15.0],
                                None,
                            ],
                            "zfs": [
                                [0.0, 0.0, 0.0],
                                [0.0, 0.0, 0.0],
                                [0.0, 0.0, 0.0],
                            ],
                        },
                        "method": "GPAW/PBE",
                        "zfs_unit": "MHz",
                        "hyperfine_convention": (
                            "source_physical_principal_values"
                        ),
                    },
                    separators=(",", ":"),
                ),
            ),
        )


if __name__ == "__main__":
    main()
