"""Fotos da cena no Blender, para comparar com o Studio: blender -b --factory-startup --python fotos.py"""
import bpy, sys, os, math
A = os.path.dirname(os.path.abspath(__file__)); sys.path[:0] = [A]
import cena; from mathutils import Vector
cena.criar(); s = bpy.context.scene; s.render.engine = "BLENDER_EEVEE"; s.render.resolution_x, s.render.resolution_y = 1000, 600; s.view_settings.view_transform = "Standard"
w = bpy.data.worlds.new("w"); s.world = w; w.use_nodes = True; w.node_tree.nodes["Background"].inputs[0].default_value = (.45, .6, .9, 1); w.node_tree.nodes["Background"].inputs[1].default_value = .7
l = bpy.data.objects.new("sol", bpy.data.lights.new("sol", "SUN")); l.data.energy = 3; s.collection.objects.link(l)
l.rotation_euler = Vector((.55, -.55, .65)).to_track_quat("Z", "Y").to_euler()
c = bpy.data.objects.new("cam", bpy.data.cameras.new("cam")); s.collection.objects.link(c); s.camera = c; c.data.sensor_fit = "VERTICAL"; c.data.angle = math.radians(70)
for n, p, a in (("geral", (17, -26, 12), (17, 0, 3)), ("perto", (36, -7, 3), (36, 0, 1.6)), ("esq", (4.5, -11, 4.5), (4.5, 0, 3)), ("casa", (22, -13, 6), (24, 0, 3))):
    c.location = p; c.rotation_euler = (Vector(a) - Vector(p)).to_track_quat("-Z", "Y").to_euler(); s.render.filepath = os.path.join(A, "saida", f"foto_{n}.png"); bpy.ops.render.render(write_still=True)
