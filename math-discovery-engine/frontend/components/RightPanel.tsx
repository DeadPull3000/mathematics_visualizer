"use client";

import { ExportMenu } from "@/components/ExportMenu";
import { SessionVault, type SessionVaultProps } from "@/components/SessionVault";

export interface RightPanelProps extends SessionVaultProps {
  isOpen: boolean;
  setIsOpen: (v: boolean) => void;
  history: { id: string; type: "genesis" | "cut"; detail: string }[];
}

export function RightPanel({
  isOpen,
  setIsOpen,
  history,
  current,
  domains,
  onOpen,
}: RightPanelProps) {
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

          <ExportMenu current={current} domains={domains} />
          <SessionVault current={current} domains={domains} onOpen={onOpen} />
        </div>
      )}
    </div>
  );
}
export default RightPanel;
