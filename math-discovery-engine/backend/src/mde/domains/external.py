"""
Third-party domains
===================
A package adds domains by declaring an entry point in the group
``mde.domains`` that names a `DomainPlugin`, or a list or tuple of them:

    [project.entry-points."mde.domains"]
    partitions = "mde_partitions:PLUGIN"

A package that cannot be imported, or whose plugin breaks a rule of the
contract, is logged and left out; the server starts without it. There is no
sandbox: an installed plugin runs with the server's rights.
"""

from __future__ import annotations

import logging
import pickle
from collections.abc import Callable, Iterable
from importlib.metadata import EntryPoint, entry_points

from mde.domains.contract import DomainPlugin

ENTRY_POINT_GROUP = "mde.domains"

log = logging.getLogger("math-engine.plugins")


def _load(entry: EntryPoint) -> list[DomainPlugin]:
    loaded = entry.load()
    plugins = [loaded] if isinstance(loaded, DomainPlugin) else list(loaded)
    for plugin in plugins:
        if not isinstance(plugin, DomainPlugin):
            raise TypeError(f"{entry.value} is a {type(plugin).__name__}, not a DomainPlugin")
        if plugin.legacy_path is not None:
            raise ValueError(f"domain {plugin.id!r} sets legacy_path, which is reserved for the engine's own old paths")
        try:
            pickle.dumps(plugin.compute)
        except Exception as exc:  # noqa: BLE001 - pickle raises several kinds
            raise ValueError(
                f"the compute function of {plugin.id!r} must be at module level, to run in a worker process"
            ) from exc
    return plugins


def register_external(register: Callable[[DomainPlugin], None], entries: Iterable[EntryPoint] | None = None) -> list[str]:
    """Register every third-party domain that loads and follows the rules. Returns their ids."""
    registered = []
    for entry in sorted(entry_points(group=ENTRY_POINT_GROUP) if entries is None else entries, key=lambda e: e.name):
        source = entry.dist.name if entry.dist is not None else entry.value
        try:
            plugins = _load(entry)
        except (Exception, SystemExit):  # a broken plugin must not take the engine down
            log.exception("Domain plugin %r from %s was not loaded", entry.name, source)
            continue
        for plugin in plugins:
            try:
                register(plugin)
            except Exception:  # noqa: BLE001 - e.g. an id that is already taken, or a schema that cannot be generated
                log.exception("Domain %r from %s was not registered", plugin.id, source)
            else:
                registered.append(plugin.id)
                log.info("Registered domain %r from %s", plugin.id, source)
    return registered
