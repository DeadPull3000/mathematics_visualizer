"use client";

import type { Domain } from "@/types/domain";

const pill = {
  borderRadius: 6,
  fontSize: 10,
  fontWeight: 700,
  padding: "4px 10px",
  cursor: "pointer",
  display: "flex",
  alignItems: "center",
  gap: 6,
  transition: "all 0.2s ease",
} as const;

export interface TopBarProps {
  domain: Domain;
  presentation: boolean;
  onOpenCurriculum: () => void;
  onTogglePresentation: () => void;
  /** Copies a link to the result on screen; undefined when there is none. */
  onShare?: () => void;
  /** What became of the last share. */
  shareNotice: string;
}

export function TopBar({ domain, presentation, onOpenCurriculum, onTogglePresentation, onShare, shareNotice }: TopBarProps) {
  return (
    <header
      style={{
        background: "#1C1F21",
        borderBottom: "1px solid #2C3133",
        padding: "0 24px",
        height: 52,
        display: "flex",
        alignItems: "center",
        justifyContent: "space-between",
        flexShrink: 0,
      }}
    >
      <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
        <span aria-hidden="true" style={{ fontSize: 20, lineHeight: 1 }}>𝕄</span>
        <h1 style={{ color: "#E6E4DF", fontSize: 13, fontWeight: 700, letterSpacing: "0.04em", fontFamily: "'Georgia', serif", margin: 0 }}>
          Visual Mathematical Discovery Engine
        </h1>
      </div>
      <div style={{ display: "flex", alignItems: "center", gap: 14 }}>
        <span role="status" style={{ color: "#8FA698", fontSize: 11 }}>
          {shareNotice}
        </span>
        <button
          id="share-btn"
          type="button"
          onClick={onShare}
          disabled={!onShare}
          style={{
            ...pill,
            background: "#2C313380",
            border: "1px solid #2C3133",
            color: onShare ? "#E6E4DF" : "#989C9E",
            cursor: onShare ? "pointer" : "not-allowed",
          }}
          title={onShare ? "Copy a link that computes this result again" : "Compute something to share it"}
        >
          <span aria-hidden="true">🔗</span>
          <span>SHARE</span>
        </button>
        <button
          id="curriculum-btn"
          type="button"
          onClick={onOpenCurriculum}
          aria-haspopup="dialog"
          style={{ ...pill, background: "linear-gradient(135deg, #D19E4A25, #D19E4A10)", border: "1px solid #D19E4A", color: "#D19E4A" }}
          title="Open interactive guided curriculum laboratories and scenarios"
        >
          <span aria-hidden="true">🎓</span>
          <span>GUIDED LABS</span>
        </button>
        <button
          id="presentation-btn"
          type="button"
          onClick={onTogglePresentation}
          aria-pressed={presentation}
          style={{
            ...pill,
            background: presentation ? "#E2806A" : "#2C313380",
            border: `1px solid ${presentation ? "#E2806A" : "#2C3133"}`,
            color: presentation ? "#141617" : "#E6E4DF",
          }}
          title="Toggle distraction-free lecture presentation mode"
        >
          <span aria-hidden="true">📽️</span>
          <span>{presentation ? "EXIT LECTURE" : "LECTURE MODE"}</span>
        </button>
        <span style={{ color: "#A3A7A9", fontSize: 11 }}>
          Domain: <span style={{ color: domain.color, fontWeight: 600 }}>{domain.label}</span>
        </span>
      </div>
    </header>
  );
}

export interface PresentationBarProps {
  domain: Domain;
  domains: Domain[];
  onSelect: (domain: Domain) => void;
  onExit: () => void;
}

export function PresentationBar({ domain, domains, onSelect, onExit }: PresentationBarProps) {
  return (
    <div
      style={{
        background: "#16191B",
        border: "1px solid #E2806A",
        borderRadius: 10,
        padding: "10px 18px",
        display: "flex",
        alignItems: "center",
        justifyContent: "space-between",
        flexWrap: "wrap",
        gap: 12,
      }}
    >
      <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
        <span style={{ color: "#E07A5F", fontWeight: 700, fontSize: 12, letterSpacing: "0.08em" }}>LECTURE MODE:</span>
        <span style={{ color: domain.color, fontWeight: 700, fontSize: 13, fontFamily: "'Georgia', serif" }}>{domain.label}</span>
      </div>
      <nav aria-label="Switch domain" style={{ display: "flex", gap: 6, flexWrap: "wrap" }}>
        {domains.map((d) => (
          <button
            key={d.id}
            type="button"
            onClick={() => onSelect(d)}
            aria-current={domain.id === d.id ? "true" : undefined}
            style={{
              background: domain.id === d.id ? d.color : "#2C313360",
              color: domain.id === d.id ? "#141617" : "#E6E4DF",
              border: "1px solid #2C3133",
              borderRadius: 4,
              padding: "3px 8px",
              fontSize: 10,
              fontWeight: 700,
              cursor: "pointer",
            }}
          >
            <span aria-hidden="true">{d.icon}</span> {d.label}
          </button>
        ))}
        <button
          type="button"
          onClick={onExit}
          style={{
            background: "#E2806A",
            border: "none",
            borderRadius: 4,
            color: "#141617",
            padding: "3px 8px",
            fontSize: 10,
            fontWeight: 700,
            cursor: "pointer",
            marginLeft: 8,
          }}
        >
          Exit lecture mode
        </button>
      </nav>
    </div>
  );
}
