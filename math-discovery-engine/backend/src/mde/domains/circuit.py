"""Boolean circuits: formula DAGs, depth and critical paths."""

from __future__ import annotations

from mathcore.circuit.boolean import parse_boolean_circuit
from mde.domains.contract import DomainPlugin, Workspace
from mde.models.circuits import CircuitRequest, CircuitResponse
from mde.models.provenance import ProvenanceInfo


def compute(payload: CircuitRequest) -> CircuitResponse:
    result = parse_boolean_circuit(payload.formula)
    return CircuitResponse(**result.unwrap(), provenance=ProvenanceInfo.of(result))


PLUGIN = DomainPlugin(
    id="circuit",
    name="Boolean Circuit Complexity",
    summary="Parses a Boolean formula into a gate DAG and reports its depth, size and critical path.",
    category="Complexity Theory",
    input_model=CircuitRequest,
    result_model=CircuitResponse,
    compute=compute,
    renderer="circuit-dag",
    docs=(
        "Operators, by precedence: NOT (`not`, `~`, `!`, `¬`) > AND (`and`, `&`, `&&`, `∧`) > XOR (`xor`, `^`, "
        "`⊕`) > OR (`or`, `|`, `||`, `∨`); parentheses group. Variables are identifiers such as `a` or `x1`."
    ),
    examples=({"formula": "(x1 & x2) | (~x3 & x4)"}, {"formula": "a AND b XOR c"}),
    legacy_path="/api/process-circuit",
    workspace=Workspace(label="Complexity Theory", subtitle="Boolean Circuits", icon="⊕", color="#E2806A", order=40),
)
