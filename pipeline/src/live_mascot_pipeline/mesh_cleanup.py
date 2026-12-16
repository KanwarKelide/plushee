"""MeshCleanup stage: raw image-to-3D output -> one clean body in contract space.

Contract space: y up, face toward +z, feet centre at the origin (pivot [0,0,0]).
Decimation uses fast-simplification (MIT); TripoSG's own simplify_mesh needs pymeshlab (GPL-3).
"""

from __future__ import annotations

import fast_simplification
import numpy as np
import trimesh
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components

# Rotation about +y that turns the given front axis into +z.
_TO_PLUS_Z = {"+z": 0.0, "-z": np.pi, "+x": -np.pi / 2, "-x": np.pi / 2}


def _largest_component(mesh: trimesh.Trimesh) -> trimesh.Trimesh:
    """Largest face-connected component. Avoids Trimesh.split, whose submesh step needs
    networkx (via fill_holes) as soon as a component is not watertight, as raw TripoSG output is.
    """
    n = len(mesh.faces)
    adj = mesh.face_adjacency
    graph = coo_matrix((np.ones(len(adj)), (adj[:, 0], adj[:, 1])), shape=(n, n))
    count, labels = connected_components(graph, directed=False)
    if count <= 1:
        return mesh
    keep = labels == np.argmax(np.bincount(labels))
    return trimesh.Trimesh(mesh.vertices, mesh.faces[keep], process=True)


def clean_mesh(
    mesh: trimesh.Trimesh, max_faces: int = 20_000, front: str = "+z", smooth_iters: int = 10
) -> trimesh.Trimesh:
    if len(mesh.faces) == 0:
        raise ValueError("mesh has no faces")
    m = mesh.copy()
    m.merge_vertices()  # unwelded input (a vertex per face corner) has no face adjacency
    m = _largest_component(m)
    if len(m.faces) > max_faces:
        pts, tris = fast_simplification.simplify(
            np.asarray(m.vertices, np.float32),
            np.asarray(m.faces, np.int32),
            target_count=int(max_faces * 0.98),
        )
        m = trimesh.Trimesh(pts, tris, process=True)
        m = _largest_component(m)  # decimation can detach slivers
    trimesh.smoothing.filter_taubin(m, lamb=0.5, nu=-0.53, iterations=smooth_iters)
    th = _TO_PLUS_Z[front]
    rot = np.eye(4)
    rot[0, 0], rot[0, 2], rot[2, 0], rot[2, 2] = np.cos(th), np.sin(th), -np.sin(th), np.cos(th)
    m.apply_transform(rot)
    c = m.vertices.mean(axis=0)
    if float(((m.vertices - c) * m.vertex_normals).sum(axis=1).mean()) < 0:
        m.invert()  # TripoSG winding is not guaranteed; the runtime lights outward normals
    lo, hi = m.bounds
    m.apply_translation((-(lo[0] + hi[0]) / 2, -lo[1], -(lo[2] + hi[2]) / 2))
    return m
