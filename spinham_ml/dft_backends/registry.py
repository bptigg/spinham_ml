"""Registry for deterministic DFT backend lookup."""

from __future__ import annotations

from spinham_ml.dft_backends.base import BaseDFTBackend, DFTConfigError


class DFTBackendRegistry:
    """Name-to-backend registry with strict duplicate registration."""

    def __init__(self) -> None:
        self._backends: dict[str, BaseDFTBackend] = {}

    def register(
        self, name: str, backend: BaseDFTBackend, *, replace: bool = False
    ) -> None:
        if not isinstance(name, str) or not name.strip():
            raise DFTConfigError("backend name must be non-empty")
        if not isinstance(backend, BaseDFTBackend):
            raise DFTConfigError("registered value must be a BaseDFTBackend")
        if name in self._backends and not replace:
            raise DFTConfigError(f"backend {name!r} is already registered")
        self._backends[name] = backend

    def get(self, name: str) -> BaseDFTBackend:
        try:
            return self._backends[name]
        except KeyError as exc:
            raise DFTConfigError(f"unknown DFT backend {name!r}") from exc

    def names(self) -> tuple[str, ...]:
        """Return registered names in sorted order."""
        return tuple(sorted(self._backends))
