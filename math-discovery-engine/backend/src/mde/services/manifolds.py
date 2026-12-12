import numpy as np
import scipy.linalg as la

from mde.expressions import ExpressionError, evaluate, parse_expression

# Custom parametric surfaces may use the grid parameters u, v and the morphing parameter t.
PARAMETRIC_VARIABLES = ("u", "v", "t")


def compute_cotangent_laplacian(nodes: list[dict], faces: list[list[int]]) -> np.ndarray:
    """
    Computes the cotangent weight Laplacian matrix for a given triangular mesh.
    """
    N = len(nodes)
    if N == 0:
        return np.array([])
        
    id_to_idx = {n["id"]: idx for idx, n in enumerate(nodes)}
    
    V = np.zeros((N, 3))
    for node in nodes:
        idx = id_to_idx[node["id"]]
        V[idx] = [node["fx"], node["fy"], node["fz"]]

    W = np.zeros((N, N))

    for face in faces:
        if not all(v in id_to_idx for v in face):
            continue
            
        i, j, k = [id_to_idx[v] for v in face]
        
        # Edge i-j, opposite k
        u = V[i] - V[k]
        v = V[j] - V[k]
        cross_norm = np.linalg.norm(np.cross(u, v))
        cot_alpha = np.dot(u, v) / cross_norm if cross_norm > 1e-8 else 0.0
        W[i, j] += 0.5 * cot_alpha
        W[j, i] += 0.5 * cot_alpha
        
        # Edge j-k, opposite i
        u = V[j] - V[i]
        v = V[k] - V[i]
        cross_norm = np.linalg.norm(np.cross(u, v))
        cot_beta = np.dot(u, v) / cross_norm if cross_norm > 1e-8 else 0.0
        W[j, k] += 0.5 * cot_beta
        W[k, j] += 0.5 * cot_beta
        
        # Edge k-i, opposite j
        u = V[k] - V[j]
        v = V[i] - V[j]
        cross_norm = np.linalg.norm(np.cross(u, v))
        cot_gamma = np.dot(u, v) / cross_norm if cross_norm > 1e-8 else 0.0
        W[k, i] += 0.5 * cot_gamma
        W[i, k] += 0.5 * cot_gamma

    # Constrain weights to be non-negative for stability
    W = np.clip(W, 0.0, None)
    
    D = np.diag(np.sum(W, axis=1))
    L = D - W
    return L


def compute_discrete_curvatures(nodes: list[dict], faces: list[list[int]]) -> tuple[dict, dict]:
    """
    Computes discrete Gaussian curvature K_i (via angle deficit) and Mean curvature H_i
    (via Laplace-Beltrami operator norm) for each vertex on the triangular mesh.
    """
    N = len(nodes)
    if N == 0:
        return {}, {}
        
    id_to_idx = {n["id"]: idx for idx, n in enumerate(nodes)}
    idx_to_id = {idx: n["id"] for idx, n in enumerate(nodes)}
    V = np.array([[n["fx"], n["fy"], n["fz"]] for n in nodes], dtype=float)
    
    angle_sums = np.zeros(N)
    vertex_areas = np.zeros(N)
    
    def angle_at(p0, p1, p2):
        u = p1 - p0
        v = p2 - p0
        nu = la.norm(u)
        nv = la.norm(v)
        if nu < 1e-8 or nv < 1e-8:
            return 0.0
        cos_val = np.dot(u, v) / (nu * nv)
        return float(np.arccos(np.clip(cos_val, -1.0, 1.0)))

    for face in faces:
        if not all(v in id_to_idx for v in face):
            continue
        i, j, k = [id_to_idx[v] for v in face]
        pi, pj, pk = V[i], V[j], V[k]
        
        # Face area
        area = 0.5 * la.norm(np.cross(pj - pi, pk - pi))
        vertex_areas[i] += area / 3.0
        vertex_areas[j] += area / 3.0
        vertex_areas[k] += area / 3.0
        
        # Angles at each vertex
        angle_sums[i] += angle_at(pi, pj, pk)
        angle_sums[j] += angle_at(pj, pi, pk)
        angle_sums[k] += angle_at(pk, pi, pj)
        
    gaussian_curv = {}
    for idx in range(N):
        node_id = idx_to_id[idx]
        deficit = (2.0 * np.pi) - angle_sums[idx]
        area = max(vertex_areas[idx], 1e-6)
        gaussian_curv[node_id] = round(float(deficit / area), 5)
        
    L = compute_cotangent_laplacian(nodes, faces)
    mean_curv = {}
    if L.size > 0:
        LV = L @ V
        for idx in range(N):
            node_id = idx_to_id[idx]
            area = max(vertex_areas[idx], 1e-6)
            H_val = 0.5 * la.norm(LV[idx]) / area
            mean_curv[node_id] = round(float(H_val), 5)
    else:
        for idx in range(N):
            mean_curv[idx_to_id[idx]] = 0.0
            
    return gaussian_curv, mean_curv


def generate_manifold(
    shape: str,
    res: int = 15,
    deformation: str = "none",
    parameter_t: float = 0.0,
    expr_x: str = "",
    expr_y: str = "",
    expr_z: str = "",
    u_min: float = 0.0,
    u_max: float = 6.28318,
    v_min: float = 0.0,
    v_max: float = 6.28318,
    deleted_nodes: list[int] | None = None
) -> dict:
    """
    Generate parametric meshes for Topology domain.
    Outputs nodes, faces, edges, invariants, and cotangent laplacian harmonics.
    """
    nodes = []
    faces = []
    
    if shape.lower() == "sphere":
        theta = np.linspace(0, np.pi, res)
        phi = np.linspace(0, 2 * np.pi, res, endpoint=False)
        
        for i in range(res):
            for j in range(res):
                node_id = i * res + j
                x = np.sin(theta[i]) * np.cos(phi[j])
                y = np.sin(theta[i]) * np.sin(phi[j])
                z = np.cos(theta[i])
                
                if deformation == "stretch":
                    z *= 2.0
                elif deformation == "ripple":
                    z += 0.3 * np.sin(5 * x) * np.cos(5 * y)
                    
                x *= 50
                y *= 50
                z *= 50
                
                nodes.append({
                    "id": node_id,
                    "fx": float(x),
                    "fy": float(y),
                    "fz": float(z)
                })
        
        for i in range(res - 1):
            for j in range(res):
                A = i * res + j
                B = i * res + (j + 1) % res
                C = (i + 1) * res + j
                D = (i + 1) * res + (j + 1) % res
                
                faces.append([A, B, C])
                faces.append([B, D, C])
                
        euler_char = 2
        
    elif shape.lower() == "torus":
        u = np.linspace(0, 2 * np.pi, res, endpoint=False)
        v = np.linspace(0, 2 * np.pi, res, endpoint=False)
        
        c, a = 2, 1
        
        for i in range(res):
            for j in range(res):
                node_id = i * res + j
                x = (c + a * np.cos(v[j])) * np.cos(u[i])
                y = (c + a * np.cos(v[j])) * np.sin(u[i])
                z = a * np.sin(v[j])
                
                if deformation == "stretch":
                    z *= 2.0
                elif deformation == "ripple":
                    z += 0.3 * np.sin(5 * x) * np.cos(5 * y)
                    
                x *= 50
                y *= 50
                z *= 50
                
                nodes.append({
                    "id": node_id,
                    "fx": float(x),
                    "fy": float(y),
                    "fz": float(z)
                })
                
        for i in range(res):
            for j in range(res):
                A = i * res + j
                B = i * res + (j + 1) % res
                C = ((i + 1) % res) * res + j
                D = ((i + 1) % res) * res + (j + 1) % res
                
                faces.append([A, B, C])
                faces.append([B, D, C])
                
        euler_char = 0
        
    elif shape.lower() == "custom":
        if not (expr_x and expr_y and expr_z):
            raise ValueError("expr_x, expr_y, and expr_z must be provided for Custom shape.")
            
        u_arr = np.linspace(u_min, u_max, res)
        v_arr = np.linspace(v_min, v_max, res)
        u, v = np.meshgrid(u_arr, v_arr, indexing='ij')
        
        env: dict[str, np.ndarray | float] = {"u": u, "v": v, "t": float(parameter_t)}
        evaluated = []
        for label, text in (("X", expr_x), ("Y", expr_y), ("Z", expr_z)):
            try:
                parsed = parse_expression(text, PARAMETRIC_VARIABLES)
            except ExpressionError as exc:
                raise ValueError(f"{label}(u, v): {exc}") from None
            values = np.broadcast_to(evaluate(parsed, env), (res, res))
            if not np.isfinite(values).all():
                raise ValueError(
                    f"{label}(u, v) is undefined or infinite somewhere on the parameter domain "
                    f"u in [{u_min:g}, {u_max:g}], v in [{v_min:g}, {v_max:g}]."
                )
            evaluated.append(values)
        x_eval, y_eval, z_eval = evaluated
            
        for i in range(res):
            for j in range(res):
                node_id = i * res + j
                x = float(x_eval[i, j])
                y = float(y_eval[i, j])
                z = float(z_eval[i, j])
                
                if deformation == "stretch":
                    z *= 2.0
                elif deformation == "ripple":
                    z += 0.3 * np.sin(5 * x) * np.cos(5 * y)
                    
                x *= 50
                y *= 50
                z *= 50
                
                nodes.append({
                    "id": node_id,
                    "fx": float(x),
                    "fy": float(y),
                    "fz": float(z)
                })
                
        for i in range(res - 1):
            for j in range(res - 1):
                A = i * res + j
                B = i * res + (j + 1)
                C = (i + 1) * res + j
                D = (i + 1) * res + (j + 1)
                
                faces.append([A, B, C])
                faces.append([B, D, C])
                
        euler_char = 1
        
    else:
        raise ValueError(f"Unknown shape: {shape}")
        
    # Surgery: excise deleted nodes
    if deleted_nodes is None:
        deleted_nodes = []
    
    deleted_set = set(deleted_nodes)
    
    active_nodes = [n for n in nodes if n["id"] not in deleted_set]
    active_faces = [f for f in faces if not any(v in deleted_set for v in f)]

    # Extract unique edges from active faces
    edges_set: set[tuple[int, int]] = set()
    for face in active_faces:
        for a, b in [(face[0], face[1]), (face[1], face[2]), (face[2], face[0])]:
            edges_set.add((a, b) if a < b else (b, a))
            
    edges_list = [list(e) for e in edges_set]
    num_vertices = len(active_nodes)
    num_edges = len(edges_list)
    num_faces = len(active_faces)
    
    # Dynamic Euler Characteristic computation (chi = V - E + F)
    euler_char = num_vertices - num_edges + num_faces
    
    # Compute Cotangent Laplacian and harmonics
    L = compute_cotangent_laplacian(active_nodes, active_faces)
    
    harmonics = {}
    if L.size > 0 and len(active_nodes) >= 2:
        try:
            eigenvalues, eigenvectors = la.eigh(L)
            # 2nd non-zero eigenvector
            harmonics_vec = eigenvectors[:, 1]
            harmonics = {node["id"]: float(val) for node, val in zip(active_nodes, harmonics_vec, strict=True)}
        except Exception:
            pass
    elif len(active_nodes) == 1:
        harmonics = {active_nodes[0]["id"]: 0.0}
    
    # Compute Discrete Curvatures
    gaussian_curv, mean_curv = compute_discrete_curvatures(active_nodes, active_faces)
    
    return {
        "nodes": active_nodes,
        "edges": edges_list,
        "faces": active_faces,
        "invariants": {
            "vertices": num_vertices,
            "edges": num_edges,
            "euler_characteristic": euler_char
        },
        "harmonics": harmonics,
        "gaussian_curvature": gaussian_curv,
        "mean_curvature": mean_curv,
    }
