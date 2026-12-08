# External Dependency Check and Bootstrap Utility for `spinham_ml`

> **Tier M implementation specification: offline-safe tooling.** Target script:
> [`scripts/bootstrap_dependencies.py`](../scripts/bootstrap_dependencies.py).
> Protocol alignment: `DFT-PROTOCOL-DECISION-v0.3`.
>
> This is a conversion of the supplied PDF specification. Its operational
> boundary is normative for the bootstrap implementation: library runtime code
> and pytest suites must not download packages, scrape networks, or implicitly
> load ambient environment modules.

## 1. Objectives and architectural boundary

Create a self-contained, standard-library-first Python 3.10+ script that
inspects Python, DFT, pseudopotential, and spin-dynamics dependencies. The
script must remain separate from the `spinham_ml` runtime import graph.

- Default to read-only auditing with `--check`.
- Require explicit `--install` opt-in before changing the selected environment.
- Use only approved open-source package and data installation paths.
- Never auto-install ORCA, VASP, Quantum ESPRESSO, QE-GIPAW, MPI, or compilers.
- Keep probe and installation logic testable with mocked subprocess and
  filesystem operations.
- Emit a machine-readable JSON report on request.
- Emit a **non-production** backend-profile draft on request.

## 2. Dependency classification

| Component | Category | Detection | Bootstrap action or guidance |
| --- | --- | --- | --- |
| Core and ML extras: `numpy`, `h5py`, `PyYAML`, `torch`, `e3nn`, `torch_geometric`, `ase`, `pymatgen` | Auto-installable Python | `importlib.metadata.version`, then `importlib.util.find_spec` | With `--install`, install only the requested group. Mention CPU/CUDA wheel compatibility for PyTorch. |
| Development tools: `pytest`, `ruff` | Auto-installable Python | Distribution metadata and import sanity probe | Install with `--install --group dev`. |
| PyZFS and prerequisites | Auto-installable Python | Module specification and optional CLI discovery | With `--install --group qe-addons`, install `mpi4py`, `h5py`, and PyZFS from the official MICCoM repository. Without opt-in, print pip and MPI build guidance. |
| Open databases: `jarvis-tools`, local ADAQ JSON, local `qpod.db` | Python package and local data | Module and explicit file/path checks | Install `jarvis-tools` with `--group data`. ADAQ data must be supplied as cached JSON and `qpod.db` must be supplied locally; QuantumDefects.com has no bulk API in this workflow. |
| Downstream simulators: `pycce`, `qutip`, MolSpin | Partial auto-install | Module checks; `MOLSPIN_BIN` or MolSpin on `PATH` | Install PyCCE and QuTiP with `--group dynamics`. MolSpin remains a manual build, using the approved `big_merge-1` branch. |
| Quantum ESPRESSO: `pw.x` and `gipaw.x` | System/HPC compiled | Explicit `--qe-bin`, then `QUES_BIN` or `QE_BIN`; `gipaw.x` from `--gipaw-bin`/`GIPAW_BIN`, its QE sibling, or `PATH` | Never compile inside Python. Allow `gipaw.x` to be installed separately from `pw.x`, but require operator verification that the QE 7.6 and GIPAW builds are compatible; otherwise print module/build steps. |
| QE pseudopotentials (`.UPF`) | Opt-in data archive | `--pseudo-dir` or `ESPRESSO_PSEUDO`, recursive UPF discovery, SHA-256 manifest | With `--install --pseudo-dir DIR`, fetch the curated official SSSP PBE archive, extract safely, and record a manifest. GIPAW-specific PAW sets require owner approval and manual installation. |
| ORCA 6.0.1/6.1.0/6.1.1 plus OpenMPI | Licensed/EULA | Explicit `--orca-bin` or `ORCA_BIN` | Never download. Direct the operator to FACCTs/ORCA forum registration or an approved site module; OpenMPI compatibility remains operator-verified. |
| VASP `vasp_std` and `vasp_gam` | Proprietary/licensed | Explicit `--vasp-bin` or `VASP_BIN` | Never download. VASP is deferred by protocol v0.3 and requires site licensing/owner approval. |

## 3. CLI contract

```text
python scripts/bootstrap_dependencies.py
python scripts/bootstrap_dependencies.py --check
python scripts/bootstrap_dependencies.py --install --group ml
python scripts/bootstrap_dependencies.py --install --group qe-addons
python scripts/bootstrap_dependencies.py --install --pseudo-dir /path/to/upfs
```

Supported flags:

| Flag | Behavior |
| --- | --- |
| `--check` | Explicit read-only audit. This is the default. |
| `--install` | Opt in to approved open-source Python/data installation. |
| `--group {base,dev,ml,qe-addons,data,dynamics,all}` | Restrict installation actions; default `base`. |
| `--strict` | Fail if any audited component is not fully installed. |
| `--fail-fast` | During `--install`, stop after the first failed package rather than the default attempt-all behavior. |
| `--qe-bin PATH` | Inspect an explicit QE executable or bin directory. |
| `--gipaw-bin PATH` | Inspect an explicit `gipaw.x` executable or bin directory, independently of `pw.x`. |
| `--orca-bin PATH` | Inspect an explicit ORCA executable or bin directory. |
| `--vasp-bin PATH` | Inspect an explicit VASP executable or bin directory. |
| `--pseudo-dir PATH` | Inspect or explicitly populate a pseudopotential directory. |
| `--qpod-db PATH` | Inspect an explicit local QPOD SQLite database. |
| `--probe-modules` | Query `module -t avail` without loading a module. |
| `--json-report PATH` | Write the structured audit report. |
| `--emit-profile-draft PATH` | Write a non-production backend-profile draft. |

Audit statuses are:

- `OK`
- `MISSING_AUTO`
- `MISSING_MANUAL`
- `VERSION_MISMATCH`
- `PARTIAL`

Without `--strict`, the exit status is non-zero only when a required base item
fails. With `--strict`, every missing or incomplete item fails the audit.

## 4. Detection requirements

### Python packages

Use `importlib.metadata.version` to obtain installed versions and
`importlib.util.find_spec` to check the import name without importing heavy
packages. If metadata is missing, report `MISSING_AUTO`. If metadata exists but
the module cannot be resolved, report `PARTIAL`. If an installed version is
below the repository minimum, report `VERSION_MISMATCH`.

### Quantum ESPRESSO

Resolve `pw.x` from `--qe-bin`, then `QUES_BIN`, then `QE_BIN`. Do not search
ambient `PATH` for `pw.x`. Resolve `gipaw.x` independently from
`--gipaw-bin`, then `GIPAW_BIN`, then the `pw.x` directory, and finally ambient
`PATH`. An explicit GIPAW setting is authoritative when supplied. Hash each
discovered binary with SHA-256 and retain both resolved paths. A discovery with
only one binary remains `PARTIAL`; a complete discovery records both paths
without claiming binary-level build compatibility.

### ORCA and VASP

Resolve ORCA only from `--orca-bin` or `ORCA_BIN`, and VASP only from
`--vasp-bin` or `VASP_BIN`. Both remain manual/licensed. A VASP result is complete
only when both `vasp_std` and `vasp_gam` are present.

### HPC modules

Only when `--probe-modules` is supplied, run:

```bash
bash -lc "command -v module >/dev/null 2>&1 && module -t avail"
```

Filter output to Quantum ESPRESSO, ORCA, and VASP module names. Never run
`module load` and never mutate the active environment.

### Pseudopotentials

Use `--pseudo-dir` or `ESPRESSO_PSEUDO`. Discover `.UPF` and `.upf` files
recursively, calculate SHA-256 digests, and write `SHA256SUMS` after an approved
download. The opt-in installation path downloads only the official Materials
Cloud SSSP v1.3.0 PBE efficiency archive, rejects archive traversal and links,
and extracts into the operator-selected directory.

Scientific constraints remain:

- GIPAW calculations require UPFs containing appropriate `PP_GIPAW` data.
- HSE06 uses PBE UPFs with `input_dft='HSE'`; do not search for separate HSE06
  pseudopotentials.
- Final element-specific choices and QE cutoffs/k-mesh data remain Tier H slots.

## 5. Opt-in installation safety

The installation path must call the selected Python interpreter as:

```bash
python -m pip install TARGET...
```

It must:

- Install only the selected open-source group.
- Attempt missing or mismatched packages independently, so one failed build
  cannot prevent later selected packages from being attempted.
- Report `already_satisfied` packages without running pip for them.
- Check `h5py` and `mpi4py` for the PyZFS group.
- Install PyZFS from `git+https://github.com/MICCoMpy/pyzfs.git`.
- Print manual PyZFS/MPI guidance if the build cannot proceed.
- Never attempt ORCA, VASP, QE/GIPAW, a system compiler, or OpenMPI installation.
- Perform pseudopotential network access only when both `--install` and
  `--pseudo-dir` are supplied.
- Print per-package status, command, exit code, diagnostic summary, and
  actionable retry guidance for failures.
- Re-run the read-only audit after installation and return non-zero when a
  requested auto-install fails, while still attempting the remainder by
  default. `--fail-fast` is the explicit exception to attempt-all behavior.

ORCA guidance must name FACCTs forum registration and OpenMPI matching. VASP
guidance must preserve the v0.3 deferred status. MolSpin guidance must retain the
manual `big_merge-1` build requirement.

## 6. JSON report

The JSON report is a machine-readable audit artifact containing:

```json
{
  "schema_version": 1,
  "python_executable": "/absolute/path/to/python",
  "results": [
    {
      "name": "quantum-espresso",
      "group": "dft-periodic",
      "status": "partial",
      "detail": "Found pw.x but no co-located gipaw.x.",
      "resolved_path": "/absolute/path/to/pw.x",
      "sha256": "64-hex-digest",
      "remediation": "Actionable manual steps.",
      "digests": {},
      "resolved_paths": {
        "pw.x": "/absolute/path/to/pw.x",
        "gipaw.x": "/separate/path/to/gipaw.x"
      }
    }
  ],
  "hpc_modules": []
}
```

## 7. Profile draft

`--emit-profile-draft` writes a YAML-like draft matching the discovered executable
shape used by `configs/dft_backends.yaml`. It may contain only discovered
absolute tool paths and SHA-256 comments. It must:

- Be clearly marked `NON-PRODUCTION`.
- Set `production_enabled: false`.
- Leave backend version/site-module identity for Tier H review.
- Leave `qe_01_upf_manifest`, `qe_04_cutoffs_kmesh`, and
  `orca_basis_method` as `awaiting_tier_h`.
- Never alter the production resources in `spinham_ml/resources/` implicitly.

## 8. Testing and acceptance

Bootstrap tests must not access PyPI, GitHub, network sockets, DFT binaries, or
module state. Mock `subprocess.run`, `importlib` discovery, archive downloads,
and temporary filesystem paths.

Required focused coverage:

1. Read-only default behavior.
2. Missing, partial, and version-mismatched Python packages.
3. QE `pw.x` discovery plus co-located, explicit separate, `GIPAW_BIN`, and
   `PATH`-discovered `gipaw.x`.
4. Manual ORCA/VASP boundaries.
5. Selected-group pip installation only.
6. Filtered, read-only module probing.
7. Safe pseudopotential extraction and SHA-256 manifest generation.
8. JSON report and non-production profile output.
9. Default versus strict exit-code policy.

Verification commands:

```bash
python scripts/bootstrap_dependencies.py --check
pytest -q
ruff check scripts spinham_ml tests
python -m compileall -q scripts spinham_ml tests
```

The completed Tier M handoff must record any missing licensed/HPC dependencies as
operator blockers, not implementation failures, and must identify the remaining
Tier H scientific data slots without populating them.
