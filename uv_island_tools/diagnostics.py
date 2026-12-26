"""Selection tools for redundant N-gon vertices and self-intersecting UVs."""

import math
import time

import bmesh
import bpy
import gpu
from bpy.app.handlers import persistent
from bpy.props import FloatProperty
from gpu_extras.batch import batch_for_shader

from . import bleed, bleed_data, island_ui
from . import blender_data as data
from .i18n import tr
from .icons import icon_id
from .operators import _UVOperator
from .packing import Triangle, _proper_crossing, triangles_conflict


_flash_points = ()
_flash_area = None
_flash_start = 0.0
_flash_handler = None
_period = .65
_circle = tuple((math.cos(i * math.tau / 32), math.sin(i * math.tau / 32)) for i in range(32))


def _draw_stray():
    context = bpy.context
    if not data.is_uv_edit(context) or context.area.as_pointer() != _flash_area:
        return
    phase = (time.monotonic() - _flash_start) / _period
    if phase >= 3 or phase % 1 > .65:
        return
    region = context.region
    scale = context.preferences.system.ui_scale
    outer = 13 * scale
    inner = 10 * scale
    vertices = []
    for uv in _flash_points:
        x, y = region.view2d.view_to_region(*uv, clip=False)
        if not (-outer <= x <= region.width + outer and -outer <= y <= region.height + outer):
            continue
        rings = [((x + dx * inner, y + dy * inner), (x + dx * outer, y + dy * outer))
                 for dx, dy in _circle]
        for i, (a, b) in enumerate(rings):
            c, d = rings[i - 1]
            vertices.extend((a, b, d, a, d, c))
    if vertices:
        shader = gpu.shader.from_builtin("UNIFORM_COLOR")
        batch = batch_for_shader(shader, "TRIS", {"pos": vertices})
        shader.bind()
        try:
            shader.uniform_float("color", (1.0, .13, .025, 1.0))
            batch.draw(shader)
        finally:
            gpu.shader.unbind()


@persistent
def _clear_flash(*_args):
    global _flash_points, _flash_area
    _flash_points = ()
    _flash_area = None


def _flash_tick():
    for window in bpy.context.window_manager.windows:
        for area in window.screen.areas:
            if area.as_pointer() == _flash_area and area.ui_type == "UV":
                area.tag_redraw()
                if time.monotonic() - _flash_start < 3 * _period:
                    return .05
    _clear_flash()
    return None


def _flash(context, points):
    global _flash_points, _flash_start, _flash_area
    _clear_flash()
    if not points or bpy.app.background:
        return
    _flash_points = tuple(points)
    _flash_area = context.area.as_pointer()
    _flash_start = time.monotonic()
    if not bpy.app.timers.is_registered(_flash_tick):
        bpy.app.timers.register(_flash_tick)
    context.area.tag_redraw()


def _redundant_vertex(vertex, limit):
    if len(vertex.link_edges) != 2:
        return False
    left, right = (edge.other_vert(vertex).co - vertex.co for edge in vertex.link_edges)
    lengths = left.length * right.length
    return lengths > 0 and left.dot(right) <= -limit * lengths


def _stray_sets(context, tolerance):
    settings = context.tool_settings
    sync = settings.use_uv_select_sync
    cos_limit = math.cos(tolerance)
    for obj in context.objects_in_mode_unique_data:
        if obj.type != "MESH":
            continue
        mesh = obj.data
        bm = bmesh.from_edit_mesh(mesh)
        uv = bm.loops.layers.uv.active
        if uv is None:
            continue
        visible = [face for face in bm.faces if not face.hide and (sync or face.select)]
        candidates = {vert for face in visible if len(face.verts) > 4 for vert in face.verts if not vert.hide}
        stray = {vert for vert in candidates if _redundant_vertex(vert, cos_limit)}
        yield mesh, bm, uv, visible, stray


def select_stray_vertices(context, tolerance):
    """Select collinear degree-two vertices used by visible N-gons."""
    settings = context.tool_settings
    sync = settings.use_uv_select_sync
    if sync:
        settings.mesh_select_mode = (True, False, False)
    else:
        settings.uv_select_mode = "VERTEX"
    count = 0
    points = set()
    for mesh, bm, uv, visible, stray in _stray_sets(context, tolerance):
        if sync and not bm.uv_select_sync_valid:
            bm.uv_select_sync_from_mesh(sticky_select_mode=settings.uv_sticky_select_mode)
        count += len(stray)
        for face in visible:
            face.uv_select_set(False)
        for face in visible:
            for loop in face.loops:
                if loop.vert in stray:
                    loop.uv_select_vert_set(True)
                    point = tuple(loop[uv].uv)
                    if all(map(math.isfinite, point)):
                        points.add(point)
        bm.uv_select_flush_mode()
        if sync:
            bm.uv_select_sync_to_mesh()
        bmesh.update_edit_mesh(mesh, loop_triangles=False, destructive=False)
    _flash(context, points)
    return count


def _self_conflicts(island):
    """Yield edge crossings in a face and distinct overlapping face pairs within an island."""
    topology = island.topology
    crossed = set()
    for face_id, face in zip(island.faces, topology.faces):
        if len(face) < 4:
            continue
        points = [topology.vertices[index][1] for index in face]
        edges = tuple(zip(points, points[1:] + points[:1]))
        for index, (a, b) in enumerate(edges[:-2]):
            end = len(edges) - (index == 0)
            for c, d in edges[index + 2:end]:
                if _proper_crossing(a, b, c, d):
                    crossed.add(face_id)
                    yield face_id, face_id

    triangles = [(triangle, face_id) for points, face_id in zip(island.triangles, island.triangle_faces)
                 if (triangle := Triangle.from_points(points)).nondegenerate]
    if len(triangles) < 2:
        return

    def span_score(axis):
        total = max(t.box[axis + 2] for t, _ in triangles) - min(t.box[axis] for t, _ in triangles)
        return sum(t.box[axis + 2] - t.box[axis] for t, _ in triangles) / total

    axis = min((0, 1), key=span_score)
    other = 1 - axis
    pending = []
    seen = {(i, i) for i in crossed}
    for triangle, face_id in sorted(triangles, key=lambda row: row[0].box[axis]):
        box = triangle.box
        pending = [row for row in pending if row[0].box[axis + 2] > box[axis]]
        for peer, peer_id in pending:
            if (peer.box[other + 2] > box[other] and box[other + 2] > peer.box[other]
                    and triangles_conflict(triangle, peer, 0j, 0)):
                pair = (face_id, peer_id) if face_id <= peer_id else (peer_id, face_id)
                if pair not in seen:
                    seen.add(pair)
                    yield pair
        pending.append((triangle, face_id))


def has_self_intersection(island):
    return next(_self_conflicts(island), None) is not None


class UVIT_OT_check_all(_UVOperator, bpy.types.Operator):
    bl_idname = "uv.uvit_check_all"
    bl_label = "Check All"
    bl_description = "Check visible UVs without changing selection"

    def execute(self, context):
        state = context.window_manager.uvit_island_lists
        state.checked_at = ""
        scene = context.scene
        try:
            visible = data.visible_islands(context)
            matches = island_ui.stretch_matches(scene, visible)
            intersections = sum(1 for island in visible for _ in _self_conflicts(island))
            stray = sum(len(vertices) for *_, vertices in _stray_sets(context, scene.uvit_stray_angle))
            settings = scene.uvit_bleed_settings
            snapshot = bleed_data.Snapshot()
            snapshot.update(context)
            pairs = bleed.count_risk_pairs(snapshot.islands(), settings.texture_width,
                                           settings.texture_height, 2 * settings.radius)
            island_ui.refresh_stretch(state, matches)
            state.counts = intersections, pairs, stray, len(matches)
            state.checked_at = time.strftime("%H:%M:%S")
        except (ReferenceError, RuntimeError, ValueError) as error:
            return self.warn(str(error))
        return {"FINISHED"}


class UVIT_OT_find_stray(_UVOperator, bpy.types.Operator):
    bl_idname = "uv.uvit_find_stray"
    bl_label = "Find Stray Vertices"
    bl_description = "Select redundant collinear vertices on N-gons"
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        count = select_stray_vertices(context, context.scene.uvit_stray_angle)
        self.report({"INFO"}, tr("Vertices found: {count}", count=count))
        return {"FINISHED"}


class UVIT_OT_find_self_intersections(_UVOperator, bpy.types.Operator):
    bl_idname = "uv.uvit_find_self_intersections"
    bl_label = "Find UV Self-Intersections"
    bl_description = "Select islands with crossed UV edges or overlapping UV faces"
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        try:
            visible = data.visible_islands(context)
            matches = [island for island in visible if has_self_intersection(island)]
            data.select_islands(matches, context.tool_settings, clear=visible)
        except ValueError as error:
            return self.warn(str(error))
        self.report({"INFO"}, tr("Islands found: {count}", count=len(matches)))
        return {"FINISHED"}


def draw_summary(layout, context):
    state = context.window_manager.uvit_island_lists
    column = layout.column()
    column.enabled = not context.window_manager.uvit_runtime.running
    column.operator(UVIT_OT_check_all.bl_idname, text=tr("Check All"), icon="VIEWZOOM", translate=False)
    if not state.checked_at:
        return
    box = column.box().column(align=True)
    box.label(text=tr("Last check") + "  " + state.checked_at, translate=False)
    labels = (("Self-intersections", "self_intersection"), ("Risk pairs", "bleed_danger"),
              ("Stray vertices", "stray"), ("Stretched islands", "stretch"))
    for (label, icon), count in zip(labels, state.counts):
        row = box.split(factor=.78, align=True)
        row.label(text=tr(label), icon_value=icon_id(icon), translate=False)
        number = row.row()
        number.alignment = "RIGHT"
        number.label(text=str(count), translate=False)


def draw_checks(layout, context):
    layout.enabled = not context.window_manager.uvit_runtime.running
    layout.prop(context.scene, "uvit_stray_angle", text=tr("Angle tolerance"), translate=False)
    layout.operator(UVIT_OT_find_stray.bl_idname, text=tr("Find Stray Vertices"),
                    translate=False, icon_value=icon_id("stray"))
    layout.operator(UVIT_OT_find_self_intersections.bl_idname, text=tr("Find UV Self-Intersections"),
                    translate=False, icon_value=icon_id("self_intersection"))


_CLASSES = (UVIT_OT_check_all, UVIT_OT_find_stray, UVIT_OT_find_self_intersections)


def register():
    global _flash_handler
    for cls in _CLASSES:
        bpy.utils.register_class(cls)
    bpy.types.Scene.uvit_stray_angle = FloatProperty(
        name="Angle tolerance", description="Allowed deviation from a straight edge",
        subtype="ANGLE", default=math.radians(0.1), min=0, max=math.radians(10),
    )
    _flash_handler = bpy.types.SpaceImageEditor.draw_handler_add(_draw_stray, (), "WINDOW", "POST_PIXEL")
    for handlers in (bpy.app.handlers.undo_pre, bpy.app.handlers.redo_pre, bpy.app.handlers.load_pre):
        handlers.append(_clear_flash)


def unregister():
    global _flash_handler
    _clear_flash()
    if bpy.app.timers.is_registered(_flash_tick):
        bpy.app.timers.unregister(_flash_tick)
    bpy.types.SpaceImageEditor.draw_handler_remove(_flash_handler, "WINDOW")
    _flash_handler = None
    for handlers in (bpy.app.handlers.undo_pre, bpy.app.handlers.redo_pre, bpy.app.handlers.load_pre):
        handlers.remove(_clear_flash)
    del bpy.types.Scene.uvit_stray_angle
    for cls in reversed(_CLASSES):
        bpy.utils.unregister_class(cls)
