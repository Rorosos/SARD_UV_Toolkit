"""Blender entry point for SARD UV Toolkit."""


def register():
    from . import bleed_ui, diagnostics, i18n, icons, island_ui, operators

    i18n.register()
    operators.register()
    island_ui.register()
    diagnostics.register()
    bleed_ui.register()
    icons.register()


def unregister():
    from . import bleed_ui, diagnostics, i18n, icons, island_ui, operators

    try:
        bleed_ui.unregister()
        diagnostics.unregister()
        island_ui.unregister()
        operators.unregister()
        i18n.unregister()
    finally:
        icons.unregister()
