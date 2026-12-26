"""Custom icons share one Blender preview collection for the add-on lifetime."""

from pathlib import Path

import bpy
from bpy.utils import previews

_collection = None


def register():
    global _collection
    if bpy.app.background or _collection is not None:
        return
    collection = previews.new()
    try:
        for path in sorted(Path(__file__).with_name("icons").glob("*.png")):
            collection.load(path.stem, str(path), "IMAGE")
    except Exception:
        previews.remove(collection)
        raise
    _collection = collection


def unregister():
    global _collection
    if _collection is not None:
        previews.remove(_collection)
        _collection = None


def icon_id(name):
    preview = _collection.get(name) if _collection is not None else None
    return preview.icon_id if preview is not None else 0
