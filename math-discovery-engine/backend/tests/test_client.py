"""The notebook client (math-discovery-engine/client) against a real server on a local port."""

from __future__ import annotations

import subprocess
import sys
import threading
import time
from pathlib import Path

import networkx as nx
import pytest
import uvicorn

from mde.app import create_app
from mde.domains.registry import domain_registry

CLIENT = Path(__file__).parents[2] / "client" / "src"
sys.path.insert(0, str(CLIENT))

import mde_client  # noqa: E402
from mde_client import Engine, EngineError  # noqa: E402

# Made by the web app (lib/share.ts) for C_6 in the saliency view. lib/share.test.ts holds a link made by this client.
WEB_LINK = "#s=1.FclBCoAgEEDRu_y16xaz7SAypJWQJqaEiHeP3vYNHMJRNJ8YCjIIKbdqa88eYb9LbJf-p691WhVhtQvTEBEevYJPW2d-"


@pytest.fixture(scope="module")
def engine(client):  # `client` has run the application's start-up: the job store and the runner are ready
    server = uvicorn.Server(uvicorn.Config(create_app(), host="127.0.0.1", port=0, log_level="warning", lifespan="off"))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    deadline = time.monotonic() + 30
    while not server.started:
        assert time.monotonic() < deadline and thread.is_alive()
        time.sleep(0.02)
    port = server.servers[0].sockets[0].getsockname()[1]
    yield Engine(f"http://127.0.0.1:{port}")
    server.should_exit = True
    thread.join(10)


def test_domains(engine):
    domains = engine.domains()
    assert list(domains) == [p.id for p in domain_registry]
    assert "<td" in domains._repr_html_() and "graph" in repr(domains)


def test_a_result_is_the_json_with_its_provenance(engine):
    result = engine.compute("graph", input_type="formula", raw_data="C_6")
    assert result["topology"]["betti_numbers"] == [1, 1, 0]
    assert set(result) == set(domain_registry.get("graph").result_model.model_fields)
    assert result.provenance["algorithm"]
    assert "betti numbers" in repr(result)
    html = result._repr_html_()
    assert "topology › betti numbers" in html and "[1, 1, 0]" in html


def test_a_networkx_graph_keeps_its_isolated_vertices(engine):
    graph = nx.path_graph(3)
    graph.add_node("alone")
    result = engine.compute("certificates", graph)
    connected = next(c for c in result["certificates"] if c["claim"] == "connected")
    assert not connected["holds"] and len(result["nodes"]) == 4
    with pytest.raises(ValueError, match="simple undirected"):
        engine.compute("graph", nx.DiGraph([(0, 1)]))
    with pytest.raises(ValueError, match="same text"):
        engine.compute("graph", nx.Graph([("1.5", 1.5)]))


def test_links_round_trip_and_keep_the_seed_of_a_sample(engine):
    sample = engine.compute("tda", shape="noisy_circle", num_points=30)
    link = sample.link("https://example.org/app/")
    assert link.startswith("https://example.org/app/#s=1.")
    again = engine.open(link)
    assert again["nodes"] == sample["nodes"] and again.request["seed"] == sample.provenance["seed"]


def test_it_opens_a_link_made_by_the_web_app(engine):
    result = engine.open("http://localhost:3000/" + WEB_LINK)
    assert result.domain == "graph" and result.request == {"input_type": "formula", "raw_data": "C_6"}
    assert result["metadata"]["num_edges"] == 6


@pytest.mark.parametrize("bad", ["", "http://x/#s=1.", "#s=2.abc", "#s=1.%%%", "https://example.org/"])
def test_damaged_links_are_refused(engine, bad):
    with pytest.raises(ValueError, match="share link"):
        engine.open(bad)


def test_a_link_cannot_decompress_without_bound():
    import base64
    import zlib

    deflate = zlib.compressobj(9, zlib.DEFLATED, -15)
    bomb = deflate.compress(b'{"d":"' + b"a" * 50_000_000 + b'","r":{}}') + deflate.flush()
    with pytest.raises(ValueError, match="share link"):
        mde_client._decode_link("#s=1." + base64.urlsafe_b64encode(bomb).decode())
    with pytest.raises(ValueError, match="too large"):
        mde_client._encode_link("graph", {"raw_data": "a" * 2_000_000})


def test_export(engine):
    assert "Graph([vertices, edges]" in engine.compute("graph", nx.cycle_graph(4)).export("sage")
    with pytest.raises(EngineError, match="no sage export") as refused:
        engine.compute("knot", formula="T_3_2").export("sage")
    assert refused.value.status == 404


def test_jobs(engine):
    result = engine.compute("polynomials", nx.petersen_graph(), as_job=True)
    assert result["spanning_trees"] == "2000"
    with pytest.raises(EngineError, match="Expected T_p_q") as failed:
        engine.compute("knot", as_job=True, formula="unknot")
    assert failed.value.status == 400


def test_errors_carry_the_message(engine):
    with pytest.raises(EngineError, match="Expected T_p_q") as error:
        engine.compute("knot", formula="unknot")
    assert error.value.status == 400
    with pytest.raises(EngineError, match="num_points") as invalid:
        engine.compute("tda", num_points=10**9)
    assert invalid.value.status == 422
    with pytest.raises(EngineError, match="Is it running") as unreachable:
        Engine("http://127.0.0.1:9", timeout=5).domains()
    assert unreachable.value.status == 0
    with pytest.raises(ValueError, match="http"):
        Engine("file:///etc/passwd")


def test_the_table_escapes_labels(engine):
    graph = nx.Graph([("<script>alert(1)</script>", "b")])
    assert "<script>" not in engine.compute("graph", graph)._repr_html_()


def test_it_needs_only_the_standard_library():
    code = f"import sys; sys.path.insert(0, {str(CLIENT)!r}); import mde_client; print(mde_client.Engine())"
    done = subprocess.run([sys.executable, "-S", "-I", "-c", code], capture_output=True, text=True, timeout=60)
    assert done.returncode == 0, done.stderr
