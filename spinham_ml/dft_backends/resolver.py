"""Fail-closed executable and approved-profile resolution for DFT backends."""

from __future__ import annotations

import hashlib
import os
import re
import shutil
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from importlib.resources import files
from pathlib import Path
from typing import Any

import yaml

from .base import DFTConfigError

_HASH_PATTERN = re.compile(r"^[0-9a-fA-F]{64}$")
_PROFILE_KEYS = {
    "backend",
    "version",
    "tools",
    "module",
    "pseudopotentials",
}
_PSEUDOPOTENTIAL_REQUIRED_KEYS = {"name", "source", "sha256"}
_PSEUDOPOTENTIAL_OPTIONAL_KEYS = {
    "atomic_number",
    "atomic_mass_amu",
    "mass_number",
    "hfi_nuclear_g_factor",
    "quadrupole_moment_mb",
    "family",
    "functional",
    "gipaw_compatible",
    "origin",
    "intake",
    "status",
    "evidence",
}


class BackendNotFoundError(DFTConfigError):
    """Raised when a required backend tool cannot be resolved."""


@dataclass(frozen=True)
class ResolvedExecutable:
    """One deterministically resolved executable and its recorded identity."""

    path: Path
    source: str
    version: str | None
    sha256: str | None
    command: str


@dataclass(frozen=True)
class BackendProfile:
    """Validated, versioned executable profile without inferred site data."""

    name: str
    backend: str
    version: str
    tools: Mapping[str, str | None]
    module: str | None = None
    pseudopotentials: Mapping[str, Mapping[str, Any]] | None = None


class _UniqueKeyLoader(yaml.SafeLoader):
    pass


def _construct_mapping(
    loader: yaml.SafeLoader, node: yaml.MappingNode, deep: bool = False
) -> dict[Any, Any]:
    loader.flatten_mapping(node)
    result: dict[Any, Any] = {}
    for key_node, value_node in node.value:
        key = loader.construct_object(key_node, deep=deep)
        if key in result:
            raise DFTConfigError(f"duplicate backend profile key {key!r}")
        result[key] = loader.construct_object(value_node, deep=deep)
    return result


_UniqueKeyLoader.add_constructor(
    yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG, _construct_mapping
)


def load_backend_profiles(
    path: str | os.PathLike[str] | None = None,
) -> dict[str, BackendProfile]:
    """Load strict profile data; the empty repository profile is fail-closed."""
    profile_path = (
        Path(path)
        if path is not None
        else Path(str(files("spinham_ml").joinpath("resources/dft_backends.yaml")))
    )
    try:
        raw = yaml.load(
            profile_path.read_text(encoding="utf-8"), Loader=_UniqueKeyLoader
        )
    except (OSError, yaml.YAMLError) as exc:
        raise DFTConfigError(
            f"{profile_path}: could not load backend profiles"
        ) from exc
    if not isinstance(raw, Mapping) or set(raw) != {"schema_version", "profiles"}:
        raise DFTConfigError(
            f"{profile_path}: backend profile file must contain only "
            "'schema_version' and 'profiles'"
        )
    if raw["schema_version"] != 1:
        raise DFTConfigError(
            f"{profile_path}: unsupported backend profile schema_version "
            f"{raw['schema_version']!r}"
        )
    raw_profiles = raw["profiles"]
    if not isinstance(raw_profiles, Mapping):
        raise DFTConfigError(f"{profile_path}: profiles must be a mapping")
    profiles: dict[str, BackendProfile] = {}
    for name, entry in raw_profiles.items():
        if not isinstance(name, str) or not name.strip():
            raise DFTConfigError("backend profile name must be non-empty")
        profiles[name] = _validate_profile(name, entry)
    return profiles


def approved_backend_profile(
    name: str,
    *,
    path: str | os.PathLike[str] | None = None,
) -> BackendProfile:
    """Return one profile or a deterministic no-approved-profile failure."""
    profiles = load_backend_profiles(path)
    try:
        return profiles[name]
    except KeyError as exc:
        raise BackendNotFoundError(
            f"no approved backend profile named {name!r}"
        ) from exc


def _validate_profile(name: str, value: object) -> BackendProfile:
    if not isinstance(value, Mapping):
        raise DFTConfigError(f"backend profile {name!r} must be a mapping")
    unknown = set(value) - _PROFILE_KEYS
    if unknown:
        raise DFTConfigError(
            f"backend profile {name!r} has unknown keys: {sorted(unknown)}"
        )
    backend = value.get("backend")
    version = value.get("version")
    tools = value.get("tools")
    if not all(isinstance(item, str) and item.strip() for item in (backend, version)):
        raise DFTConfigError(
            f"backend profile {name!r} requires non-empty backend and version"
        )
    if not isinstance(tools, Mapping) or not tools:
        raise DFTConfigError(f"backend profile {name!r} requires a tools mapping")
    normalized_tools: dict[str, str | None] = {}
    for tool, executable in tools.items():
        if not isinstance(tool, str) or not tool.strip():
            raise DFTConfigError(f"backend profile {name!r} tool names must be strings")
        if executable is not None and (
            not isinstance(executable, str) or not executable.strip()
        ):
            raise DFTConfigError(
                f"backend profile {name!r} tool {tool!r} path is invalid"
            )
        normalized_tools[tool] = executable
    module = value.get("module")
    if module is not None and (not isinstance(module, str) or not module.strip()):
        raise DFTConfigError(f"backend profile {name!r} module is invalid")
    pseudopotentials = _validate_pseudopotentials(value.get("pseudopotentials"), name)
    return BackendProfile(
        name=name,
        backend=backend,
        version=version,
        tools=normalized_tools,
        module=module,
        pseudopotentials=pseudopotentials,
    )


def _validate_pseudopotentials(
    value: object, profile_name: str
) -> dict[str, dict[str, Any]] | None:
    if value is None:
        return None
    if not isinstance(value, Mapping):
        raise DFTConfigError(
            f"backend profile {profile_name!r} pseudopotentials must be a mapping"
        )
    result: dict[str, dict[str, Any]] = {}
    origins: set[str] = set()
    for element, entry in value.items():
        if not isinstance(element, str) or not element.strip():
            raise DFTConfigError(
                "backend profile pseudopotential names must be strings"
            )
        if not isinstance(entry, Mapping):
            raise DFTConfigError(
                f"backend profile pseudopotential {element!r} must be a mapping"
            )
        keys = set(entry)
        missing = _PSEUDOPOTENTIAL_REQUIRED_KEYS - keys
        unknown = keys - _PSEUDOPOTENTIAL_REQUIRED_KEYS - _PSEUDOPOTENTIAL_OPTIONAL_KEYS
        if missing or unknown:
            raise DFTConfigError(
                f"backend profile pseudopotential {element!r} requires "
                f"name, source, and sha256; missing={sorted(missing)}, "
                f"unknown={sorted(unknown)}"
            )
        normalized = dict(entry)
        if not all(
            isinstance(normalized[key], str) and normalized[key].strip()
            for key in _PSEUDOPOTENTIAL_REQUIRED_KEYS
        ):
            raise DFTConfigError(
                f"backend profile pseudopotential {element!r} "
                "name, source, and sha256 must be non-empty strings"
            )
        if not _HASH_PATTERN.fullmatch(normalized["sha256"]):
            raise DFTConfigError(
                f"backend profile pseudopotential {element!r} sha256 must be "
                "64 hexadecimal characters"
            )
        normalized["sha256"] = normalized["sha256"].lower()
        _validate_optional_pseudopotential_fields(element, normalized)
        origin = normalized.get("origin", "standard")
        origins.add(origin)
        result[element] = normalized
    if len(origins) > 1:
        raise DFTConfigError(
            f"backend profile {profile_name!r} cannot mix pseudopotential origins"
        )
    return result


def _validate_optional_pseudopotential_fields(
    element: str, entry: dict[str, Any]
) -> None:
    for key in ("atomic_number", "mass_number"):
        if key in entry and (
            not isinstance(entry[key], int)
            or isinstance(entry[key], bool)
            or entry[key] <= 0
        ):
            raise DFTConfigError(
                f"backend profile pseudopotential {element!r} {key} must be "
                "a positive integer"
            )
    for key in (
        "atomic_mass_amu",
        "hfi_nuclear_g_factor",
        "quadrupole_moment_mb",
    ):
        if key in entry and (
            not isinstance(entry[key], (int, float))
            or isinstance(entry[key], bool)
            or not _is_finite_number(entry[key])
        ):
            raise DFTConfigError(
                f"backend profile pseudopotential {element!r} {key} must be finite"
            )
    for key in ("family", "functional", "status", "evidence"):
        if key in entry and (
            not isinstance(entry[key], str) or not entry[key].strip()
        ):
            raise DFTConfigError(
                f"backend profile pseudopotential {element!r} {key} must be "
                "a non-empty string"
            )
    if "gipaw_compatible" in entry and not isinstance(
        entry["gipaw_compatible"], bool
    ):
        raise DFTConfigError(
            f"backend profile pseudopotential {element!r} "
            "gipaw_compatible must be a boolean"
        )
    origin = entry.get("origin", "standard")
    if origin not in {"standard", "user_supplied"}:
        raise DFTConfigError(
            f"backend profile pseudopotential {element!r} has unknown origin "
            f"{origin!r}"
        )
    if origin == "user_supplied":
        intake = entry.get("intake")
        if not isinstance(intake, Mapping) or not intake:
            raise DFTConfigError(
                f"backend profile pseudopotential {element!r} with user_supplied "
                "origin requires intake provenance"
            )
    elif "intake" in entry:
        raise DFTConfigError(
            f"backend profile pseudopotential {element!r} standard origin "
            "cannot declare user intake provenance"
        )


def _is_finite_number(value: int | float) -> bool:
    return value == value and value not in {float("inf"), float("-inf")}


def resolve_executable(
    tool: str,
    *,
    explicit_path: str | os.PathLike[str] | None = None,
    profile: BackendProfile | Mapping[str, Any] | None = None,
    allow_ambient_lookup: bool = False,
    which: Callable[[str], str | None] = shutil.which,
    is_executable: Callable[[Path], bool] | None = None,
    version_probe: Callable[[Path], str | None] | None = None,
    hash_file: Callable[[Path], str] | None = None,
) -> ResolvedExecutable:
    """Resolve one named tool without substitution or implicit site state."""
    if not isinstance(tool, str) or not tool.strip():
        raise DFTConfigError("tool must be a non-empty string")
    if is_executable is None:
        is_executable = _is_executable
    if hash_file is None:
        hash_file = _sha256_file
    explicit = _resolve_candidate(
        tool, explicit_path, "explicit path", is_executable
    )
    if explicit is not None:
        return _resolved(
            executable=explicit,
            source="explicit path",
            tool=tool,
            version_probe=version_probe,
            hash_file=hash_file,
        )

    profile_path = _profile_tool(profile, tool)
    profiled = _resolve_candidate(tool, profile_path, "profile", is_executable)
    ambient_path = which(tool) if allow_ambient_lookup else None
    ambient = _resolve_candidate(tool, ambient_path, "ambient PATH", is_executable)
    if (
        profiled is not None
        and ambient is not None
        and not _same_file(profiled, ambient)
    ):
        raise DFTConfigError(
            f"conflicting resolutions for {tool!r}: profile and ambient PATH"
        )
    selected = profiled or ambient
    source = "profile" if profiled is not None else "ambient PATH"
    if selected is None:
        raise BackendNotFoundError(f"required backend tool {tool!r} was not found")
    return _resolved(
        executable=selected,
        source=source,
        tool=tool,
        version_probe=version_probe,
        hash_file=hash_file,
    )


def _profile_tool(
    profile: BackendProfile | Mapping[str, Any] | None, tool: str
) -> str | None:
    if profile is None:
        return None
    tools = (
        profile.tools
        if isinstance(profile, BackendProfile)
        else profile.get("tools")
    )
    if not isinstance(tools, Mapping):
        raise DFTConfigError("backend executable profile requires a tools mapping")
    raw_path = tools.get(tool)
    if raw_path is not None and (
        not isinstance(raw_path, str) or not raw_path.strip()
    ):
        raise DFTConfigError(f"backend profile path for {tool!r} is invalid")
    return raw_path


def _resolve_candidate(
    tool: str,
    value: str | os.PathLike[str] | None,
    source: str,
    is_executable: Callable[[Path], bool],
) -> Path | None:
    if value is None:
        return None
    path = Path(value).expanduser()
    if not is_executable(path):
        raise BackendNotFoundError(
            f"required backend tool {tool!r} from {source} is unavailable: {path}"
        )
    return Path(os.path.abspath(path))


def _resolved(
    *,
    executable: Path,
    source: str,
    tool: str,
    version_probe: Callable[[Path], str | None] | None,
    hash_file: Callable[[Path], str],
) -> ResolvedExecutable:
    version = version_probe(executable) if version_probe is not None else None
    if version is not None and (not isinstance(version, str) or not version.strip()):
        raise DFTConfigError(f"version probe for {tool!r} returned an invalid value")
    checksum = hash_file(executable)
    if not _HASH_PATTERN.fullmatch(checksum):
        raise DFTConfigError(f"hash for backend tool {tool!r} must be SHA-256")
    return ResolvedExecutable(
        path=executable,
        source=source,
        version=version,
        sha256=checksum.lower(),
        command=str(executable),
    )


def _same_file(left: Path, right: Path) -> bool:
    return os.path.normcase(os.path.abspath(left)) == os.path.normcase(
        os.path.abspath(right)
    )


def _is_executable(path: Path) -> bool:
    return path.is_file() and os.access(path, os.X_OK)


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()
