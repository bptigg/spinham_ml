# Structure-equivalence decision table

## Scope

This document prepares Step 7 of `PHASE1_NEXT_STEPS.md`. It records the
current fail-closed job-deduplication boundary and the questions requiring Tier
H approval. It is not an approved physical-equivalence policy and must not be
used to canonicalize production structures.

The offline active-learning orchestrator currently fingerprints an exact,
ordered `StructureData` value plus the requested target. `structure_id` and
provenance are deliberately excluded from the fingerprint. Negative
floating-point zero is normalized to positive zero before hashing.

## Current decision matrix

| Change | Current behavior | Scientific status / required review |
| --- | --- | --- |
| Same geometry and target | Deduplicated | Accepted exact-value software behavior |
| `structure_id` or provenance only | Deduplicated | Accepted because neither field is geometry |
| Signed positive/negative zero only | Deduplicated | Accepted numeric serialization normalization |
| Requested target | Distinct job | Accepted target-specific identity |
| Charge or spin multiplicity | Distinct job | Physical identity retained; Tier H may formalize |
| Atom order, including same species | Distinct job | Conservative until source-to-canonical mapping is approved |
| Common translation | Distinct job | Likely equivalent only after origin and defect-center rules are approved |
| Rigid rotation | Distinct job | Tensor-frame and lattice rules require Tier H approval |
| Periodic atom rewrapping | Distinct job | Cell-image and atom-map rules require Tier H approval |
| Periodic cell-basis change | Distinct job | Lattice equivalence and reduced-cell policy require Tier H approval |
| Cluster/periodic representation | Distinct job | Boundary-condition semantics require Tier H approval |
| Position or cell difference inside a proposed tolerance | Distinct job | No tolerance is approved |
| Defect-center displacement | Distinct job | Physical point versus graph-feature treatment is unresolved |
| Symmetry operation on a defect complex | Distinct job | Approved species/tensor mapping and host symmetries required |
| Genuinely distinct coordinates or cell | Distinct job | Must remain collision-resistant after canonicalization |

## Required canonicalization evidence

Tier H must approve each of the following before implementation:

1. The periodic cell and fractional-coordinate representation, including the
   treatment of reduced or nonprimitive cells.
2. Which translations, rotations, lattice changes, periodic rewraps, and
   symmetry operations count as physical equivalence.
3. Exact element/isotope and charge/spin identity requirements.
4. The role of `defect_center`: physical-state identity, graph annotation, or
   explicitly derived metadata.
5. Absolute and relative position, cell, and fingerprint tolerances, including
   behavior at tolerance boundaries.
6. An explicit source-index-to-canonical-index map and its inverse for
   atom-local targets.
7. Tensor transformation rules for every approved coordinate or atom
   transformation.
8. A collision witness test strategy that proves genuinely distinct structures
   do not deduplicate under the accepted tolerances.

Until those decisions are recorded, a new representation must fail closed by
producing a different job rather than adopting an assumed equivalence.

## Adversarial review matrix

The focused active-learning tests preserve the following conservative baseline:

| Case family | Minimum fixtures | Required pre-approval result |
| --- | --- | --- |
| Serialization identity | signed zeros | Same key |
| Non-geometric metadata | structure ID, provenance | Same key |
| Isometry candidates | translation, rotation | Different keys |
| Periodic candidates | atom rewrap, cell-basis change | Different keys |
| Atom identity candidates | homogeneous-species permutation, mixed-species permutation | Different keys |
| Numerical boundary candidates | tiny coordinate/cell perturbation | Different keys |
| Defect annotation | defect-center displacement | Different key |
| State identity | charge, spin, target | Different keys |
| Genuine distinction | bond-length or cell-volume change | Different keys |

After Tier H approval, each row must be updated with the approved equivalence,
canonical representation, atom map, tolerance, and tensor transformation. The
corresponding tests should then be changed only in the same reviewed patch.
