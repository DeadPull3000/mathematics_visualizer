/** The small subset of JSON Schema that Pydantic emits for request and result models. */
export type JsonSchema = {
  type?: string | string[];
  title?: string;
  description?: string;
  enum?: unknown[];
  const?: unknown;
  default?: unknown;
  minimum?: number;
  maximum?: number;
  exclusiveMinimum?: number;
  exclusiveMaximum?: number;
  minLength?: number;
  maxLength?: number;
  items?: JsonSchema;
  properties?: Record<string, JsonSchema>;
  required?: string[];
  anyOf?: JsonSchema[];
  $ref?: string;
  $defs?: Record<string, JsonSchema>;
};

/** Follow a local "#/$defs/Name" reference. */
export function resolve(schema: JsonSchema, root: JsonSchema): JsonSchema {
  if (schema.$ref?.startsWith("#/$defs/")) {
    return root.$defs?.[schema.$ref.slice("#/$defs/".length)] ?? schema;
  }
  return schema;
}

/** Choices for an enum, a Literal, or an Optional[...] of either. */
export function choices(schema: JsonSchema): unknown[] | null {
  if (schema.enum) return schema.enum;
  if (schema.anyOf) {
    const values = schema.anyOf.flatMap((s) => s.enum ?? (s.const !== undefined ? [s.const] : []));
    return values.length ? values : null;
  }
  return null;
}

export function primaryType(schema: JsonSchema): string | undefined {
  if (Array.isArray(schema.type)) return schema.type.find((t) => t !== "null");
  if (schema.type) return schema.type;
  return schema.anyOf?.map((s) => s.type).find((t): t is string => typeof t === "string" && t !== "null");
}

/** The example's values on top of the schema's defaults. */
export function initialValues(schema: JsonSchema, example: Record<string, unknown> | undefined): Record<string, unknown> {
  const values: Record<string, unknown> = {};
  for (const [key, property] of Object.entries(schema.properties ?? {})) {
    if (property.default !== undefined) values[key] = property.default;
  }
  return { ...values, ...(example ?? {}) };
}

const SUPERSCRIPTS: Record<string, string> = {
  "0": "⁰", "1": "¹", "2": "²", "3": "³", "4": "⁴", "5": "⁵", "6": "⁶", "7": "⁷", "8": "⁸", "9": "⁹", "-": "⁻",
};

/** Plain-text rendering of the LaTeX that sympy prints for polynomials. */
export function latexToText(latex: string): string {
  return latex
    .replace(/\\left\(/g, "(")
    .replace(/\\right\)/g, ")")
    .replace(/\^\{([-\d]+)\}/g, (_, power: string) => [...power].map((c) => SUPERSCRIPTS[c] ?? c).join(""))
    .replace(/\^(\d)/g, (_, digit: string) => SUPERSCRIPTS[digit])
    .replace(/\\cdot/g, "·")
    .replace(/\\/g, "");
}

/**
 * A property's label and help text. Its own title and description win; a referenced model's title
 * names the model, not the field, so the field name is humanised instead ("spanning_trees" -> "Spanning trees").
 */
export function describeProperty(name: string, property: JsonSchema): { label: string; description?: string } {
  const humanised = name.replace(/_/g, " ").replace(/^./, (c) => c.toUpperCase());
  const ownTitle = property.$ref || property.anyOf ? undefined : property.title;
  return { label: ownTitle ?? humanised, description: property.description };
}
