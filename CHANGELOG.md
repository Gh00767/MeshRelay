# Changelog

## 4.0.1
- Live Sync sends new compatible objects by itself (scene, collection or selection scope). Cameras, lights, helpers and hidden objects are left out; the asset budget still applies and waiting items are shown.
- Copies of a model made in Studio stay independent: geometry updates reach all of them, each keeps its transform, local properties, scripts and children. Moving the original in Blender no longer moves them.
- Automatic reconnection after a drop or a restart of Blender or Studio; an intentional disconnect stays disconnected. Agent permission and asset budget are never restored.
- Pending changes are sent once when Studio comes back.

## 4.0.0
- Renamed from Blender Bridge to MeshRelay; old links keep working. New command `meshrelay` (`bb` still works).
- Sync modes Manual / On save / Live, pause, pending list; fixes for lost pending changes and repeated models.
- Deletions in Studio are off by default; moving a linked model in Blender no longer breaks your Studio placement.
- Rigs (R6, R15) to Blender and animations both ways, with edit-mode preview.
- Seven sections in both panels; new CLI commands materials, bake, rig, anim, pending.
- Graphical Windows installer (install, repair, uninstall).
- Fixed: the plugin now connects through `localhost` (Studio refuses 127.0.0.1).
- Fixed: grouped sends were never linked, so update and Live Sync ignored them.
- Fixed: receiving from Studio failed on translated Blender interfaces and could leave an empty object and shift models.

## 3.0.0
- Studio to Blender: export the selection (geometry, names, hierarchy, transforms, materials, colours, accessible textures), edit, send back.
- Command line `bb` for AI agents and scripts, with per-session permission and an asset budget.
- Automatic sync (off by default).
- New three-tab Studio panel; new Blender panel with receive, update, sync and progress.

## 2.0.0
- Collections, hierarchy, pivots, PBR textures, procedural baking, update without duplicating, asset cache.
