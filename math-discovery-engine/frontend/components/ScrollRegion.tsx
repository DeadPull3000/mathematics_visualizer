import type { CSSProperties, ReactNode } from "react";

/** A box that scrolls. It has a name and a tab stop, so that it can be scrolled from the keyboard (WCAG 2.1.1). */
export function ScrollRegion({ label, style, children }: { label: string; style?: CSSProperties; children: ReactNode }) {
  return (
    // eslint-disable-next-line jsx-a11y/no-noninteractive-tabindex -- a scrollable region needs a tab stop
    <div role="region" aria-label={label} tabIndex={0} style={{ overflowY: "auto", ...style }}>
      {children}
    </div>
  );
}
