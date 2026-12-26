"use client";

import { useState, useCallback } from "react";
import { Download } from "lucide-react";
import { MathRequest, exportToPython } from "@/lib/api";
import { SessionVault, type SessionVaultProps } from "@/components/SessionVault";

export interface RightPanelProps extends SessionVaultProps {
  isOpen: boolean;
  setIsOpen: (v: boolean) => void;
  history: { id: string; type: "genesis" | "cut"; detail: string }[];
  currentEdges: (string | number)[][];
}

export function RightPanel({
  isOpen,
  setIsOpen,
  history,
  currentEdges,
  current,
  domains,
  onOpen,
}: RightPanelProps) {
  const [isExporting, setIsExporting] = useState(false);

  const handleExport = useCallback(async () => {
    if (currentEdges.length === 0) return;
    setIsExporting(true);
    try {
      const rawData = currentEdges.map(([u, v]) => `${u} ${v}`).join("\n");
      const request: MathRequest = { input_type: "edge_list", raw_data: rawData };
      await exportToPython(request);
    } catch (err) {
      console.error("[Export] Failed:", err);
    } finally {
      setIsExporting(false);
    }
  }, [currentEdges]);

  return (
    <div
      style={{
        width: isOpen ? 280 : 44,
        minWidth: isOpen ? 280 : 44,
        flexShrink: 0,
        background: "#1C1F21",
        borderLeft: "1px solid #2C3133",
        transition: "width 0.25s ease, min-width 0.25s ease",
        overflow: "hidden",
        display: "flex",
        flexDirection: "column",
      }}
    >
      <button
        id="params-toggle-btn"
        type="button"
        aria-expanded={isOpen}
        onClick={() => setIsOpen(!isOpen)}
        title={isOpen ? "Collapse" : "Open the ledger and sessions"}
        style={{
          background: "transparent",
          border: "none",
          borderBottom: "1px solid #2C3133",
          color: "#989C9E",
          cursor: "pointer",
          padding: "14px",
          display: "flex",
          alignItems: "center",
          justifyContent: isOpen ? "space-between" : "center",
          gap: 8,
          transition: "color 0.15s",
          whiteSpace: "nowrap",
          overflow: "hidden",
          minHeight: 48,
        }}
        onMouseEnter={(e) => {
          (e.currentTarget as HTMLButtonElement).style.color = "#E6E4DF";
        }}
        onMouseLeave={(e) => {
          (e.currentTarget as HTMLButtonElement).style.color = "#989C9E";
        }}
      >
        {isOpen && (
          <span
            style={{
              fontSize: 10,
              fontWeight: 600,
              letterSpacing: "0.1em",
              color: "#989C9E",
              textTransform: "uppercase",
            }}
          >
            Ledger &amp; sessions
          </span>
        )}
        {!isOpen && <span className="sr-only">Ledger and sessions</span>}
        <span
          aria-hidden="true"
          style={{
            fontSize: 16,
            transform: isOpen ? "rotate(0deg)" : "rotate(180deg)",
            transition: "transform 0.25s",
          }}
        >
          ⟩
        </span>
      </button>

      {isOpen && (
        <div
          style={{
            padding: "20px 16px",
            display: "flex",
            flexDirection: "column",
            gap: 20,
            overflowY: "auto",
          }}
        >
          {/* ── Perturbation Ledger ──────────────────────────────────────── */}
          {history.length > 0 && (
            <div>
              <div
                style={{
                  display: "flex",
                  alignItems: "center",
                  justifyContent: "space-between",
                  marginBottom: 12,
                }}
              >
                <span
                  style={{
                    color: "#989C9E",
                    fontSize: 10,
                    fontWeight: 600,
                    letterSpacing: "0.1em",
                    textTransform: "uppercase",
                  }}
                >
                  ⊕ Perturbation Ledger
                </span>
                <button
                  id="export-python-btn"
                  onClick={handleExport}
                  disabled={isExporting || currentEdges.length === 0}
                  title="Export current graph state to a Python script"
                  style={{
                    display: "flex",
                    alignItems: "center",
                    gap: 5,
                    background: "transparent",
                    border: "1px solid #2C3133",
                    borderRadius: 6,
                    color: isExporting ? "#444" : "#989C9E",
                    cursor:
                      isExporting || currentEdges.length === 0
                        ? "not-allowed"
                        : "pointer",
                    fontSize: 9,
                    fontWeight: 600,
                    letterSpacing: "0.08em",
                    padding: "4px 8px",
                    textTransform: "uppercase",
                    transition: "color 0.15s, border-color 0.15s",
                  }}
                  onMouseEnter={(e) => {
                    if (!isExporting && currentEdges.length > 0) {
                      (e.currentTarget as HTMLButtonElement).style.color = "#E6E4DF";
                      (e.currentTarget as HTMLButtonElement).style.borderColor =
                        "#8FA698";
                    }
                  }}
                  onMouseLeave={(e) => {
                    (e.currentTarget as HTMLButtonElement).style.color = "#989C9E";
                    (e.currentTarget as HTMLButtonElement).style.borderColor =
                      "#2C3133";
                  }}
                >
                  <Download size={9} strokeWidth={2.5} />
                  {isExporting ? "Exporting…" : ".py"}
                </button>
              </div>
              <div style={{ display: "flex", flexDirection: "column", gap: 0 }}>
                {history.map((entry, i) => {
                  const isGenesis = entry.type === "genesis";
                  const color = isGenesis ? "#8FA698" : "#E2806A";
                  const isLast = i === history.length - 1;
                  return (
                    <div
                      key={entry.id}
                      style={{
                        display: "flex",
                        gap: 10,
                        alignItems: "flex-start",
                      }}
                    >
                      <div
                        style={{
                          display: "flex",
                          flexDirection: "column",
                          alignItems: "center",
                          flexShrink: 0,
                        }}
                      >
                        <div
                          style={{
                            width: 10,
                            height: 10,
                            borderRadius: "50%",
                            background: color,
                            flexShrink: 0,
                            boxShadow: `0 0 6px ${color}88`,
                            marginTop: 2,
                          }}
                        />
                        {!isLast && (
                          <div
                            style={{
                              width: 1,
                              flex: 1,
                              background: "#2C3133",
                              minHeight: 18,
                              marginTop: 2,
                            }}
                          />
                        )}
                      </div>
                      <div style={{ paddingBottom: isLast ? 0 : 14 }}>
                        <div
                          style={{
                            color,
                            fontSize: 10,
                            fontWeight: 700,
                            letterSpacing: "0.04em",
                            lineHeight: 1,
                          }}
                        >
                          {isGenesis ? "GENESIS" : "CUT"}
                        </div>
                        <div
                          style={{
                            color: "#989C9E",
                            fontSize: 9,
                            marginTop: 3,
                            lineHeight: 1.5,
                            fontFamily: "'Courier New', monospace",
                          }}
                        >
                          {entry.detail}
                        </div>
                      </div>
                    </div>
                  );
                })}
              </div>
            </div>
          )}

          <SessionVault current={current} domains={domains} onOpen={onOpen} />
        </div>
      )}
    </div>
  );
}
export default RightPanel;
