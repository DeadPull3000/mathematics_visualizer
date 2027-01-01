/**
 * Compile-time drift check between the hand-written response types in
 * lib/api.ts and the schemas generated from the backend (lib/generated/api.ts).
 *
 * The UI relies on response types narrower than some backend models declare
 * (for instance `KnotNode[]` where the backend says "list of objects"), so
 * those stay hand-written. What must not drift is the set of field names: a
 * field the backend adds, renames or removes makes `npm run typecheck` fail
 * here, naming the type and the field.
 *
 * This module only declares types; nothing imports it at run time.
 */

import type * as Api from "@/lib/api";
import type { Schemas } from "@/lib/api";

/** Fields only the client adds (see apiFetch). */
type ClientOnly = "_cacheStatus" | "_latencyMs";

type MissingFromClient<Hand, Gen> = Exclude<keyof Gen, keyof Hand>;
type UnknownToServer<Hand, Gen> = Exclude<keyof Hand, keyof Gen | ClientOnly>;

/** Resolves to `true`, or fails to compile with the offending field names in the error. */
type SameFields<Hand, Gen, Missing = MissingFromClient<Hand, Gen>, Unknown = UnknownToServer<Hand, Gen>> =
  [Missing, Unknown] extends [never, never] ? true : { missing_from_client: Missing; unknown_to_server: Unknown };

type Expect<T extends true> = T;

export type ResponseDrift = [
  Expect<SameFields<Api.MathResponse, Schemas["MathResponse"]>>,
  Expect<SameFields<Api.GraphMetadata, Schemas["GraphMetadata"]>>,
  Expect<SameFields<Api.TopologyMetadata, Schemas["TopologyMetadata"]>>,
  Expect<SameFields<Api.KnotResponse, Schemas["KnotResponse"]>>,
  Expect<SameFields<Api.ManifoldResponse, Schemas["ManifoldResponse"]>>,
  Expect<SameFields<Api.CircuitResponse, Schemas["CircuitResponse"]>>,
  Expect<SameFields<Api.AlgebraicResponse, Schemas["AlgebraicResponse"]>>,
  Expect<SameFields<Api.BatchResponse, Schemas["BatchResponse"]>>,
  Expect<SameFields<Api.TDAResponse, Schemas["TDAResponse"]>>,
  Expect<SameFields<Api.WLResponse, Schemas["WLResponse"]>>,
  Expect<SameFields<Api.OracleResponse, Schemas["OracleResponse"]>>,
  Expect<SameFields<Api.NarratorResponse, Schemas["NarratorResponse"]>>,
  Expect<SameFields<Api.GNNInspectResponse, Schemas["GNNInspectResponse"]>>,
  Expect<SameFields<Api.IharaPole, Schemas["IharaPole"]>>,
  Expect<SameFields<Api.IharaResponse, Schemas["IharaResponse"]>>,
  Expect<SameFields<Api.RicciEdge, Schemas["RicciEdge"]>>,
  Expect<SameFields<Api.RicciResponse, Schemas["RicciResponse"]>>,
  Expect<SameFields<Api.TropicalResponse, Schemas["TropicalResponse"]>>,
];
