"""Deterministic structure-generation helpers."""

from .dataset import (
    CACHE_VERSION,
    DatasetError,
    SpinHamDataset,
    collate_records,
    record_to_tensors,
)
from .graph_builder import (
    AtomicGraph,
    GraphConfig,
    GraphConstructionError,
    build_graph,
)
from .open_db_ingestors import (
    DEFAULT_ADAQ_ADAPTER,
    ADAQAdapter,
    ADAQJsonDirectoryAdapter,
    OpenDBIngestError,
    RawOpenDBRecord,
    ingest_adaq,
    ingest_jarvis_efg,
    ingest_materials_project,
    ingest_qpod,
    normalize_open_db_record,
    normalize_open_db_records,
)
from .phase2_hooks import AIMDRattler, DeNovoComplexGenerator, RecipeComplexGenerator
from .storage import (
    STORAGE_VERSION,
    RecordStore,
    SplitManifest,
    StorageError,
)
from .strain_generator import StrainedStructure, generate_voigt_strains
from .supercell_doper import (
    DefectComplexRecipe,
    DefectRecipe,
    enumerate_defect_structures,
    nearby_dopant_recipe,
)
from .synthetic_corpus import (
    DEFAULT_SYNTHETIC_SEED,
    SYNTHETIC_CORPUS_VERSION,
    SyntheticCorpus,
    generate_synthetic_corpus,
    write_synthetic_manifest,
)

__all__ = [
    "CACHE_VERSION",
    "DEFAULT_SYNTHETIC_SEED",
    "STORAGE_VERSION",
    "SYNTHETIC_CORPUS_VERSION",
    "AtomicGraph",
    "AIMDRattler",
    "ADAQAdapter",
    "ADAQJsonDirectoryAdapter",
    "DatasetError",
    "DEFAULT_ADAQ_ADAPTER",
    "DefectRecipe",
    "DefectComplexRecipe",
    "DeNovoComplexGenerator",
    "GraphConfig",
    "GraphConstructionError",
    "OpenDBIngestError",
    "RawOpenDBRecord",
    "RecipeComplexGenerator",
    "RecordStore",
    "SpinHamDataset",
    "SplitManifest",
    "StorageError",
    "StrainedStructure",
    "SyntheticCorpus",
    "collate_records",
    "build_graph",
    "enumerate_defect_structures",
    "generate_voigt_strains",
    "generate_synthetic_corpus",
    "ingest_adaq",
    "ingest_jarvis_efg",
    "ingest_materials_project",
    "ingest_qpod",
    "nearby_dopant_recipe",
    "normalize_open_db_record",
    "normalize_open_db_records",
    "record_to_tensors",
    "write_synthetic_manifest",
]
