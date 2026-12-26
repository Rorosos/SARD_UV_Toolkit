"""Non-destructive UV Editor overlay for the pixel clearance check."""

import math
from collections import defaultdict

import blf
import bpy
import gpu
from bpy.app.handlers import persistent
from bpy.props import BoolProperty, EnumProperty, IntProperty, PointerProperty
from gpu_extras.batch import batch_for_shader

from . import blender_data as data
from .bleed import Preview
from .bleed_data import Snapshot
from .i18n import enum_items, tr
from .icons import icon_id
from .operators import _UVOperator
from .packing import PRESETS


_handler = None
_shader = None
_states = {}
_draw_cache = {}


class _State:
    def __init__(self):
        self.snapshot = Snapshot()
        self.preview = None
        self.dirty = True
        self.error = ""
        self.source = None

    def refresh(self, context):
        settings = context.scene.uvit_bleed_settings
        changed = self.snapshot.update(context)
        params = settings.texture_width, settings.texture_height, settings.radius * 2
        old = self.preview
        if changed or old is None or params != (old.width, old.height, old.safe_gap):
            self.preview = Preview(self.snapshot.islands(), *params, previous=old)
        self.dirty = False
        self.error = ""
        return old is not self.preview


@persistent
def _invalidate(*_args):
    _states.clear()


@persistent
def _mesh_updated(_scene, depsgraph):
    if _states and any(isinstance(change.id, bpy.types.Mesh) for change in depsgraph.updates):
        for state in _states.values():
            state.dirty = True


def _redraw(context):
    for window in context.window_manager.windows:
        for area in window.screen.areas:
            if area.type == "IMAGE_EDITOR":
                area.tag_redraw()


def _changed(_self, context):
    for state in _states.values():
        state.dirty = True
    _redraw(context)


def _preset(self, context):
    preset = PRESETS.get(self.resolution)
    if preset:
        side, gap, _ = preset
        self.texture_width = self.texture_height = side
        self.radius = gap // 2
    else:
        self.radius = _custom_radius(self)
    _changed(self, context)


def _custom_radius(settings):
    return max(1, round(max(settings.texture_width, settings.texture_height) / 256))


def _resize(self, context):
    if self.resolution == "CUSTOM":
        self.radius = _custom_radius(self)
    _changed(self, context)


_mode_labels = enum_items([("ZONES", "Risk zones", ""), ("DANGER", "Risky areas", "")])


def _mode_items(settings, context):
    # Keep translated strings alive in enum_items, but never cache preview IDs across reloads.
    return [(key, name, description, icon_id(icon), number)
            for (key, name, description, number), icon in
            zip(_mode_labels(settings, context), ("bleed_zones", "bleed_danger"))]


class UVIT_BleedSettings(bpy.types.PropertyGroup):
    resolution: EnumProperty(
        name="Resolution", default=2, update=_preset,
        items=enum_items([(key, f"{side} × {side}", "") for key, (side, _, _) in PRESETS.items()]
                         + [("CUSTOM", "Custom resolution", "")]))
    texture_width: IntProperty(default=2048, min=1, max=32768, update=_resize)
    texture_height: IntProperty(default=2048, min=1, max=32768, update=_resize)
    radius: IntProperty(default=8, min=1, max=8192, soft_max=64, update=_changed)
    mode: EnumProperty(name="Preview", default=0, update=_changed, items=_mode_items)


def _toggle(wm, context):
    if wm.uvit_bleed_enabled:
        settings = context.scene.uvit_bleed_settings
        if not settings.is_property_set("resolution"):
            pack = context.scene.uvit_settings
            settings.resolution = pack.resolution
            if pack.resolution == "CUSTOM":
                settings.texture_width, settings.texture_height = pack.texture_width, pack.texture_height
        if not bpy.app.timers.is_registered(_tick):
            bpy.app.timers.register(_tick, first_interval=0)
    else:
        _invalidate()
        if bpy.app.timers.is_registered(_tick):
            bpy.app.timers.unregister(_tick)
    _redraw(context)


def _tick():
    context = bpy.context
    wm = context.window_manager
    if not wm or not wm.uvit_bleed_enabled:
        _invalidate()
        return None
    if wm.is_interface_locked:
        return .1
    active = set()
    for window in wm.windows:
        areas = [a for a in window.screen.areas if a.ui_type == "UV"]
        if not areas:
            continue
        with context.temp_override(window=window, area=areas[0]):
            if context.mode != "EDIT_MESH" or wm.uvit_runtime.running:
                continue
            key = window.as_pointer()
            active.add(key)
            if key not in _states:
                _states[key] = _State()
            state = _states[key]
            source = (context.scene.as_pointer(), context.tool_settings.use_uv_select_sync,
                      tuple((obj.data.as_pointer(), obj.data.uv_layers.active_index)
                            for obj in context.objects_in_mode_unique_data if obj.type == "MESH"))
            if not (state.dirty or source != state.source):
                continue
            state.source = source
            try:
                changed = state.refresh(context)
                if not changed:
                    continue
            except (ReferenceError, RuntimeError, ValueError) as error:
                state.preview = None
                state.error = str(error)
            for area in areas:
                area.tag_redraw()
    for key in _states.keys() - active:
        del _states[key]
    return 1 / 30


def _preview(context):
    state = _states.get(context.window.as_pointer()) if context.window else None
    return state.preview if state and state.source and state.source[0] == context.scene.as_pointer() else None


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


def _batches(shader, preview, mode):
    radius = preview.safe_gap / 2
    result = []

    def fill(triangles, color):
        points = [(p.real, p.imag) for triangle in triangles for p in triangle.points]
        if not points:
            return
        empty = [(0.0, 0.0, 0.0, 0.0)] * len(points)
        batch = batch_for_shader(shader, "TRIS", {"pos": points, "edgeA": empty, "edgeB": empty})
        result.append((batch, -1.0, color))

    if mode == "ZONES":
        edges = (edge for shape in preview.footprints for edge in shape.edges)
        bands = _bands(shader, ((edge, edge) for edge in edges), radius)
        result.append((bands, radius, (1.0, 0.64, 0.08, 0.24)))
    else:
        affected = {preview._shapes[island].outline or island.key: preview._shapes[island]
                    for island in preview.problem_islands}
        fill((tri for shape in affected.values() for tri in shape.triangles), (1.0, 0.46, 0.12, 0.25))
    fill(preview.contained, (1.0, 0.04, 0.06, 0.54))
    overlap = _bands(shader, preview.intersections, radius)
    result.append((overlap, radius, (1.0, 0.04, 0.06, 0.82)))
    return result


def _draw_labels(region, preview):
    if not preview.risks:
        return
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


def _render(preview, left, bottom, right, top, mode="ZONES"):
    global _shader
    if not all(map(math.isfinite, (left, bottom, right, top))) or right == left or top == bottom:
        return
    if _shader is None:
        _shader = _create_shader()
    if _draw_cache.get("key") != (preview, mode):
        _draw_cache["batches"] = _batches(_shader, preview, mode)
        _draw_cache["key"] = (preview, mode)
    previous_blend = gpu.state.blend_get()
    try:
        gpu.state.blend_set("ALPHA")
        _shader.bind()
        _shader.uniform_float("origin", (left * preview.width, bottom * preview.height))
        _shader.uniform_float("viewScale", (2 / ((right - left) * preview.width),
                                            2 / ((top - bottom) * preview.height)))
        for batch, radius, color in _draw_cache["batches"]:
            if batch:
                _shader.uniform_float("radius", radius)
                _shader.uniform_float("tint", color)
                batch.draw(_shader)
    finally:
        gpu.shader.unbind()
        gpu.state.blend_set(previous_blend)


def _draw():
    context = bpy.context
    wm = context.window_manager
    if not wm or not wm.uvit_bleed_enabled:
        _draw_cache.clear()
        return
    if wm.is_interface_locked or not data.is_uv_edit(context) or wm.uvit_runtime.running:
        return
    region = context.region
    if not region or not region.width or not region.height:
        return
    preview = _preview(context)
    if not preview or not preview.footprints:
        return
    _render(preview, *region.view2d.region_to_view(0, 0),
            *region.view2d.region_to_view(region.width, region.height), mode=context.scene.uvit_bleed_settings.mode)
    _draw_labels(region, preview)


class UVIT_OT_select_bleed(_UVOperator, bpy.types.Operator):
    bl_idname = "uv.uvit_select_bleed"
    bl_label = "Select Risky Islands"
    bl_description = "Select Risky Islands"
    bl_options = {"UNDO"}

    def execute(self, context):
        try:
            state = _State()
            state.refresh(context)
            preview = state.preview
            islands = preview.problem_islands
            meshes = {obj.data.as_pointer(): obj.data for obj in context.objects_in_mode_unique_data
                      if obj.type == "MESH"}
            clear, selected = defaultdict(list), defaultdict(list)
            for island in state.snapshot.islands():
                clear[meshes[island.key[0]]].extend(island.faces)
            for island in islands:
                selected[meshes[island.key[0]]].extend(island.faces)
            data.select_faces(selected, clear, context.tool_settings)
        except (ReferenceError, RuntimeError, ValueError) as error:
            return self.warn(str(error))
        self.report({"INFO"}, tr("Islands found: {count}", count=len(islands)))
        return {"FINISHED"}


class UVIT_OT_reset_bleed(_UVOperator, bpy.types.Operator):
    bl_idname = "uv.uvit_reset_bleed"
    bl_label = "Reset to preset"
    bl_description = "Reset to preset"

    def execute(self, context):
        settings = context.scene.uvit_bleed_settings
        if settings.resolution == "CUSTOM":
            settings.radius = _custom_radius(settings)
        else:
            _preset(settings, context)
        return {"FINISHED"}


def draw_bleed(layout, context):
    wm = context.window_manager
    settings = context.scene.uvit_bleed_settings
    layout.enabled = not wm.uvit_runtime.running
    layout.prop(wm, "uvit_bleed_enabled", text=tr("Show risk zones"), translate=False,
                toggle=True, icon_value=icon_id("bleed_toggle"))
    modes = layout.column(align=True)
    modes.prop_enum(settings, "mode", "ZONES", text=tr("Risk zones"), translate=False)
    modes.prop_enum(settings, "mode", "DANGER", text=tr("Risky areas"), translate=False)
    resolution = layout.column()
    resolution.use_property_split = True
    resolution.prop(settings, "resolution", text=tr("Resolution"), translate=False)
    if settings.resolution == "CUSTOM":
        layout.prop(settings, "texture_width", text=tr("Width (px)"), translate=False)
        layout.prop(settings, "texture_height", text=tr("Height (px)"), translate=False)
    row = layout.row(align=True)
    row.prop(settings, "radius", text=tr("Zone width (px)"), translate=False)
    row.operator(UVIT_OT_reset_bleed.bl_idname, text="", icon_value=icon_id("bleed_reset"))
    if wm.uvit_bleed_enabled and not wm.uvit_runtime.running:
        preview = _preview(context)
        if not preview:
            state = _states.get(context.window.as_pointer())
            if state and state.error:
                layout.label(text=state.error, icon="ERROR", translate=False)
            return
        minimum = f"{preview.minimum:.2f} px" if math.isfinite(preview.minimum) else "—"
        box = layout.box()
        box.label(text=tr("Minimum gap: {value}", value=minimum), translate=False)
        box.label(text=tr("Recommended: {value} px", value=preview.safe_gap), translate=False)
        box.label(text=tr("Risk pairs: {count}", count=len(preview.risks)), translate=False)
        box.label(text=tr("Ignored pairs: {count}", count=preview.ignored), translate=False)
        box.label(text=tr("Labels: actual / recommended"), translate=False)
    layout.operator(UVIT_OT_select_bleed.bl_idname, text=tr("Select Risky Islands"),
                    translate=False, icon_value=icon_id("bleed_select"))


_CLASSES = (UVIT_BleedSettings, UVIT_OT_select_bleed, UVIT_OT_reset_bleed)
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
    bpy.types.Scene.uvit_bleed_settings = PointerProperty(type=UVIT_BleedSettings)
    bpy.types.WindowManager.uvit_bleed_enabled = BoolProperty(
        name="Show risk zones", update=_toggle, options={"SKIP_SAVE"})
    for handlers, callback in _CALLBACKS:
        handlers.append(callback)
    _handler = bpy.types.SpaceImageEditor.draw_handler_add(_draw, (), "WINDOW", "POST_PIXEL")


def unregister():
    global _handler, _shader
    if bpy.app.timers.is_registered(_tick):
        bpy.app.timers.unregister(_tick)
    bpy.types.SpaceImageEditor.draw_handler_remove(_handler, "WINDOW")
    _handler = _shader = None
    _invalidate()
    _draw_cache.clear()
    for handlers, callback in _CALLBACKS:
        handlers.remove(callback)
    del bpy.types.Scene.uvit_bleed_settings
    del bpy.types.WindowManager.uvit_bleed_enabled
    for cls in reversed(_CLASSES):
        bpy.utils.unregister_class(cls)
