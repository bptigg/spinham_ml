"""DFT backend integrations."""

from .base import (
    BackendCapability,
    BackendCapabilityStatus,
    BackendEvidenceLevel,
    BaseDFTBackend,
    DFTBackendError,
    DFTConfigError,
    DFTParseError,
    ParserFixtureArtifact,
    ParserFixtureManifest,
    StructureData,
    ZFSRegimeDecision,
    classify_zfs_request,
)
from .orca import ORCABackend
from .qe import QEBackend, QEPseudopotential, QEStaticSettings
from .registry import DFTBackendRegistry
from .resolver import (
    BackendNotFoundError,
    BackendProfile,
    ResolvedExecutable,
    approved_backend_profile,
    load_backend_profiles,
    resolve_executable,
)
from .vasp import VASPBackend

__all__ = [
    "BackendCapability",
    "BackendCapabilityStatus",
    "BackendEvidenceLevel",
    "BackendNotFoundError",
    "BackendProfile",
    "BaseDFTBackend",
    "DFTBackendError",
    "DFTConfigError",
    "DFTParseError",
    "DFTBackendRegistry",
    "ORCABackend",
    "ParserFixtureArtifact",
    "ParserFixtureManifest",
    "QEBackend",
    "QEPseudopotential",
    "QEStaticSettings",
    "ResolvedExecutable",
    "StructureData",
    "VASPBackend",
    "ZFSRegimeDecision",
    "approved_backend_profile",
    "classify_zfs_request",
    "load_backend_profiles",
    "resolve_executable",
]
