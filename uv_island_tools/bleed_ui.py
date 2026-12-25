"""Non-destructive UV Editor overlay for the pixel clearance check."""

import math
import textwrap

import blf
import bpy
import gpu
from bpy.app.handlers import persistent
from bpy.props import BoolProperty
from gpu_extras.batch import batch_for_shader

from . import blender_data as data
from .bleed import Preview
from .i18n import tr
from .operators import _UVOperator


_handler = None
_shader = None
_cache = {}


@persistent
def _invalidate(*_args):
    _cache.clear()


@persistent
def _mesh_updated(_scene, depsgraph):
    if _cache and any(isinstance(change.id, bpy.types.Mesh) for change in depsgraph.updates):
        _invalidate()


def _changed(_self, context):
    _invalidate()
    for window in context.window_manager.windows:
        for area in window.screen.areas:
            if area.type == "IMAGE_EDITOR":
                area.tag_redraw()


def _analyze(context):
    settings = context.scene.uvit_settings
    snapshot = data.read_snapshot(context)
    return Preview(snapshot.islands, settings.texture_width, settings.texture_height, settings.gap,
                   context.window_manager.uvit_bleed_ignore_stacks)


def _preview(context):
    settings = context.scene.uvit_settings
    key = (context.scene.as_pointer(), tuple(obj.data.as_pointer() for obj in context.objects_in_mode_unique_data
                                           if obj.type == "MESH"),
           context.tool_settings.use_uv_select_sync, settings.texture_width, settings.texture_height,
           settings.gap, context.window_manager.uvit_bleed_ignore_stacks)
    if _cache.get("key") != key:
        _cache.clear()
        _cache["preview"] = _analyze(context)
        _cache["key"] = key
    return _cache["preview"]


def _create_shader():
    interface = gpu.types.GPUStageInterfaceInfo("uvit_bleed_interface")
    interface.smooth("VEC2", "pixel")
    interface.flat("VEC4", "segmentA")
    interface.flat("VEC4", "segmentB")
    info = gpu.types.GPUShaderCreateInfo()
    info.vertex_in(0, "VEC2", "pos")
    info.vertex_in(1, "VEC4", "edgeA")
    info.vertex_in(2, "VEC4", "edgeB")
    info.vertex_out(interface)
    info.push_constant("VEC2", "origin")
    info.push_constant("VEC2", "viewScale")
    info.push_constant("FLOAT", "radius")
    info.push_constant("VEC4", "tint")
    info.fragment_out(0, "VEC4", "fragColor")
    info.vertex_source("""
        void main() {
            pixel = pos;
            segmentA = edgeA;
            segmentB = edgeB;
            gl_Position = vec4((pos - origin) * viewScale - 1.0, 0.0, 1.0);
        }
    """)
    info.fragment_source("""
        float distanceToEdge(vec2 p, vec4 segment) {
            vec2 delta = segment.zw - segment.xy;
            float t = clamp(dot(p - segment.xy, delta) / max(dot(delta, delta), 1e-20), 0.0, 1.0);
            return length(p - segment.xy - t * delta);
        }
        void main() {
            if (radius >= 0.0 && (distanceToEdge(pixel, segmentA) > radius ||
                                  distanceToEdge(pixel, segmentB) > radius)) discard;
            fragColor = tint;
        }
    """)
    return gpu.shader.create_from_info(info)


def _edge_values(edge):
    return edge.a.real, edge.a.imag, edge.b.real, edge.b.imag


def _bands(shader, pairs, radius):
    positions, edges_a, edges_b = [], [], []
    for first, second in pairs:
        # A fragment is colored only inside both rounded bands. Restrict the
        # rasterized rectangle to their common bounds to reduce overdraw.
        a, b = first.box, second.box
        x0, y0 = max(a[0], b[0]) - radius, max(a[1], b[1]) - radius
        x1, y1 = min(a[2], b[2]) + radius, min(a[3], b[3]) + radius
        positions.extend(((x0, y0), (x1, y0), (x1, y1), (x0, y0), (x1, y1), (x0, y1)))
        edges_a.extend([_edge_values(first)] * 6)
        edges_b.extend([_edge_values(second)] * 6)
    if positions:
        return batch_for_shader(shader, "TRIS", {"pos": positions, "edgeA": edges_a, "edgeB": edges_b})
    return None


def _batches(shader, preview):
    radius = preview.safe_gap / 2
    edges = dict.fromkeys(edge for shape in preview.footprints for edge in shape.edges)
    bands = _bands(shader, ((edge, edge) for edge in edges), radius)
    overlap = _bands(shader, preview.intersections, radius)
    result = [(bands, radius, (1.0, 0.64, 0.08, 0.24)), (overlap, radius, (1.0, 0.04, 0.06, 0.72))]
    if preview.contained:
        points = [(p.real, p.imag) for triangle in preview.contained for p in triangle.points]
        empty = [(0.0, 0.0, 0.0, 0.0)] * len(points)
        batch = batch_for_shader(shader, "TRIS", {"pos": points, "edgeA": empty, "edgeB": empty})
        result.append((batch, -1.0, (1.0, 0.04, 0.06, 0.54)))
    return result


def _draw_labels(region, preview):
    font = 0
    blf.size(font, 13)
    blf.enable(font, blf.SHADOW)
    blf.shadow(font, 5, 0, 0, 0, 1)
    blf.shadow_offset(font, 1, -1)
    blf.color(font, 1, 1, 1, 1)
    occupied = []
    try:
        for risk in preview.risks:
            point = risk.midpoint
            x, y = region.view2d.view_to_region(point.real / preview.width, point.imag / preview.height, clip=False)
            label = f"{risk.distance:.2f} / {preview.safe_gap} px"
            width, height = blf.dimensions(font, label)
            x, y = x - width / 2, y + 6
            if x < 0 or y < 0 or x + width > region.width or y + height > region.height:
                continue
            if any(abs(x - left) < width + 8 and abs(y - bottom) < height + 8 for left, bottom in occupied):
                continue
            blf.position(font, x, y, 0)
            blf.draw(font, label)
            occupied.append((x, y))
            if len(occupied) >= 64:
                break
    finally:
        blf.disable(font, blf.SHADOW)


def _render(preview, left, bottom, right, top):
    global _shader
    if not all(map(math.isfinite, (left, bottom, right, top))) or right == left or top == bottom:
        return
    if _shader is None:
        _shader = _create_shader()
    if "batches" not in _cache:
        _cache["batches"] = _batches(_shader, preview)
    previous_blend = gpu.state.blend_get()
    try:
        gpu.state.blend_set("ALPHA")
        _shader.bind()
        _shader.uniform_float("origin", (left * preview.width, bottom * preview.height))
        _shader.uniform_float("viewScale", (2 / ((right - left) * preview.width),
                                            2 / ((top - bottom) * preview.height)))
        for batch, radius, color in _cache["batches"]:
            if batch:
                _shader.uniform_float("radius", radius)
                _shader.uniform_float("tint", color)
                batch.draw(_shader)
    finally:
        gpu.state.blend_set(previous_blend)


def _draw():
    context = bpy.context
    wm = context.window_manager
    if not wm or not wm.uvit_bleed_enabled or not data.is_uv_edit(context) or wm.uvit_runtime.running:
        return
    region = context.region
    if not region or not region.width or not region.height:
        return
    try:
        preview = _preview(context)
    except ValueError:
        return
    if not preview.footprints:
        return
    _render(preview, *region.view2d.region_to_view(0, 0),
            *region.view2d.region_to_view(region.width, region.height))
    _draw_labels(region, preview)


class UVIT_OT_select_bleed(_UVOperator, bpy.types.Operator):
    bl_idname = "uv.uvit_select_bleed"
    bl_label = "Select Risky Islands"
    bl_description = "Select Risky Islands"
    bl_options = {"UNDO"}

    def execute(self, context):
        try:
            preview = _analyze(context)
            islands = preview.problem_islands
            data.select_islands(islands, context.tool_settings, clear=[f.island for f in preview.footprints])
        except ValueError as error:
            return self.warn(str(error))
        self.report({"INFO"}, tr("Islands found: {count}", count=len(islands)))
        return {"FINISHED"}


class UVIT_PT_bleed(bpy.types.Panel):
    bl_label = "UV Bleed Preview"
    bl_category = "UV Bleed Preview"
    bl_space_type = "IMAGE_EDITOR"
    bl_region_type = "UI"

    @classmethod
    def poll(cls, context):
        return data.is_uv_edit(context)

    def draw(self, context):
        layout = self.layout
        wm = context.window_manager
        settings = context.scene.uvit_settings
        layout.enabled = not wm.uvit_runtime.running
        layout.prop(wm, "uvit_bleed_enabled", text=tr("Show risk zones"), translate=False, toggle=True)
        layout.prop(settings, "resolution", text=tr("Resolution"), translate=False)
        if settings.resolution == "CUSTOM":
            layout.prop(settings, "texture_width", text=tr("Width (px)"), translate=False)
            layout.prop(settings, "texture_height", text=tr("Height (px)"), translate=False)
        layout.prop(settings, "gap", text=tr("Gap (px)"), translate=False)
        layout.prop(wm, "uvit_bleed_ignore_stacks", text=tr("Ignore exact stacks"), translate=False)
        layout.label(text=tr("Snap groups are excluded."), translate=False)
        if wm.uvit_bleed_enabled and not wm.uvit_runtime.running:
            try:
                preview = _preview(context)
            except ValueError as error:
                layout.label(text=str(error), icon="ERROR", translate=False)
                return
            minimum = f"{preview.minimum:.2f} px" if math.isfinite(preview.minimum) else "—"
            box = layout.box()
            box.label(text=tr("Minimum gap: {value}", value=minimum), translate=False)
            box.label(text=tr("Recommended: {value} px", value=preview.safe_gap), translate=False)
            box.label(text=tr("Risk pairs: {count}", count=len(preview.risks)), translate=False)
            box.label(text=tr("Ignored pairs: {count}", count=preview.ignored), translate=False)
            box.label(text=tr("Labels: actual / recommended"), translate=False)
        layout.operator(UVIT_OT_select_bleed.bl_idname, text=tr("Select Risky Islands"), translate=False)
        note = layout.box().column(align=True)
        note.label(text=tr("Risk estimate only."), icon="INFO", translate=False)
        message = tr("Actual bleeding also depends on") + " " + tr("filtering, mipmaps and padding fill.")
        width = max(15, int((context.region.width / context.preferences.system.ui_scale - 48) / 8))
        for line in textwrap.wrap(message, width):
            note.label(text=line, translate=False)


_CLASSES = (UVIT_OT_select_bleed, UVIT_PT_bleed)
_CALLBACKS = (
    (bpy.app.handlers.depsgraph_update_post, _mesh_updated),
    (bpy.app.handlers.undo_post, _invalidate),
    (bpy.app.handlers.redo_post, _invalidate),
    (bpy.app.handlers.load_pre, _invalidate),
)


def register():
    global _handler
    for cls in _CLASSES:
        bpy.utils.register_class(cls)
    bpy.types.WindowManager.uvit_bleed_enabled = BoolProperty(
        name="Show risk zones", update=_changed, options={"SKIP_SAVE"})
    bpy.types.WindowManager.uvit_bleed_ignore_stacks = BoolProperty(
        name="Ignore exact stacks", update=_changed, options={"SKIP_SAVE"})
    for handlers, callback in _CALLBACKS:
        handlers.append(callback)
    _handler = bpy.types.SpaceImageEditor.draw_handler_add(_draw, (), "WINDOW", "POST_PIXEL")


def unregister():
    global _handler, _shader
    bpy.types.SpaceImageEditor.draw_handler_remove(_handler, "WINDOW")
    _handler = _shader = None
    _invalidate()
    for handlers, callback in _CALLBACKS:
        handlers.remove(callback)
    del bpy.types.WindowManager.uvit_bleed_ignore_stacks
    del bpy.types.WindowManager.uvit_bleed_enabled
    for cls in reversed(_CLASSES):
        bpy.utils.unregister_class(cls)
