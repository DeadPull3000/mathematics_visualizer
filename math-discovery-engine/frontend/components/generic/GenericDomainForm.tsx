"use client";

import React, { useId, useState } from "react";

import type { DomainManifest } from "@/lib/api";
import { choices, describeProperty, primaryType, resolve, type JsonSchema } from "./schema";

export interface GenericDomainFormProps {
  manifest: DomainManifest;
  color: string;
  value: Record<string, unknown>;
  onChange: (value: Record<string, unknown>) => void;
}

const field: React.CSSProperties = {
  width: "100%",
  background: "#111315",
  border: "1px solid #2C3133",
  borderRadius: 6,
  color: "#E6E4DF",
  fontSize: 13,
  padding: "8px 10px",
  boxSizing: "border-box",
};

/**
 * A form for any domain, built from its input JSON Schema: selects for enums,
 * number inputs with the schema's bounds, checkboxes, and text areas for long
 * strings and for arrays or objects (edited as JSON).
 */
export function GenericDomainForm({ manifest, color, value, onChange }: GenericDomainFormProps) {
  const root = manifest.input_schema as JsonSchema;
  const required = new Set(root.required ?? []);
  const examples = (manifest.examples ?? []) as Record<string, unknown>[];
  // Choosing an example remounts the fields, so JSON fields re-read their text from the new value.
  const [generation, setGeneration] = useState(0);

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 14 }}>
      <p style={{ color: "#989C9E", fontSize: 12, lineHeight: 1.6, margin: 0 }}>{manifest.summary}</p>
      {examples.length > 0 && (
        <div
          role="group"
          aria-labelledby="generic-examples-label"
          style={{ display: "flex", gap: 6, flexWrap: "wrap", alignItems: "center" }}
        >
          <span id="generic-examples-label" style={{ color: "#989C9E", fontSize: 11 }}>
            Examples:
          </span>
          {examples.map((example, i) => (
            <button
              key={i}
              type="button"
              onClick={() => {
                onChange({ ...example });
                setGeneration((g) => g + 1);
              }}
              style={{
                background: "transparent",
                border: `1px solid ${color}80`,
                borderRadius: 4,
                color,
                cursor: "pointer",
                fontSize: 11,
                padding: "3px 8px",
              }}
            >
              {exampleLabel(example, i, root)}
            </button>
          ))}
        </div>
      )}
      {Object.entries(root.properties ?? {}).map(([key, raw]) => (
        <SchemaField
          key={`${key}-${generation}`}
          {...describeProperty(key, raw)}
          schema={resolve(raw, root)}
          required={required.has(key)}
          value={value[key]}
          onChange={(v) => onChange({ ...value, [key]: v })}
        />
      ))}
    </div>
  );
}

/** The example's first short free-text value (enum fields such as input_type say nothing), or its number. */
function exampleLabel(example: Record<string, unknown>, index: number, root: JsonSchema): string {
  const text = Object.entries(example).find(([key, v]) => {
    const property = root.properties?.[key];
    const isChoice = property !== undefined && choices(resolve(property, root)) !== null;
    return !isChoice && typeof v === "string" && v.length > 0 && v.length <= 24 && !v.includes("\n");
  })?.[1];
  return typeof text === "string" ? text : `Example ${index + 1}`;
}

interface SchemaFieldProps {
  label: string;
  description?: string;
  schema: JsonSchema;
  required: boolean;
  value: unknown;
  onChange: (value: unknown) => void;
}

function SchemaField({ label, description, schema, required, value, onChange }: SchemaFieldProps) {
  const id = useId();
  const options = choices(schema);
  const type = primaryType(schema);
  let control: React.ReactNode;

  if (options) {
    control = (
      <select id={id} value={String(value ?? "")} onChange={(e) => onChange(e.target.value)} style={field}>
        {options.map((option) => (
          <option key={String(option)} value={String(option)}>
            {String(option)}
          </option>
        ))}
      </select>
    );
  } else if (type === "integer" || type === "number") {
    control = (
      <input
        id={id}
        type="number"
        value={typeof value === "number" ? value : ""}
        min={schema.minimum ?? schema.exclusiveMinimum}
        max={schema.maximum ?? schema.exclusiveMaximum}
        step={type === "integer" ? 1 : "any"}
        onChange={(e) => onChange(e.target.value === "" ? undefined : Number(e.target.value))}
        style={field}
      />
    );
  } else if (type === "boolean") {
    control = <input id={id} type="checkbox" checked={value === true} onChange={(e) => onChange(e.target.checked)} />;
  } else if (type === "string") {
    const long = (schema.maxLength ?? 0) > 200;
    control = long ? (
      <textarea
        id={id}
        value={typeof value === "string" ? value : ""}
        onChange={(e) => onChange(e.target.value)}
        rows={6}
        spellCheck={false}
        style={{ ...field, fontFamily: "'Courier New', monospace", resize: "vertical" }}
      />
    ) : (
      <input id={id} type="text" value={typeof value === "string" ? value : ""} onChange={(e) => onChange(e.target.value)} style={field} />
    );
  } else {
    control = <JsonField id={id} value={value} onChange={onChange} />;
  }

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 6 }}>
      <label htmlFor={id} style={{ color: "#E6E4DF", fontSize: 12, fontWeight: 600 }}>
        {label}
        {required && <span aria-hidden="true" style={{ color: "#E2806A" }}> *</span>}
      </label>
      {control}
      {description && <span style={{ color: "#989C9E", fontSize: 11 }}>{description}</span>}
    </div>
  );
}

/** Arrays and objects are edited as JSON; the value only changes while the text parses. */
function JsonField({ id, value, onChange }: { id: string; value: unknown; onChange: (value: unknown) => void }) {
  const [text, setText] = useState(() => JSON.stringify(value ?? null, null, 2));
  const [error, setError] = useState<string | null>(null);
  return (
    <>
      <textarea
        id={id}
        value={text}
        rows={5}
        spellCheck={false}
        aria-invalid={error !== null}
        onChange={(e) => {
          setText(e.target.value);
          try {
            onChange(JSON.parse(e.target.value));
            setError(null);
          } catch {
            setError("Not valid JSON yet.");
          }
        }}
        style={{ ...field, fontFamily: "'Courier New', monospace", resize: "vertical" }}
      />
      {error && <span role="alert" style={{ color: "#E2806A", fontSize: 11 }}>{error}</span>}
    </>
  );
}
