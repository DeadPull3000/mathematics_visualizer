"use client";

/**
 * The workbench. State lives in one reducer (state/workbench.ts); what differs between domains (labels, the
 * input panel, how to build the request) is looked up by renderer kind in components/workbench/registry.tsx;
 * computations run through TanStack Query (hooks/useCompute.ts), so they can be cancelled and retried as jobs.
 */

import { useCallback, useMemo, useReducer } from "react";

import { CurriculumModal } from "@/components/CurriculumModal";
import { Microscope } from "@/components/Microscope";
import { ProvenancePanel } from "@/components/ProvenancePanel";
import { RightPanel } from "@/components/RightPanel";
import { Sidebar } from "@/components/Sidebar";
import { initialValues, type JsonSchema } from "@/components/generic/schema";
import { ActionBar } from "@/components/workbench/ActionBar";
import { PanelBoundary } from "@/components/workbench/PanelBoundary";
import { featureFor, graphRequestBody, seedFrom, surfaceRequestBody } from "@/components/workbench/registry";
import { PresentationBar, TopBar } from "@/components/workbench/TopBar";
import { useBatchTools } from "@/hooks/useBatchTools";
import { useCompute } from "@/hooks/useCompute";
import { useDomains } from "@/hooks/useDomains";
import { useSharedLink } from "@/hooks/useSharedLink";
import type { InputType } from "@/lib/api";
import { graphBody } from "@/lib/graph-text";
import {
  computationLabel,
  edgesAfterCut,
  initialState,
  replayRequest,
  slotFor,
  workbenchReducer,
  type ViewMode,
} from "@/state/workbench";
import { canonicalDomainId, PLACEHOLDER_DOMAIN, type Domain } from "@/types/domain";

/** The selected domain, once the manifests are in; the placeholder graph domain until then. */
function resolveDomain(domains: Domain[], id: string): Domain {
  return domains.find((d) => d.id === id) ?? (id === PLACEHOLDER_DOMAIN.id ? PLACEHOLDER_DOMAIN : domains[0] ?? PLACEHOLDER_DOMAIN);
}

/** A saved or shared request to show. */
interface OpenTarget {
  domainId: string;
  request: Record<string, unknown>;
  label?: string;
  viewMode?: ViewMode;
}

export default function HomePage() {
  const domainList = useDomains();
  const [state, dispatch] = useReducer(workbenchReducer, initialState);
  const domain = resolveDomain(domainList.domains, state.domainId);
  const feature = featureFor(domain.renderer);
  const compute = useCompute(dispatch);
  const batch = useBatchTools(dispatch, state.results.dataset);
  const { run, cancel } = compute;

  const fail = useCallback((error: unknown) => {
    dispatch({ type: "computeFailed", failure: { message: error instanceof Error ? error.message : String(error), status: 0 } });
  }, []);

  const { stopStream } = batch;
  const { domains } = domainList;
  const { inputs } = state;
  const openRequest = useCallback(
    ({ domainId, request, label, viewMode }: OpenTarget) => {
      const target = domains.find((d) => d.id === canonicalDomainId(domainId));
      if (!target) {
        fail(new Error(`This server has no domain called “${domainId}”.`));
        return;
      }
      stopStream();
      const { restore, transform } = featureFor(target.renderer);
      const cut = request.deleted_nodes;
      dispatch({
        type: "openRequest",
        domainId: target.id,
        inputs: restore(request, inputs),
        deletedSurfaceNodes: Array.isArray(cut) ? cut.filter((n): n is number => typeof n === "number") : [],
        viewMode,
      });
      // The request itself is computed, not one rebuilt from the inputs, which may not show all of it.
      run({ domain: target, slot: slotFor(target.renderer), body: request, ledger: label || `Opened: ${target.label}`, transform, keep: true });
    },
    [domains, inputs, run, fail, stopStream]
  );
  const link = useSharedLink(domainList.status === "ready", openRequest, fail);
  const { clear: clearLink } = link;

  const handleOpenSaved = useCallback(
    (saved: OpenTarget) => {
      clearLink();
      openRequest(saved);
    },
    [clearLink, openRequest]
  );

  const handleCompute = useCallback(() => {
    clearLink();
    try {
      const request = feature.request(state, domain);
      run({ domain, slot: slotFor(domain.renderer), transform: feature.transform, ...request });
    } catch (error) {
      fail(error); // incomplete input: the request builder says what is missing
    }
  }, [feature, state, domain, run, fail, clearLink]);

  const handleSelect = useCallback(
    (next: Domain) => {
      cancel();
      clearLink();
      stopStream();
      const genericInput = next.manifest
        ? initialValues(next.manifest.input_schema as JsonSchema, next.manifest.examples?.[0] as Record<string, unknown>)
        : undefined;
      dispatch({ type: "selectDomain", domainId: next.id, genericInput });
    },
    [cancel, clearLink, stopStream]
  );

  const handleEdgeCut = useCallback(
    (source: string | number, target: string | number) => {
      const remaining = edgesAfterCut(state.graph.currentEdges, String(source), String(target));
      if (!remaining) return; // refuse to cut the last edge
      clearLink();
      dispatch({ type: "edgeCut", source: String(source), target: String(target), now: Date.now() });
      run({
        domain,
        slot: "graph-3d",
        body: graphBody(state.results["graph-3d"]?.nodes ?? [], remaining),
        keep: true,
      });
    },
    [state.graph.currentEdges, state.results, domain, run, clearLink]
  );

  const handleSurfaceCut = useCallback(
    (nodeId: string | number) => {
      const id = Number(nodeId);
      if (Number.isNaN(id) || state.deletedSurfaceNodes.includes(id)) return;
      clearLink();
      dispatch({ type: "surfaceNodeCut", nodeId: id, now: Date.now() });
      const body = { ...surfaceRequestBody({ ...state, deletedSurfaceNodes: [...state.deletedSurfaceNodes, id] }) };
      run({ domain, slot: "surface-mesh", body, keep: true });
    },
    [state, domain, run, clearLink]
  );

  const handleScenario = useCallback(
    (scenarioDomain: string, inputType: InputType, rawData: string) => {
      const id = canonicalDomainId(scenarioDomain); // scenarios may use pre-v1 ids
      cancel();
      clearLink();
      dispatch({ type: "launchScenario", domainId: id, inputType, rawData });
      const target = resolveDomain(domainList.domains, id);
      if (id === "graph") {
        const body = graphRequestBody(
          { ...state.inputs, graph: { ...state.inputs.graph, mode: inputType === "formula" ? "formula" : "paste", formula: rawData, pasted: rawData } },
          target
        );
        run({ domain: target, slot: "graph-3d", body, ledger: `Curriculum Lab: ${rawData.slice(0, 24)}` });
      } else if (id === "variety") {
        run({ domain: target, slot: "isosurface", body: { formula: rawData }, ledger: `Curriculum Lab: ${rawData}` });
      }
    },
    [cancel, clearLink, domainList.domains, state.inputs, run]
  );

  const { results, ui } = state;
  const isGraph = domain.renderer === "graph-3d";
  const { computation } = state;
  const provenance = computation?.provenance;
  const label = computationLabel(state);
  const saveable = useMemo(
    () => computation && { domainId: computation.domainId, request: replayRequest(computation), label },
    [computation, label]
  );
  const sampled = domain.renderer === "dataset" ? ("batch" as const) : domain.renderer === "point-cloud" ? ("tda" as const) : null;
  const keepSeed = (seed: number) => {
    if (sampled) dispatch({ type: "input", slice: sampled, patch: { seed: String(seed) } });
  };
  const handleStream = () => {
    clearLink();
    try {
      void batch.startStream(inputs.batch.samples, seedFrom(inputs.batch.seed).seed);
    } catch (error) {
      fail(error);
    }
  };
  const Input = feature.Input;
  const status = compute.isRunning
    ? feature.busy(state.inputs)
    : state.stream
      ? `Streaming sample ${state.stream.current} of ${state.stream.total}`
      : !state.error && results[slotFor(domain.renderer)] != null
        ? `Result ready: ${domain.label}`
        : "";

  return (
    <>
      <div style={{ display: "flex", flexDirection: "column", height: "100vh", overflow: "hidden" }}>
        <TopBar
          domain={domain}
          presentation={ui.presentation}
          onOpenCurriculum={() => dispatch({ type: "toggle", flag: "curriculumOpen", value: true })}
          onTogglePresentation={() => dispatch({ type: "toggle", flag: "presentation" })}
          onShare={saveable ? () => void link.share({ ...saveable, viewMode: ui.viewMode }) : undefined}
          shareNotice={link.notice}
        />

        <div style={{ display: "flex", flex: 1, overflow: "hidden" }}>
          {!ui.presentation && (
            <Sidebar
              domains={domainList.domains}
              status={domainList.status}
              error={domainList.error}
              onRetry={domainList.retry}
              selected={domain}
              onSelect={handleSelect}
            />
          )}

          <main
            id="workbench"
            style={{
              flex: 1,
              minWidth: 0,
              overflowY: "auto",
              padding: ui.presentation ? 20 : 32,
              display: "flex",
              flexDirection: "column",
              gap: ui.presentation ? 20 : 32,
            }}
          >
            {ui.presentation && (
              <PresentationBar
                domain={domain}
                domains={domainList.domains}
                onSelect={handleSelect}
                onExit={() => dispatch({ type: "toggle", flag: "presentation", value: false })}
              />
            )}

            <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
              <h2 style={{ color: domain.color, fontSize: 10, fontWeight: 700, letterSpacing: "0.12em", textTransform: "uppercase", margin: 0 }}>
                <span aria-hidden="true">{domain.icon}</span> {domain.label}
              </h2>
              <span aria-hidden="true" style={{ color: "#989C9E", fontSize: 12 }}>·</span>
              <span style={{ color: "#A3A7A9", fontSize: 11 }}>{domain.subtitle}</span>
            </div>

            <section
              aria-labelledby="input-heading"
              style={{ flexShrink: 0, background: "#1C1F21", border: "1px solid #2C3133", borderRadius: 12, padding: 24, display: "flex", flexDirection: "column", gap: 16, minHeight: 280 }}
            >
              <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between" }}>
                <h3 id="input-heading" style={{ color: "#A3A7A9", fontSize: 10, fontWeight: 600, letterSpacing: "0.1em", textTransform: "uppercase", margin: 0 }}>
                  {feature.inputTitle}
                </h3>
                <span style={{ color: "#A3A7A9", fontSize: 10 }}>{feature.inputHint}</span>
              </div>
              <PanelBoundary title="The input panel">
                <Input domain={domain} state={state} dispatch={dispatch} onCompute={handleCompute} isComputing={compute.isRunning} />
              </PanelBoundary>
            </section>

            <ActionBar
              domain={domain}
              feature={feature}
              inputs={state.inputs}
              isComputing={compute.isRunning}
              job={compute.job}
              error={state.error}
              onCompute={handleCompute}
              onCancel={compute.cancel}
              onRetryAsJob={compute.retryAsJob}
              batch={
                domain.renderer === "dataset"
                  ? {
                      streaming: state.stream,
                      onStream: handleStream,
                      onStopStream: batch.stopStream,
                      canDivine: !!results.dataset?.length,
                      divining: batch.divining,
                      onDivine: batch.divine,
                    }
                  : undefined
              }
            />

            {/* Announced to screen readers; the buttons show the same thing visually. */}
            <div role="status" aria-live="polite" className="sr-only" data-testid="workbench-status">
              {status}
            </div>

            <section aria-label="Results" aria-busy={compute.isRunning} style={{ flexShrink: 0, minHeight: 400 }}>
              <PanelBoundary title="The result view">
                <Microscope
                  result={results["graph-3d"] ?? null}
                  knotResult={results["knot-3d"] ?? null}
                  manifoldResult={results["surface-mesh"] ?? null}
                  circuitResult={results["circuit-dag"] ?? null}
                  algebraicResult={results.isosurface ?? null}
                  batchData={results.dataset ?? null}
                  tdaResult={results["point-cloud"] ?? null}
                  wlResult={results["graph-pair"] ?? null}
                  genericResult={results.generic ?? null}
                  wlStep={state.wlStep}
                  setWlStep={(step) => dispatch({ type: "wlStep", step })}
                  oracleResult={state.oracle}
                  domain={domain}
                  error={state.error?.message ?? null}
                  viewMode={ui.viewMode}
                  setViewMode={(viewMode) => dispatch({ type: "setViewMode", viewMode })}
                  onEdgeRemove={isGraph && feature.edgeCuts ? handleEdgeCut : undefined}
                  onNodeRemove={feature.nodeCuts ? handleSurfaceCut : undefined}
                  perturbationCount={state.graph.perturbations}
                  deletedEdges={state.graph.deletedEdges}
                />
              </PanelBoundary>
            </section>

            {provenance && (
              <ProvenancePanel provenance={provenance} onKeepSeed={sampled ? keepSeed : undefined} />
            )}
          </main>

          {!ui.presentation && (
            <PanelBoundary title="The side panel">
              <RightPanel
                isOpen={ui.paramsOpen}
                setIsOpen={(value) => dispatch({ type: "toggle", flag: "paramsOpen", value })}
                history={state.history}
                currentEdges={state.graph.currentEdges}
                current={saveable}
                domains={domainList.domains}
                onOpen={handleOpenSaved}
              />
            </PanelBoundary>
          )}
        </div>
      </div>

      <CurriculumModal
        isOpen={ui.curriculumOpen}
        onClose={() => dispatch({ type: "toggle", flag: "curriculumOpen", value: false })}
        onLaunchScenario={handleScenario}
      />
    </>
  );
}
