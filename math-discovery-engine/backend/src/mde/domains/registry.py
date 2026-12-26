"""
Domain Registry
===============
The set of domains the engine serves. Built-in domains are registered here,
explicitly; the routes, the cache policy and GET /api/v1/domains are all
derived from this registry, so adding a domain means writing one plugin
module and adding it to ``BUILTIN_PLUGINS``.

Other installed packages can add domains too, through entry points in the
group ``mde.domains`` (see mde.domains.external). They are registered after
the built-in ones and can neither replace them nor stop the server starting.
"""

from __future__ import annotations

from collections.abc import Iterable, Iterator

from mde.config import settings
from mde.domains import (
    batch,
    certificates,
    circuit,
    frontiers,
    gnn,
    graph,
    isomorphism,
    knot,
    oracle,
    polynomials,
    surface,
    tda,
    variety,
)
from mde.domains.contract import DomainManifest, DomainPlugin
from mde.domains.external import register_external

BUILTIN_PLUGINS: tuple[DomainPlugin, ...] = (
    graph.PLUGIN,
    surface.PLUGIN,
    knot.PLUGIN,
    circuit.PLUGIN,
    variety.PLUGIN,
    batch.PLUGIN,
    tda.PLUGIN,
    isomorphism.PLUGIN,
    polynomials.PLUGIN,
    certificates.PLUGIN,
    oracle.PLUGIN,
    gnn.PLUGIN,
    *frontiers.PLUGINS,
)


class DomainRegistry:
    """Domains by id, in registration order. Ids and legacy paths must be unique."""

    def __init__(self, plugins: Iterable[DomainPlugin] = ()) -> None:
        self._plugins: dict[str, DomainPlugin] = {}
        self._manifests: dict[str, DomainManifest] = {}
        for plugin in plugins:
            self.register(plugin)

    def register(self, plugin: DomainPlugin) -> None:
        if plugin.id in self._plugins:
            raise ValueError(f"Domain {plugin.id!r} is already registered.")
        if plugin.legacy_path is not None and plugin.legacy_path in self.legacy_successors():
            raise ValueError(f"Legacy path {plugin.legacy_path!r} is already served by another domain.")
        # Schemas are generated once: they cannot change while the process runs. First, because it can fail.
        self._manifests[plugin.id] = plugin.manifest()
        self._plugins[plugin.id] = plugin

    def get(self, domain_id: str) -> DomainPlugin | None:
        return self._plugins.get(domain_id)

    def manifest(self, domain_id: str) -> DomainManifest | None:
        return self._manifests.get(domain_id)

    def manifests(self) -> list[DomainManifest]:
        return list(self._manifests.values())

    def __iter__(self) -> Iterator[DomainPlugin]:
        return iter(self._plugins.values())

    def __len__(self) -> int:
        return len(self._plugins)

    def legacy_successors(self) -> dict[str, str]:
        """Legacy path -> its /api/v1 successor."""
        return {p.legacy_path: p.endpoint for p in self._plugins.values() if p.legacy_path is not None}


domain_registry = DomainRegistry(BUILTIN_PLUGINS)
if settings.plugins:
    register_external(domain_registry.register)
