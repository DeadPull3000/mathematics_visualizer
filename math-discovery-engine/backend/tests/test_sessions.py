"""Saved sessions: ownership, what may be saved, quotas, replay, and the migration of older databases."""

from __future__ import annotations

import sqlite3
import threading
from contextlib import closing

import pytest

from mde.config import settings
from mde.domains.registry import BUILTIN_PLUGINS
from mde.persistence import store

ALICE = {"X-Workspace-Key": "a" * 40}
BOB = {"X-Workspace-Key": "b" * 40}
BASE = "/api/v1/sessions"
K4 = {"domain": "graph", "request": {"input_type": "formula", "raw_data": "K_4"}, "label": "K4"}

# The schema of databases written before migrations existed.
OLD_SCHEMA = """
CREATE TABLE sessions (id TEXT PRIMARY KEY, title TEXT NOT NULL, created_at REAL NOT NULL, updated_at REAL NOT NULL);
CREATE TABLE explorations (id TEXT PRIMARY KEY, session_id TEXT NOT NULL, domain TEXT NOT NULL, input_type TEXT NOT NULL,
  raw_data TEXT NOT NULL, result_json TEXT NOT NULL, created_at REAL NOT NULL,
  FOREIGN KEY(session_id) REFERENCES sessions(id) ON DELETE CASCADE);
INSERT INTO sessions VALUES ('old', 'Old work', 1.0, 2.0);
INSERT INTO explorations VALUES ('e1', 'old', 'graph', 'edge_list', 'K_5', '{"nodes": [0]}', 2.0);
"""


@pytest.fixture(autouse=True)
def fresh_database(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "data_dir", tmp_path)
    return tmp_path


def _create(client, headers=ALICE, title="Work"):
    response = client.post(BASE, json={"title": title}, headers=headers)
    assert response.status_code == 201, response.text
    return response.json()["id"]


def _save(client, session_id, body=K4, headers=ALICE):
    return client.post(f"{BASE}/{session_id}/explorations", json=body, headers=headers)


def test_save_list_open_delete(client):
    session_id = _create(client)
    saved = _save(client, session_id)
    assert saved.status_code == 201, saved.text
    assert saved.json()["domain_version"] and saved.json()["mathcore_version"]

    listed = client.get(BASE, headers=ALICE).json()
    assert [(s["id"], s["exploration_count"], s["shared"]) for s in listed] == [(session_id, 1, False)]
    detail = client.get(f"{BASE}/{session_id}", headers=ALICE).json()
    assert detail["explorations"] == [saved.json()]

    # What was saved is a request the domain accepts, and computing it gives K4 again.
    replay = client.post("/api/v1/domains/graph", json=detail["explorations"][0]["request"])
    assert replay.status_code == 200 and replay.json()["metadata"]["num_edges"] == 6

    one = f"{BASE}/{session_id}/explorations/{saved.json()['id']}"
    assert client.delete(one, headers=ALICE).status_code == 204
    assert client.delete(one, headers=ALICE).status_code == 404
    assert client.delete(f"{BASE}/{session_id}", headers=ALICE).status_code == 204
    assert client.get(f"{BASE}/{session_id}", headers=ALICE).status_code == 404


def test_writing_needs_a_key(client):
    session_id = _create(client)
    assert client.post(BASE, json={"title": "x"}).status_code == 401
    assert _save(client, session_id, headers={}).status_code == 401
    assert client.delete(f"{BASE}/{session_id}").status_code == 401
    assert client.get(BASE).json() == []
    assert client.get(BASE, headers={"X-Workspace-Key": "short"}).status_code == 400


def test_other_workspaces_see_nothing(client):
    session_id = _create(client)
    exploration = _save(client, session_id).json()["id"]
    assert client.get(BASE, headers=BOB).json() == []
    assert client.get(f"{BASE}/{session_id}", headers=BOB).status_code == 404
    assert _save(client, session_id, headers=BOB).status_code == 404
    assert client.delete(f"{BASE}/{session_id}", headers=BOB).status_code == 404
    assert client.delete(f"{BASE}/{session_id}/explorations/{exploration}", headers=BOB).status_code == 404
    assert client.get(f"{BASE}/{session_id}", headers=ALICE).json()["exploration_count"] == 1


def test_only_the_hash_of_the_key_is_stored(client, fresh_database):
    _save(client, _create(client))
    with closing(sqlite3.connect(fresh_database / "explorations.db")) as conn:
        dump = "\n".join(conn.iterdump())
    assert ALICE["X-Workspace-Key"] not in dump


def test_unknown_session_is_not_created(client):
    # It used to be: the first save went to a new session called "default".
    assert _save(client, "default").status_code == 404
    assert client.get(BASE, headers=ALICE).json() == []


@pytest.mark.parametrize(
    ("domain", "request_body", "reason"),
    [
        ("nope", {}, "Unknown domain"),
        ("graph", {"input_type": "formula"}, "raw_data"),
        ("batch", {"num_samples": 20}, "seed"),
        ("tda", {"shape": "noisy_circle", "num_points": 50, "noise_level": 0.1}, "seed"),
    ],
)
def test_requests_that_cannot_be_replayed_are_refused(client, domain, request_body, reason):
    response = _save(client, _create(client), {"domain": domain, "request": request_body})
    assert response.status_code == 422
    assert reason in str(response.json()["detail"])


@pytest.mark.parametrize("plugin", BUILTIN_PLUGINS, ids=lambda p: p.id)
def test_every_domain_can_be_saved(client, plugin):
    request = dict(plugin.examples[0])
    if "seed" in plugin.input_model.model_fields:
        request["seed"] = 7
    response = _save(client, _create(client), {"domain": plugin.id, "request": request})
    assert response.status_code == 201, response.text
    plugin.input_model.model_validate(response.json()["request"])


def test_quotas(client, monkeypatch):
    monkeypatch.setattr(settings, "max_sessions", 1)
    monkeypatch.setattr(settings, "max_explorations", 1)
    session_id = _create(client)
    assert client.post(BASE, json={"title": "second"}, headers=ALICE).status_code == 409
    _create(client, headers=BOB)  # each workspace has its own quota
    assert _save(client, session_id).status_code == 201
    assert _save(client, session_id).status_code == 409


def test_concurrent_saves_respect_the_quota(monkeypatch):
    monkeypatch.setattr(settings, "max_explorations", 5)
    session_id = store.create_session("owner", "busy")["id"]
    outcomes = []

    def save():
        try:
            store.save_exploration("owner", session_id, domain="graph", request_json="{}", label="",
                                   domain_version="1", mathcore_version="1")
            outcomes.append("saved")
        except store.QuotaExceeded:
            outcomes.append("full")

    threads = [threading.Thread(target=save) for _ in range(12)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert sorted(outcomes) == ["full"] * 7 + ["saved"] * 5


def test_older_databases_keep_their_rows(client, fresh_database):
    path = fresh_database / "explorations.db"
    with closing(sqlite3.connect(path)) as conn:
        conn.executescript(OLD_SCHEMA)
    listed = client.get(BASE).json()  # no key: shared sessions are visible to everyone
    assert [(s["id"], s["title"], s["shared"], s["exploration_count"]) for s in listed] == [("old", "Old work", True, 1)]
    exploration = client.get(f"{BASE}/old", headers=BOB).json()["explorations"][0]
    assert exploration["request"] is None and exploration["domain"] == "graph"
    with closing(sqlite3.connect(path)) as conn:
        assert conn.execute("SELECT raw_data, result_json FROM explorations").fetchall() == [("K_5", '{"nodes": [0]}')]
        assert conn.execute("SELECT version_num FROM alembic_version").fetchone() == ("0002",)


def test_migrating_twice_changes_nothing(fresh_database):
    session_id = store.create_session("owner", "kept")["id"]
    store.migrate(store.db_path())
    assert store.get_session("owner", session_id)["title"] == "kept"
