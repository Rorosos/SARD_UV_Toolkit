"""Read-only, numeric UV snapshots for the preview timer."""

from array import array
from math import isfinite

import bmesh

from . import blender_data as data
from .bleed import Island
from .geometry import polygon_area
from .packing import cross


def _triangles(points):
    """Triangulate the numeric snapshot, including transient collapsed UV faces."""
    if len(points) == 3:
        return (points,)
    ring = [p for i, p in enumerate(points) if p != points[i - 1]]
    if len(ring) < 3 or not (area := polygon_area(ring)):
        return ()
    if area < 0:
        ring.reverse()
    triangles = []
    while len(ring) > 3:
        for i, b in enumerate(ring):
            a, c = ring[i - 1], ring[(i + 1) % len(ring)]
            if cross(b - a, c - a) <= 0:
                continue
            if any(cross(b - a, p - a) >= 0 and cross(c - b, p - b) >= 0
                   and cross(a - c, p - c) >= 0 for p in ring if p not in (a, b, c)):
                continue
            triangles.append((a, b, c))
            del ring[i]
            break
        else:
            # A folded face can have no valid ear during a drag. Its outline
            # still participates in the clearance check.
            return ()
    triangles.append(tuple(ring))
    return tuple(triangles)


def _read_faces(mesh, name, sync):
    """Read a temporary Mesh in bulk, without retaining live edit-mode loops."""
    layer = mesh.uv_layers.get(name)
    if layer is None:
        return {}
    coordinates = array("f", [0.0]) * (2 * len(mesh.loops))
    layer.uv.foreach_get("vector", coordinates)
    edges = array("i", [0]) * len(mesh.loops)
    vertices = array("i", [0]) * len(mesh.loops)
    mesh.loops.foreach_get("edge_index", edges)
    mesh.loops.foreach_get("vertex_index", vertices)
    _, stack, cluster, _ = data._layer_names(name)
    stacks = mesh.attributes.get(stack)
    clusters = mesh.attributes.get(cluster)
    faces = {}
    for face in mesh.polygons:
        if face.hide or (not sync and not face.select):
            continue
        indices = face.loop_indices
        points = tuple(complex(coordinates[i * 2], coordinates[i * 2 + 1]) for i in indices)
        if not all(isfinite(p.real) and isfinite(p.imag) for p in points):
            raise ValueError("Invalid UV coordinates")
        # Use the same orientation for the two uses of a shared edge.
        links = tuple((edges[i], vertices[i] < vertices[indices[(j + 1) % len(indices)]])
                      for j, i in enumerate(indices))
        index = face.index
        faces[index] = (points, links, stacks.data[index].value if stacks else b"",
                        clusters.data[index].value if clusters else b"")
    return faces


def _read_modified_faces(bm, uv, sync):
    if uv is None:
        return {}
    # Each refresh owns a new BMesh copy. Pointers change even for an idle mesh.
    bm.edges.index_update()
    bm.verts.index_update()
    _, stack, cluster, _ = data._layer_names(uv.name)
    stacks = bm.faces.layers.string.get(stack)
    clusters = bm.faces.layers.string.get(cluster)
    faces = {}
    for index, face in enumerate(bm.faces):
        if face.hide or (not sync and not face.select):
            continue
        loops = tuple(face.loops)
        points = tuple(complex(*loop[uv].uv) for loop in loops)
        if not all(isfinite(p.real) and isfinite(p.imag) for p in points):
            raise ValueError("Invalid UV coordinates")
        links = tuple((loop.edge.index, loop.vert.index < loop.link_loop_next.vert.index) for loop in loops)
        faces[index] = (points, links, face[stacks] if stacks else b"", face[clusters] if clusters else b"")
    return faces


def _topology(faces):
    indices = tuple(faces)
    face_edges = []
    edge_uses = {}
    for face, (points, links, stack, cluster) in faces.items():
        edges = []
        for i, (edge_id, forward) in enumerate(links):
            a, b = points[i], points[(i + 1) % len(points)]
            key = (edge_id, a, b, stack, cluster) if forward else (edge_id, b, a, stack, cluster)
            edges.append(key)
            edge_uses.setdefault(key, []).append((face, i))
        face_edges.append(edges)
    groups = []
    for indices_in_mesh, _ in data.uv_components(face_edges):
        members = tuple(indices[i] for i in indices_in_mesh)
        border = tuple(edge_uses[edge][0] for i in indices_in_mesh for edge in face_edges[i]
                       if len(edge_uses[edge]) == 1)
        groups.append((members, border))
    return groups


def _same_connections(faces, old_faces):
    if old_faces is None or faces.keys() != old_faces.keys():
        return False
    changed = set()
    for index, row in faces.items():
        if row[1:] != old_faces[index][1:]:
            return False
        if row[0] != old_faces[index][0]:
            changed.update(edge for edge, _ in row[1])
    # A UV edit can open or close a seam without changing the mesh topology.
    # Compare which face edges meet, ignoring the absolute position of each join.
    def joins(rows):
        used = {}
        for index, (points, links, stack, cluster) in rows.items():
            for i, (edge, forward) in enumerate(links):
                if edge not in changed:
                    continue
                a, b = points[i], points[(i + 1) % len(points)]
                key = (edge, (a, b) if forward else (b, a), stack, cluster)
                used.setdefault(key, []).append(index)
        return {(key[0], tuple(indices)) for key, indices in used.items() if len(indices) > 1}

    return joins(faces) == joins(old_faces)


def _build_islands(mesh_id, faces, old_faces, old_groups, previous):
    groups = old_groups if _same_connections(faces, old_faces) else _topology(faces)
    islands = {}
    for members, border in groups:
        if members in previous and all(faces[i] == old_faces[i] for i in members):
            islands[members] = previous[members]
            continue
        boundary = tuple((faces[i][0][j], faces[i][0][(j + 1) % len(faces[i][0])]) for i, j in border)
        triangles = tuple(tri for i in members for tri in _triangles(faces[i][0]))
        if not triangles:
            triangles = tuple((p, p, p) for i in members for p in faces[i][0])
        island = Island((mesh_id, members[0]), boundary, triangles, members)
        islands[members] = island
    return groups, islands


class Snapshot:
    """Keep immutable coordinates and topology only, never BMesh or RNA handles."""

    def __init__(self):
        self.meshes = {}

    def update(self, context):
        meshes = {}
        sync = context.tool_settings.use_uv_select_sync
        depsgraph = context.evaluated_depsgraph_get()
        for obj in context.objects_in_mode_unique_data:
            if obj.type != "MESH" or not obj.data.is_editmode:
                continue
            mesh = obj.data
            uv = mesh.uv_layers.active
            if uv is None:
                continue
            key = mesh.as_pointer(), uv.name
            if any(mod.show_viewport and mod.show_in_editmode for mod in obj.modifiers):
                # Evaluated modifiers can change face indices. Use an independent
                # edit mesh copy so selection still refers to the original faces.
                copy = bmesh.from_edit_mesh(mesh).copy()
                try:
                    faces = _read_modified_faces(copy, copy.loops.layers.uv.get(uv.name), sync)
                finally:
                    copy.free()
            else:
                # The original Mesh can contain stale UVs until Edit Mode ends.
                evaluated = obj.evaluated_get(depsgraph)
                temporary = evaluated.to_mesh()
                if temporary is None:
                    raise RuntimeError("Unable to read the evaluated UV mesh")
                try:
                    faces = _read_faces(temporary, uv.name, sync)
                finally:
                    evaluated.to_mesh_clear()
            old_faces, old_groups, old_islands = self.meshes.get(key, (None, (), {}))
            if faces == old_faces:
                meshes[key] = self.meshes[key]
            else:
                meshes[key] = (faces, *_build_islands(key[0], faces, old_faces, old_groups, old_islands))
        if meshes.keys() == self.meshes.keys() and all(meshes[k] is self.meshes[k] for k in meshes):
            return False
        self.meshes = meshes
        return True

    def islands(self):
        return [island for _, _, islands in self.meshes.values() for island in islands.values()]
