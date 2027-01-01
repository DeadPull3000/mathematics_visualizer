"use client";

/**
 * Saved sessions: each keeps the requests behind results, and opening one computes it again. They belong to this
 * browser's workspace key (lib/workspace.ts).
 */

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState, type CSSProperties } from "react";

import {
  createSession,
  deleteExploration,
  deleteSession,
  errorMessage,
  getSession,
  listSessions,
  saveExploration,
  type ExplorationItem,
} from "@/lib/api";
import { isWorkspaceKey, setWorkspaceKey, workspaceKey } from "@/lib/workspace";
import { canonicalDomainId, type Domain } from "@/types/domain";

export interface Saveable {
  domainId: string;
  request: Record<string, unknown>;
  label: string;
}

export interface SessionVaultProps {
  /** The request behind the result on screen; null when there is none. */
  current: Saveable | null;
  domains: Domain[];
  onOpen: (saved: Saveable) => void;
}

const field: CSSProperties = {
  background: "#0F1113",
  border: "1px solid #2C3133",
  borderRadius: 6,
  color: "#E6E4DF",
  fontSize: 11,
  padding: "6px 8px",
  minWidth: 0,
};

const small = (enabled = true): CSSProperties => ({
  background: enabled ? "#2C3133" : "#1C1F21",
  border: "1px solid #2C3133",
  borderRadius: 6,
  color: enabled ? "#E6E4DF" : "#989C9E",
  cursor: enabled ? "pointer" : "not-allowed",
  fontSize: 10,
  fontWeight: 700,
  padding: "5px 8px",
});

const hint: CSSProperties = { color: "#989C9E", fontSize: 10, lineHeight: 1.5, margin: "4px 0" };

export function SessionVault({ current, domains, onOpen }: SessionVaultProps) {
  const client = useQueryClient();
  const [chosen, setChosen] = useState<string | null>(null);
  const [title, setTitle] = useState("");
  const [confirming, setConfirming] = useState(false);

  const sessions = useQuery({ queryKey: ["sessions"], queryFn: ({ signal }) => listSessions({ signal }) });
  const list = sessions.data ?? [];
  const active = list.find((s) => s.id === chosen) ?? list[0];
  const detail = useQuery({
    queryKey: ["session", active?.id],
    queryFn: ({ signal }) => getSession(active!.id, { signal }),
    enabled: active !== undefined,
  });

  const refresh = () =>
    Promise.all([
      client.invalidateQueries({ queryKey: ["sessions"] }),
      client.invalidateQueries({ queryKey: ["session"] }),
    ]);

  const create = useMutation({
    mutationFn: (name: string) => createSession(name),
    onSuccess: async (session) => {
      setTitle("");
      setChosen(session.id);
      await refresh();
    },
  });
  const save = useMutation({
    mutationFn: async (item: Saveable) => {
      const session = active ?? (await createSession("Laboratory Session"));
      setChosen(session.id);
      await saveExploration(session.id, { domain: item.domainId, request: item.request, label: item.label });
    },
    onSettled: refresh,
  });
  const remove = useMutation({
    mutationFn: (item: ExplorationItem) => deleteExploration(item.session_id, item.id),
    onSettled: refresh,
  });
  const removeSession = useMutation({
    mutationFn: (id: string) => deleteSession(id),
    onSettled: () => {
      setConfirming(false);
      return refresh();
    },
  });

  // The latest action's error, or what keeps the list from showing.
  const failed = [create, save, remove, removeSession]
    .filter((m) => m.isError)
    .sort((a, b) => b.submittedAt - a.submittedAt)[0];
  const error = failed?.error ?? sessions.error ?? detail.error;
  const domainOf = (item: ExplorationItem) => domains.find((d) => d.id === canonicalDomainId(item.domain));

  const submit = (event: React.FormEvent) => {
    event.preventDefault();
    if (title.trim()) create.mutate(title.trim());
  };

  return (
    <section aria-labelledby="vault-heading" style={{ display: "flex", flexDirection: "column", gap: 10 }}>
      <h3 id="vault-heading" style={{ color: "#989C9E", fontSize: 10, fontWeight: 600, letterSpacing: "0.1em", textTransform: "uppercase", margin: 0 }}>
        <span aria-hidden="true">◈</span> Session Vault
      </h3>

      <form onSubmit={submit} style={{ display: "flex", gap: 6 }}>
        <input
          type="text"
          value={title}
          maxLength={200}
          onChange={(e) => setTitle(e.target.value)}
          placeholder="Session title…"
          aria-label="New session title"
          style={{ ...field, flex: 1 }}
        />
        <button type="submit" disabled={!title.trim() || create.isPending} style={small(!!title.trim())}>
          NEW
        </button>
      </form>

      {active && (
        <select
          value={active.id}
          onChange={(e) => {
            setChosen(e.target.value);
            setConfirming(false);
          }}
          aria-label="Session"
          style={{ ...field, width: "100%", cursor: "pointer" }}
        >
          {list.map((s) => (
            <option key={s.id} value={s.id} style={{ background: "#1C1F21" }}>
              {s.title} ({s.exploration_count}){s.shared ? " · shared" : ""}
            </option>
          ))}
        </select>
      )}

      <button
        id="save-exploration-btn"
        type="button"
        onClick={() => current && save.mutate(current)}
        disabled={!current || save.isPending}
        style={{
          background: current ? "#D19E4A18" : "transparent",
          border: `1px solid ${current ? "#D19E4A" : "#2C3133"}`,
          borderRadius: 6,
          color: current ? "#D19E4A" : "#989C9E",
          cursor: current ? "pointer" : "not-allowed",
          fontSize: 10,
          fontWeight: 700,
          padding: "7px 10px",
          letterSpacing: "0.08em",
          textTransform: "uppercase",
        }}
      >
        {save.isPending ? "Saving…" : "Save this result"}
      </button>
      {!current && <p style={hint}>Compute something first: the vault keeps the input behind a result.</p>}
      <p role="status" style={{ ...hint, color: "#8FA698", margin: 0 }}>
        {save.isSuccess && save.variables === current ? "Saved." : ""}
      </p>

      {error && (
        <p role="alert" style={{ color: "#E2806A", fontSize: 11, margin: 0, whiteSpace: "pre-wrap" }}>
          {errorMessage(error)}
        </p>
      )}

      {active && detail.data?.explorations.length === 0 && <p style={hint}>Nothing saved in this session yet.</p>}
      {detail.data && detail.data.explorations.length > 0 && (
        <ul aria-label="Saved results" style={{ listStyle: "none", margin: 0, padding: 0, display: "flex", flexDirection: "column", gap: 8 }}>
          {detail.data.explorations.map((item) => {
            const domain = domainOf(item);
            const name = item.label || domain?.label || item.domain;
            const request = item.request;
            const newer = item.domain_version && domain?.manifest && domain.manifest.version !== item.domain_version;
            return (
              <li key={item.id} style={{ border: "1px solid #2C3133", borderRadius: 6, padding: 8 }}>
                <div style={{ color: "#E6E4DF", fontSize: 11, overflowWrap: "anywhere" }}>{name}</div>
                <div style={hint}>
                  {domain?.label ?? item.domain} · {new Date(item.created_at * 1000).toLocaleString()}
                  {!request && " · saved by an older version, without the input needed to open it"}
                  {request && !domain && " · this server does not have its domain"}
                  {newer && " · the algorithm has changed since, so the result may differ"}
                </div>
                <div style={{ display: "flex", gap: 6 }}>
                  {request && domain && (
                    <button
                      type="button"
                      aria-label={`Open ${name}`}
                      onClick={() => onOpen({ domainId: domain.id, request, label: item.label })}
                      style={small()}
                    >
                      Open
                    </button>
                  )}
                  <button
                    type="button"
                    aria-label={`Delete ${name}`}
                    disabled={remove.isPending}
                    onClick={() => remove.mutate(item)}
                    style={{ ...small(), background: "transparent" }}
                  >
                    Delete
                  </button>
                </div>
              </li>
            );
          })}
        </ul>
      )}

      {active && (
        <button
          type="button"
          onClick={() => (confirming ? removeSession.mutate(active.id) : setConfirming(true))}
          onBlur={() => setConfirming(false)}
          disabled={removeSession.isPending}
          style={{ ...small(), background: "transparent", color: confirming ? "#E2806A" : "#989C9E", alignSelf: "flex-start" }}
        >
          {confirming
            ? `Delete “${active.title}” and its ${active.exploration_count} saved result${active.exploration_count === 1 ? "" : "s"}?`
            : "Delete session"}
        </button>
      )}

      <WorkspaceKey onChange={() => void refresh()} />
    </section>
  );
}

/** Lets the user carry the workspace to another browser: there are no accounts to sign in to. */
function WorkspaceKey({ onChange }: { onChange: () => void }) {
  const [key, setKey] = useState("");
  const [shown, setShown] = useState<string | null>(null);
  const valid = isWorkspaceKey(key.trim());
  const use = (event: React.FormEvent) => {
    event.preventDefault();
    if (!valid) return;
    setWorkspaceKey(key.trim());
    setKey("");
    setShown(null);
    onChange();
  };
  return (
    <details>
      <summary style={{ color: "#989C9E", cursor: "pointer", fontSize: 10 }}>Use this workspace in another browser</summary>
      <p style={hint}>
        Your sessions belong to a key kept in this browser. Anyone who has the key can open and delete them, and if
        you lose it they cannot be reached again.
      </p>
      <button type="button" aria-expanded={shown !== null} onClick={() => setShown(shown ? null : workspaceKey())} style={small()}>
        {shown ? "Hide key" : "Show key"}
      </button>
      {shown && <code style={{ display: "block", fontSize: 10, color: "#E6E4DF", overflowWrap: "anywhere", margin: "6px 0" }}>{shown}</code>}
      <form onSubmit={use} style={{ display: "flex", gap: 6, marginTop: 8 }}>
        <input
          type="text"
          autoComplete="off"
          spellCheck={false}
          value={key}
          onChange={(e) => setKey(e.target.value)}
          placeholder="Key from another browser"
          aria-label="Workspace key from another browser"
          style={{ ...field, flex: 1 }}
        />
        <button type="submit" disabled={!valid} style={small(valid)}>
          Use
        </button>
      </form>
      <p style={hint}>Using another key hides this one&apos;s sessions here: copy this key first if you need them.</p>
    </details>
  );
}
