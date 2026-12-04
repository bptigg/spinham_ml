"""Offline Quantum ESPRESSO request planning with no external execution."""

from __future__ import annotations

import shutil
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from spinham_ml.dft_backends.base import (
    ELEMENT_SYMBOLS,
    BackendCapability,
    BackendCapabilityStatus,
    BaseDFTBackend,
    DFTConfigError,
    DFTParseError,
    StructureData,
    ZFSRegimeDecision,
    classify_zfs_request,
    read_backend_metadata,
    validate_fidelity,
    validate_tensor_targets,
    write_json_atomic,
)
from spinham_ml.schema import Fidelity, Source, SpinHamRecord

from .resolver import BackendProfile, ResolvedExecutable, resolve_executable

_TARGET_CONTRACTS = {
    "zfs": "pyzfs-dss-only-unvalidated",
    "hyperfine": "gipaw-hyperfine-unvalidated",
    "efg": "gipaw-efg-unvalidated",
}
_QE_GENERATED_FILES = (
    "pw.scf.in",
    "gipaw.request.json",
    "pyzfs.request.json",
    "commands.json",
    "spinham_ml_calculation.json",
)


@dataclass(frozen=True)
class QEPseudopotential:
    """Caller-supplied pseudopotential metadata; no scientific approval implied."""

    atomic_number: int
    atomic_mass_amu: float
    filename: str
    family: str
    functional: str
    sha256: str
    gipaw_compatible: bool

    def __post_init__(self) -> None:
        if (
            not isinstance(self.atomic_number, int)
            or isinstance(self.atomic_number, bool)
            or self.atomic_number not in ELEMENT_SYMBOLS
        ):
            raise DFTConfigError(
                f"atomic number {self.atomic_number!r} is unsupported by QE templates"
            )
        if (
            not isinstance(self.atomic_mass_amu, (int, float))
            or isinstance(self.atomic_mass_amu, bool)
            or not np.isfinite(self.atomic_mass_amu)
            or self.atomic_mass_amu <= 0
        ):
            raise DFTConfigError(
                "pseudopotential atomic mass must be finite and positive"
            )
        if not isinstance(self.filename, str) or (
            not self.filename.strip()
            or Path(self.filename).name != self.filename
            or any(character.isspace() for character in self.filename)
        ):
            raise DFTConfigError(
                "pseudopotential filename must be a non-empty basename"
            )
        if (
            not isinstance(self.family, str)
            or not isinstance(self.functional, str)
            or not self.family.strip()
            or not self.functional.strip()
        ):
            raise DFTConfigError(
                "pseudopotential family and functional must be non-empty"
            )
        if len(self.sha256) != 64:
            raise DFTConfigError("pseudopotential sha256 must contain 64 characters")
        try:
            int(self.sha256, 16)
        except ValueError as exc:
            raise DFTConfigError(
                "pseudopotential sha256 must be hexadecimal"
            ) from exc
        if not isinstance(self.gipaw_compatible, bool):
            raise DFTConfigError("gipaw_compatible must be a boolean")

    def to_dict(self) -> dict[str, object]:
        """Return pseudopotential provenance for the dry-run manifest."""
        return {
            "atomic_number": self.atomic_number,
            "atomic_mass_amu": self.atomic_mass_amu,
            "filename": self.filename,
            "family": self.family,
            "functional": self.functional,
            "sha256": self.sha256.lower(),
            "gipaw_compatible": self.gipaw_compatible,
        }


@dataclass(frozen=True)
class QEStaticSettings:
    """Explicit static settings required to render an offline QE request."""

    pseudo_dir: str
    ecutwfc_rydberg: float
    ecutrho_rydberg: float
    k_grid: tuple[int, int, int]

    def __post_init__(self) -> None:
        if not isinstance(self.pseudo_dir, str) or not self.pseudo_dir.strip():
            raise DFTConfigError("QE pseudo_dir must be a non-empty string")
        if any(character in self.pseudo_dir for character in {"'", "\n", "\r"}):
            raise DFTConfigError("QE pseudo_dir cannot contain quotes or newlines")
        if (
            not isinstance(self.ecutwfc_rydberg, (int, float))
            or isinstance(self.ecutwfc_rydberg, bool)
            or not np.isfinite(self.ecutwfc_rydberg)
            or self.ecutwfc_rydberg <= 0
        ):
            raise DFTConfigError("QE ecutwfc_rydberg must be finite and positive")
        if (
            not isinstance(self.ecutrho_rydberg, (int, float))
            or isinstance(self.ecutrho_rydberg, bool)
            or not np.isfinite(self.ecutrho_rydberg)
            or self.ecutrho_rydberg <= 0
        ):
            raise DFTConfigError("QE ecutrho_rydberg must be finite and positive")
        if (
            len(self.k_grid) != 3
            or any(
                not isinstance(value, int) or isinstance(value, bool) or value <= 0
                for value in self.k_grid
            )
        ):
            raise DFTConfigError("QE k_grid must contain three positive integers")


class QEBackend(BaseDFTBackend):
    """Prepare versioned QE layouts while blocking execution and real parsing."""

    source = Source.QE
    capabilities = (
        BackendCapability(
            target="zfs",
            status=BackendCapabilityStatus.PREPARED_UNSUPPORTED,
            preparation_scope="offline pw.x and PyZFS request layout",
            parser_scope="blocked; retained real outputs and Tier-H approval required",
            reason="PyZFS is prepared as a DSS-only route, not a validated ZFS parser.",
            retained_output_requirements=(
                "versioned pw.x output",
                "versioned PyZFS output",
            ),
            independent_reference_requirements=(
                "independently checked DSS-only ZFS tensor",
            ),
        ),
        BackendCapability(
            target="hyperfine",
            status=BackendCapabilityStatus.PREPARED_UNSUPPORTED,
            preparation_scope="offline pw.x and GIPAW request layout",
            parser_scope="blocked; retained real outputs and Tier-H approval required",
            reason="GIPAW hyperfine conventions and versions are not approved.",
            retained_output_requirements=(
                "versioned pw.x output",
                "versioned GIPAW hyperfine output",
            ),
            independent_reference_requirements=(
                "independently checked electronic hyperfine tensors",
            ),
        ),
        BackendCapability(
            target="efg",
            status=BackendCapabilityStatus.PREPARED_UNSUPPORTED,
            preparation_scope="offline pw.x and GIPAW request layout",
            parser_scope="blocked; retained real outputs and Tier-H approval required",
            reason="GIPAW EFG conventions and pseudopotentials are not approved.",
            retained_output_requirements=(
                "versioned pw.x output",
                "versioned GIPAW EFG output",
            ),
            independent_reference_requirements=(
                "independently checked EFG tensors",
            ),
        ),
    )

    def __init__(
        self,
        *,
        settings: QEStaticSettings,
        pseudopotentials: Mapping[int, QEPseudopotential],
        executables: Mapping[str, str] | None = None,
        mpi_command: tuple[str, ...] = (),
        scheduler: str = "none",
        tool_probe: Callable[[str], bool] | None = None,
        pseudopotential_probe: Callable[[Path], bool] | None = None,
        scheduler_probe: Callable[[], bool] | None = None,
        profile: BackendProfile | Mapping[str, object] | None = None,
        allow_ambient_lookup: bool = False,
    ) -> None:
        if not isinstance(settings, QEStaticSettings):
            raise DFTConfigError("QE settings must be a QEStaticSettings instance")
        self._settings = settings
        self._pseudopotentials = dict(pseudopotentials)
        defaults = {
            "pw.x": "pw.x",
            "gipaw.x": "gipaw.x",
            "pyzfs": "pyzfs",
        }
        defaults.update(dict(executables or {}))
        self._executables = defaults
        if set(self._executables) != {"pw.x", "gipaw.x", "pyzfs"}:
            raise DFTConfigError(
                "QE executables must define only pw.x, gipaw.x, and pyzfs"
            )
        if not all(
            isinstance(value, str) and value.strip()
            for value in self._executables.values()
        ):
            raise DFTConfigError("QE executable paths must be non-empty strings")
        if not isinstance(mpi_command, tuple) or not all(
            isinstance(value, str) and value for value in mpi_command
        ):
            raise DFTConfigError("QE mpi_command must be a tuple of non-empty strings")
        self._mpi_command = mpi_command
        if scheduler not in {"none", "dry-run"}:
            raise DFTConfigError("QE scheduler must be 'none' or 'dry-run'")
        self._scheduler = scheduler
        self._tool_probe = tool_probe
        self._profile = profile
        self._allow_ambient_lookup = allow_ambient_lookup
        self._pseudopotential_probe = (
            pseudopotential_probe or (lambda path: path.is_file())
        )
        self._scheduler_probe = scheduler_probe
        for atomic_number, pseudopotential in self._pseudopotentials.items():
            if not isinstance(atomic_number, int) or not isinstance(
                pseudopotential, QEPseudopotential
            ):
                raise DFTConfigError(
                    "QE pseudopotentials must map integers to QEPseudopotential"
                )
            if atomic_number != pseudopotential.atomic_number:
                raise DFTConfigError(
                    f"QE pseudopotential key {atomic_number} does not match its atom"
                )

    def prepare_calculation(
        self,
        structure: StructureData,
        charge: int,
        spin_multiplicity: int,
        fidelity: Fidelity | str,
        compute_tensors: tuple[str, ...],
        work_dir: str | Path,
        tr04_flags: Sequence[str] = (),
    ) -> Path:
        fidelity_value = validate_fidelity(fidelity)
        if not structure.is_periodic or structure.cell is None:
            raise DFTConfigError("QE requires a periodic structure and cell")
        if (
            charge != structure.charge
            or spin_multiplicity != structure.spin_multiplicity
        ):
            raise DFTConfigError(
                "requested charge and spin must match the StructureData contract"
            )
        targets = set(validate_tensor_targets(compute_tensors))
        if "zfs" in targets:
            regime = classify_zfs_request(
                spin_multiplicity, tr04_flags=tr04_flags
            )
            if regime is ZFSRegimeDecision.NO_ZFS_TARGET:
                raise DFTConfigError("QE ZFS target is excluded for spin S < 1")
            if regime is ZFSRegimeDecision.REQUIRES_SO_REVIEW:
                raise DFTConfigError(
                    "QE ZFS target requires spin-orbit review for explicit "
                    "TR-04 flags"
                )
        for target in sorted(targets):
            capability = self.capability(target)
            if capability.status is not BackendCapabilityStatus.PREPARED_UNSUPPORTED:
                raise DFTConfigError(
                    f"QE target {target!r} is not available for offline preparation"
                )
        resolved_tools = self._validate_tools(targets)
        self._validate_pseudopotentials(structure, targets)

        output = Path(work_dir)
        if output.exists() and any(output.iterdir()):
            raise DFTConfigError(
                f"{output}: QE work directory is not empty; clean it before retry"
            )
        output.mkdir(parents=True, exist_ok=True)
        source_indices = list(range(structure.atomic_numbers.size))
        self._write_pw_request(output / "pw.scf.in", structure, charge)
        if targets & {"hyperfine", "efg"}:
            write_json_atomic(
                output / "gipaw.request.json",
                {
                    "schema_version": 1,
                    "calculation": "gipaw",
                    "execution": "blocked",
                    "targets": sorted(targets & {"hyperfine", "efg"}),
                    "reason": (
                        "GIPAW settings and retained outputs require Tier-H review"
                    ),
                },
            )
        if "zfs" in targets:
            write_json_atomic(
                output / "pyzfs.request.json",
                {
                    "schema_version": 1,
                    "calculation": "pyzfs",
                    "execution": "blocked",
                    "target": "zfs",
                    "contribution": "DSS-only",
                    "reason": (
                        "PyZFS version, units, and retained outputs are unapproved"
                    ),
                },
            )
        commands = self._dry_run_commands(output, targets)
        write_json_atomic(
            output / "commands.json",
            {
                "schema_version": 1,
                "commands": commands,
                "execution": "blocked",
                "scheduler": self._scheduler,
                "mpi_command": list(self._mpi_command),
            },
        )
        write_json_atomic(
            output / "spinham_ml_calculation.json",
            {
                "schema_version": 1,
                "manifest_version": 1,
                "backend": "qe",
                "execution": "blocked",
                "offline_plan": True,
                "charge": charge,
                "fidelity": fidelity_value.value,
                "spin_multiplicity": spin_multiplicity,
                "source_indices": source_indices,
                "output_atomic_numbers": [
                    int(value) for value in structure.atomic_numbers
                ],
                "targets": sorted(targets),
                "target_contracts": {
                    target: _TARGET_CONTRACTS[target] for target in targets
                },
                "pseudopotentials": {
                    str(number): self._pseudopotentials[number].to_dict()
                    for number in sorted(
                        set(int(value) for value in structure.atomic_numbers)
                    )
                },
                "provenance": {
                    "tool_availability": {
                        tool: {
                            "path": str(resolved.path),
                            "source": resolved.source,
                            "version": resolved.version,
                            "sha256": resolved.sha256,
                        }
                        for tool, resolved in resolved_tools.items()
                    },
                    "pseudopotential_availability": "explicit probe passed",
                    "scientific_status": "unvalidated offline plan",
                    "parser_status": "blocked",
                    "preset_status": "non-production scaffolding",
                },
                "evidence_level": "pilot_pending",
                "production_status": "non-production scaffolding",
            },
        )
        return output

    def parse_outputs(
        self,
        work_dir: str | Path,
        fidelity: Fidelity | str,
        expected_structure: StructureData,
    ) -> SpinHamRecord:
        del work_dir, fidelity, expected_structure
        raise DFTParseError(
            "QE parsing is blocked: retained real pw.x/GIPAW/PyZFS outputs and "
            "independent expected tensors require Tier-H/Tier-R acceptance"
        )

    def cleanup_generated_layout(self, work_dir: str | Path) -> None:
        """Remove only files generated by one offline QE plan."""
        root = Path(work_dir)
        metadata = root / "spinham_ml_calculation.json"
        if not metadata.is_file():
            raise DFTConfigError(f"{root}: no generated QE layout metadata found")
        data = read_backend_metadata(metadata)
        if (
            data.get("backend") != "qe"
            or data.get("offline_plan") is not True
            or data.get("execution") != "blocked"
        ):
            raise DFTConfigError(
                f"{root}: metadata does not identify a blocked QE plan"
            )
        for name in _QE_GENERATED_FILES:
            for path in (root / name, root / f".{name}.tmp"):
                if path.is_file():
                    path.unlink()
        try:
            root.rmdir()
        except OSError:
            pass

    def _validate_tools(self, targets: set[str]) -> dict[str, ResolvedExecutable]:
        required = {"pw.x"}
        if targets & {"hyperfine", "efg"}:
            required.add("gipaw.x")
        if "zfs" in targets:
            required.add("pyzfs")
        resolved: dict[str, ResolvedExecutable] = {}
        for tool in sorted(required):
            executable = self._executables[tool]
            probe = self._tool_probe
            if probe is not None:
                resolved[tool] = resolve_executable(
                    tool,
                    explicit_path=executable,
                    is_executable=lambda path, probe=probe: probe(str(path)),
                    hash_file=lambda path: "0" * 64,
                )
            else:
                try:
                    resolved[tool] = resolve_executable(
                        tool,
                        explicit_path=(
                            executable if Path(executable).parent != Path(".") else None
                        ),
                        profile=self._profile,
                        allow_ambient_lookup=self._allow_ambient_lookup,
                    )
                except DFTConfigError as exc:
                    raise DFTConfigError(
                        f"required QE tool {tool!r} is unavailable: {exc}"
                    ) from exc
        if self._mpi_command and not (
            self._tool_probe or _tool_available
        )(self._mpi_command[0]):
            raise DFTConfigError(
                f"requested MPI launcher {self._mpi_command[0]!r} is unavailable"
            )
        if self._scheduler == "dry-run" and (
            self._scheduler_probe is None or not self._scheduler_probe()
        ):
            raise DFTConfigError("requested QE dry-run scheduler is unavailable")
        return resolved

    def _validate_pseudopotentials(
        self, structure: StructureData, targets: set[str]
    ) -> None:
        atomic_numbers = sorted(
            set(int(value) for value in structure.atomic_numbers)
        )
        missing = [
            int(number)
            for number in atomic_numbers
            if number not in self._pseudopotentials
        ]
        if missing:
            raise DFTConfigError(
                f"missing QE pseudopotential metadata for atomic numbers {missing}"
            )
        unavailable = [
            int(number)
            for number in atomic_numbers
            if not self._pseudopotential_probe(
                Path(self._settings.pseudo_dir)
                / self._pseudopotentials[number].filename
            )
        ]
        if unavailable:
            raise DFTConfigError(
                "QE pseudopotential files are unavailable for atomic numbers "
                f"{unavailable}"
            )
        if targets & {"hyperfine", "efg"}:
            incompatible = [
                int(number)
                for number in atomic_numbers
                if not self._pseudopotentials[number].gipaw_compatible
            ]
            if incompatible:
                raise DFTConfigError(
                    "GIPAW-incompatible pseudopotential metadata for atomic "
                    f"numbers {incompatible}"
                )

    def _write_pw_request(
        self, path: Path, structure: StructureData, charge: int
    ) -> None:
        symbols = sorted(
            {
                int(value): ELEMENT_SYMBOLS[int(value)]
                for value in structure.atomic_numbers
            }.items()
        )
        lines = [
            "! NON-PRODUCTION SCAFFOLDING: execution and scientific validity "
            "are blocked",
            "&CONTROL",
            "  calculation = 'scf'",
            f"  pseudo_dir = '{self._settings.pseudo_dir}'",
            "  outdir = './pw-out'",
            "/",
            "&SYSTEM",
            "  ibrav = 0",
            f"  nat = {structure.atomic_numbers.size}",
            f"  ntyp = {len(symbols)}",
            f"  ecutwfc = {self._settings.ecutwfc_rydberg}",
            f"  ecutrho = {self._settings.ecutrho_rydberg}",
            f"  tot_charge = {charge}",
        ]
        if structure.spin_multiplicity > 1:
            lines.append("  nspin = 2")
        lines.extend(["/", "&ELECTRONS", "/", "ATOMIC_SPECIES"])
        for atomic_number, symbol in symbols:
            pseudo = self._pseudopotentials[atomic_number]
            lines.append(f"{symbol} {pseudo.atomic_mass_amu:.8f} {pseudo.filename}")
        lines.append("ATOMIC_POSITIONS angstrom")
        for atomic_number, position in zip(
            structure.atomic_numbers, structure.positions, strict=True
        ):
            lines.append(
                f"{ELEMENT_SYMBOLS[int(atomic_number)]} "
                + " ".join(f"{value:.12f}" for value in position)
            )
        lines.append("K_POINTS automatic")
        lines.append(" ".join(str(value) for value in self._settings.k_grid) + " 0 0 0")
        lines.append("CELL_PARAMETERS angstrom")
        for vector in structure.cell:
            lines.append(" ".join(f"{value:.12f}" for value in vector))
        path.write_text("\n".join(lines) + "\n", encoding="utf-8")

    def _dry_run_commands(
        self, root: Path, targets: set[str]
    ) -> list[dict[str, object]]:
        commands: list[dict[str, object]] = [
            {
                "stage": "pw.x",
                "argv": [
                    *self._mpi_command,
                    self._executables["pw.x"],
                    "-in",
                    str(root / "pw.scf.in"),
                ],
                "execution": "blocked",
            }
        ]
        if targets & {"hyperfine", "efg"}:
            commands.append(
                {
                    "stage": "gipaw.x",
                    "argv": [
                        *self._mpi_command,
                        self._executables["gipaw.x"],
                        str(root / "gipaw.request.json"),
                    ],
                    "execution": "blocked",
                    "arguments_review_required": True,
                }
            )
        if "zfs" in targets:
            commands.append(
                {
                    "stage": "pyzfs",
                    "argv": [
                        self._executables["pyzfs"],
                        str(root / "pyzfs.request.json"),
                    ],
                    "execution": "blocked",
                    "arguments_review_required": True,
                }
            )
        return commands


def _tool_available(command: str) -> bool:
    path = Path(command)
    if path.parent != Path("."):
        return path.is_file() and bool(path.stat().st_mode & 0o111)
    return shutil.which(command) is not None
