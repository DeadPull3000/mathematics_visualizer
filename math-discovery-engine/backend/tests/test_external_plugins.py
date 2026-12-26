"""Domains from other installed packages: found by entry point, isolated when broken, and possible to turn off."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from importlib.metadata import EntryPoint
from pathlib import Path

import pytest

from mde.domains.external import ENTRY_POINT_GROUP, register_external
from mde.domains.registry import BUILTIN_PLUGINS, DomainRegistry

EXAMPLE = Path(__file__).parents[2] / "examples" / "mde-partitions"

BROKEN = """
from dataclasses import replace
from mde_partitions import PLUGIN

def outer():
    def compute(payload):
        return payload
    return compute

unpicklable = replace(PLUGIN, id="nested", compute=outer())
legacy = replace(PLUGIN, id="legacy", legacy_path="/api/legacy")
stolen = replace(PLUGIN, id="graph")
pair = [replace(PLUGIN, id="first"), replace(PLUGIN, id="second")]
not_a_plugin = [42]
no_model = replace(PLUGIN, id="no-model", examples=(), result_model=dict)
"""


@pytest.fixture
def packages(tmp_path, monkeypatch):
    (tmp_path / "broken_plugins.py").write_text(BROKEN, encoding="utf-8")
    (tmp_path / "exits.py").write_text("raise SystemExit(3)", encoding="utf-8")
    monkeypatch.syspath_prepend(str(tmp_path))
    monkeypatch.syspath_prepend(str(EXAMPLE / "src"))
    yield
    for name in ("broken_plugins", "exits", "mde_partitions"):
        sys.modules.pop(name, None)


def entry(value: str) -> EntryPoint:
    return EntryPoint(name=value.replace(":", "-"), value=value, group=ENTRY_POINT_GROUP)


def test_the_example_plugin_registers_and_computes(packages):
    registry = DomainRegistry(BUILTIN_PLUGINS)
    assert register_external(registry.register, [entry("mde_partitions:PLUGIN")]) == ["partitions"]
    plugin = registry.get("partitions")
    result = plugin.compute(plugin.input_model(n=100))
    assert result.partitions == "190569292"  # OEIS A000041
    assert result.distinct_parts == result.odd_parts == "444793"  # OEIS A000009
    assert registry.manifest("partitions").workspace.label == "Integer Partitions"
    small = [plugin.compute(plugin.input_model(n=n)) for n in range(8)]
    assert [int(r.partitions) for r in small] == [1, 1, 2, 3, 5, 7, 11, 15]
    assert [int(r.distinct_parts) for r in small] == [1, 1, 1, 2, 2, 3, 4, 5]


@pytest.mark.parametrize(
    ("value", "reason"),
    [
        ("broken_plugins:unpicklable", "module level"),
        ("broken_plugins:legacy", "legacy_path"),
        ("broken_plugins:stolen", "already registered"),
        ("broken_plugins:not_a_plugin", "not a DomainPlugin"),
        ("broken_plugins:no_model", "no-model"),
        ("broken_plugins:missing", "missing"),
        ("no_such_package:PLUGIN", "no_such_package"),
        ("exits:PLUGIN", "exits"),
    ],
)
def test_a_broken_plugin_is_logged_and_left_out(packages, caplog, value, reason):
    registry = DomainRegistry(BUILTIN_PLUGINS)
    before = registry.manifests()
    assert register_external(registry.register, [entry(value), entry("mde_partitions:PLUGIN")]) == ["partitions"]
    assert registry.manifests()[: len(before)] == before and len(registry) == len(before) + 1
    assert reason in caplog.text


def test_an_entry_point_may_name_several_domains(packages):
    registry = DomainRegistry()
    assert register_external(registry.register, [entry("broken_plugins:pair")]) == ["first", "second"]


SERVE = """
import json, sys
from fastapi.testclient import TestClient
from mde.app import app
from mde import openapi
with TestClient(app) as client:
    computed = client.post("/api/v1/domains/partitions", json={"n": 5})
    ids = [m["id"] for m in client.get("/api/v1/domains").json()]
print(json.dumps({"status": computed.status_code, "body": computed.json(), "ids": ids}))
"""


def _run(tmp_path, code, **env):
    installed = tmp_path / "mde_partitions-0.1.0.dist-info"
    installed.mkdir(exist_ok=True)
    (installed / "METADATA").write_text("Metadata-Version: 2.1\nName: mde-partitions\nVersion: 0.1.0\n")
    (installed / "entry_points.txt").write_text(f"[{ENTRY_POINT_GROUP}]\npartitions = mde_partitions:PLUGIN\n")
    path = os.pathsep.join([str(tmp_path), str(EXAMPLE / "src")])
    done = subprocess.run(
        [sys.executable, "-c", code], capture_output=True, text=True, encoding="utf-8", timeout=300, cwd=tmp_path,
        env=os.environ | {"PYTHONPATH": path, "MDE_WORKERS": "0", "PYTHONIOENCODING": "utf-8"} | env,
    )
    assert done.returncode == 0, done.stderr
    return done.stdout


def test_an_installed_plugin_is_served(tmp_path):
    answer = json.loads(_run(tmp_path, SERVE).splitlines()[-1])
    assert answer["status"] == 200 and answer["body"]["partitions"] == "7"
    assert answer["ids"] == [p.id for p in BUILTIN_PLUGINS] + ["partitions"]


def test_plugins_can_be_turned_off(tmp_path):
    answer = json.loads(_run(tmp_path, SERVE, MDE_PLUGINS="false").splitlines()[-1])
    assert answer["status"] in (404, 405) and "partitions" not in answer["ids"]


def test_the_published_schema_ignores_installed_plugins(tmp_path):
    _run(tmp_path, "from mde.openapi import main; main(['schema.json'])")
    assert "/api/v1/domains/partitions" not in json.loads((tmp_path / "schema.json").read_text(encoding="utf-8"))["paths"]
