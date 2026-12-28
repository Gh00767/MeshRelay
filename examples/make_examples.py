# Builds the demo models (original, CC0). Run: blender -b --factory-startup --python make_examples.py
import bpy, bmesh, math, os, random
from mathutils import Vector, Matrix, noise
OUT = os.path.dirname(os.path.abspath(__file__))

def lin(h):
    f = lambda c: c/12.92 if c <= .04045 else ((c+.055)/1.055)**2.4
    return tuple(f(int(h[i:i+2], 16)/255) for i in (0, 2, 4)) + (1,)

class Model:
    def __init__(s, name): s.bm = bmesh.new(); s.cols = []; s.name = name
    def add(s, make, color, loc=(0,0,0), rot=(0,0,0), scale=(1,1,1), jit=0, bevel=0):
        t = bmesh.new(); make(t)
        if bevel: bmesh.ops.bevel(t, geom=t.edges[:], offset=bevel, segments=1, affect="EDGES", profile=.5)
        m = Matrix.LocRotScale(Vector(loc), __import__("mathutils").Euler(rot), Vector(scale))
        t.transform(m)
        if jit:
            for v in t.verts: v.co += Vector([random.uniform(-jit, jit) for _ in range(3)])
        bmesh.ops.recalc_face_normals(t, faces=t.faces)
        me = bpy.data.meshes.new("t"); t.to_mesh(me); t.free()
        n = len(s.bm.faces); s.bm.from_mesh(me); bpy.data.meshes.remove(me)
        s.bm.faces.ensure_lookup_table()
        c = lin(color)
        for f in s.bm.faces[n:]:
            k = random.uniform(.9, 1.08); s.cols.append(tuple(min(1, x*k) for x in c[:3]) + (1,))
    def done(s):
        me = bpy.data.meshes.new(s.name); s.bm.to_mesh(me); s.bm.free()
        a = me.color_attributes.new("Col", "BYTE_COLOR", "CORNER")
        for p in me.polygons:
            for i in p.loop_indices: a.data[i].color = s.cols[p.index]
        me.materials.append(mat())
        o = bpy.data.objects.new(s.name, me); bpy.context.scene.collection.objects.link(o); return o

def mat():
    m = bpy.data.materials.get("Painted")
    if m: return m
    m = bpy.data.materials.new("Painted"); m.use_nodes = True
    t = m.node_tree; p = next(n for n in t.nodes if n.type == "BSDF_PRINCIPLED")
    a = t.nodes.new("ShaderNodeVertexColor"); a.layer_name = "Col"
    t.links.new(a.outputs["Color"], p.inputs["Base Color"]); p.inputs["Roughness"].default_value = .75
    return m

box = lambda t: bmesh.ops.create_cube(t, size=1)
def cone(r1, r2, d, n=8): return lambda t: bmesh.ops.create_cone(t, cap_ends=True, segments=n, radius1=r1, radius2=r2, depth=d)
def ico(r, sub=2): return lambda t: bmesh.ops.create_icosphere(t, subdivisions=sub, radius=r)
def poly(pts, th):
    def f(t):
        vs = [t.verts.new((x, -th/2, z)) for x, z in pts]; face = t.faces.new(vs)
        r = bmesh.ops.extrude_face_region(t, geom=[face])
        bmesh.ops.translate(t, verts=[v for v in r["geom"] if isinstance(v, bmesh.types.BMVert)], vec=(0, th, 0))
    return f

def sword():
    m = Model("Sword")
    m.add(poly([(-.22,1.25),(.22,1.25),(.26,3.6),(0,4.2),(-.26,3.6)], .09), "c9d3dd", bevel=.03)
    m.add(poly([(-.04,1.35),(.04,1.35),(.04,3.45),(0,3.6),(-.04,3.45)], .13), "7f8c9b")
    m.add(box, "e8922f", (0,0,1.17), scale=(1.15,.24,.17), bevel=.04)
    for s in (-1,1): m.add(ico(.13,1), "b96a1c", (s*.6,0,1.17))
    m.add(cone(.11,.11,.85), "4a2f24", (0,0,.66))
    for i in range(5): m.add(cone(.135,.135,.06), "2b1d18", (0,0,.34+i*.16))
    m.add(ico(.19,1), "e8922f", (0,0,.16)); m.add(ico(.08,1), "3fb6ff", (0,-.17,1.17))
    return m.done()

def tree():
    random.seed(3); m = Model("LowPolyTree")
    m.add(cone(.34,.2,1.7,7), "6b4630", (0,0,.85))
    for a in range(5): m.add(cone(.14,.03,.6,5), "5c3b28", (.3*math.cos(a*1.26), .3*math.sin(a*1.26), .08), (math.sin(a*1.26)*1.45, -math.cos(a*1.26)*1.45, 0))
    for r, p, c in [(1.15,(0,0,2.35),"4f8a3c"),(.8,(.75,.2,2.0),"5f9e45"),(.75,(-.7,-.25,2.1),"437a35"),(.8,(.05,.1,3.25),"6cae4c"),(.55,(-.35,-.5,2.85),"7dbb52")]:
        m.add(ico(r,1), c, p, scale=(1,1,.85), jit=r*.09)
    return m.done()

def house():
    random.seed(5); m = Model("MedievalHouse")
    m.add(box, "7d7a78", (0,0,.2), scale=(3.6,2.8,.4), bevel=.06)
    m.add(box, "e4d5b7", (0,0,1.35), scale=(3.3,2.5,1.9))
    wood = "5a3a26"
    for x in (-1.66,1.66):
        for y in (-1.26,1.26): m.add(box, wood, (x,y,1.35), scale=(.2,.2,1.95), bevel=.02)
    for y in (-1.27,1.27):
        for z in (.45,2.25): m.add(box, wood, (0,y,z), scale=(3.4,.12,.16))
        for x,a in ((-1.15,.72),(1.15,-.72)): m.add(box, wood, (x,y,1.35), (0,a,0), (.13,.1,2.3))
    for s in (-1,1): m.add(poly([(-1.66,2.3),(1.66,2.3),(0,3.55)], .1), "dccbaa", (0,s*1.2,0))
    ang = math.atan2(1.3,1.75)
    for s in (-1,1):
        for i in range(6):
            u = (i+.5)/6
            m.add(box, "a8442f" if i % 2 else "95382a", (s*(2.02*(1-u)), 0, 2.18+1.5*u), (0, s*ang, 0), (.46,3.1,.13), bevel=.02)
    m.add(box, "6d2a20", (0,0,3.72), scale=(.26,3.15,.2), bevel=.05)
    m.add(box, "4a2f24", (0,-1.3,1.05), scale=(.75,.1,1.3), bevel=.04); m.add(ico(.06,1), "e0b13c", (.22,-1.38,1.02))
    for x in (-1.0,1.0):
        m.add(box, "3d2a1f", (x,-1.29,1.55), scale=(.62,.09,.62)); m.add(box, "f4c45a", (x,-1.33,1.55), scale=(.48,.05,.48))
        m.add(box, "3d2a1f", (x,-1.37,1.55), scale=(.05,.03,.5)); m.add(box, "3d2a1f", (x,-1.37,1.55), scale=(.5,.03,.05))
    for i in range(5): m.add(box, "8a8683", (1.0,.45,2.8+i*.24), scale=(.48+.02*(i%2),.48,.22), bevel=.04)
    return m.done()

def chest():
    random.seed(7); m = Model("WoodenChest")
    for i in range(4): m.add(box, "8a5a32", (0,0,.17+i*.22), scale=(2.0,1.2,.21), bevel=.03)
    def lid(t):
        pts = [(.62*math.cos(a), .55*math.sin(a)) for a in [math.pi*i/8 for i in range(9)]]
        vs = [t.verts.new((-1.02, y, z)) for y, z in pts]; f = t.faces.new(vs)
        r = bmesh.ops.extrude_face_region(t, geom=[f])
        bmesh.ops.translate(t, verts=[v for v in r["geom"] if isinstance(v, bmesh.types.BMVert)], vec=(2.04,0,0))
    m.add(lid, "9a6739", (0,0,.95))
    for x in (-.82,0,.82):
        m.add(box, "3c4046", (x,0,.5), scale=(.14,1.28,.95), bevel=.02)
        for i in range(8):
            a = math.pi*(i+.5)/8
            m.add(box, "3c4046", (x, .63*math.cos(a), .95+.56*math.sin(a)), (a-math.pi/2,0,0), (.14,.25,.06))
    m.add(box, "e8922f", (0,-.66,.9), scale=(.34,.09,.4), bevel=.04); m.add(box, "2b1d18", (0,-.71,.86), scale=(.08,.03,.16))
    return m.done()

def rock():
    random.seed(11); m = Model("MossyRock")
    def f(t):
        bmesh.ops.create_icosphere(t, subdivisions=4, radius=1)
        for v in t.verts:
            v.co *= 1 + .28*noise.noise(v.co*1.6) + .1*noise.noise(v.co*5)
            v.co.x *= 1.35; v.co.z *= .8
            if v.co.z < -.45: v.co.z = -.45
    m.add(f, "8b8d90", (0,0,.45))
    o = m.done(); a = o.data.color_attributes["Col"]
    for p in o.data.polygons:
        n = noise.noise(p.center*2.2)
        c = lin("5d8a3a") if p.normal.z > .55 and n > -.05 else None
        if c is None:
            k = 1 + .45*noise.noise(p.center*4); c = tuple(min(1,x*k) for x in lin("8b8d90")[:3]) + (1,)
        for i in p.loop_indices: a.data[i].color = c
    return o

def lamp():
    random.seed(13); m = Model("StreetLamp")
    iron = "2e3238"
    m.add(cone(.42,.34,.22), iron, (0,0,.11)); m.add(cone(.24,.14,.35), iron, (0,0,.4))
    m.add(cone(.09,.07,3.0), iron, (0,0,1.95)); m.add(cone(.16,.16,.12), "e8922f", (0,0,1.1))
    m.add(cone(.2,.3,.12,6), iron, (0,0,3.5)); m.add(cone(.24,.34,.62,6), "ffd27a", (0,0,3.87))
    for i in range(6):
        a = math.tau*i/6; m.add(box, iron, (.3*math.cos(a), .3*math.sin(a), 3.87), (0,0,a), (.05,.05,.68))
    m.add(cone(.48,.06,.36,6), iron, (0,0,4.34)); m.add(ico(.09,1), "e8922f", (0,0,4.58))
    return m.done()

def character():
    arm = bpy.data.armatures.new("Rig"); r = bpy.data.objects.new("HeroRig", arm); bpy.context.scene.collection.objects.link(r)
    bpy.context.view_layer.objects.active = r; bpy.ops.object.mode_set(mode="EDIT")
    B = {"Torso":((0,0,1),(0,0,2),None), "Head":((0,0,2),(0,0,2.8),"Torso"), "ArmL":((.62,0,1.9),(.62,0,1),"Torso"), "ArmR":((-.62,0,1.9),(-.62,0,1),"Torso"), "LegL":((.24,0,1),(.24,0,0),"Torso"), "LegR":((-.24,0,1),(-.24,0,0),"Torso")}
    for n,(h,t,p) in B.items():
        b = arm.edit_bones.new(n); b.head, b.tail = h, t
        if p: b.parent = arm.edit_bones[p]
    bpy.ops.object.mode_set(mode="OBJECT")
    def part(n, items):
        random.seed(len(n)); m = Model("Hero_" + n)
        for make,c,l,s,bv in items: m.add(make, c, l, scale=s, bevel=bv)
        o = m.done(); b = arm.bones[n]
        o.parent = r; o.parent_type = "BONE"; o.parent_bone = n
        bpy.context.view_layer.update(); o.matrix_world = Matrix.Identity(4)
    part("Torso", [(box,"3f6fb5",(0,0,1.5),(.9,.5,1),.08), (box,"4a2f24",(0,0,1.07),(.94,.54,.14),.02), (box,"e8922f",(0,-.27,1.07),(.2,.04,.14),.01)])
    part("Head", [(box,"f0c49a",(0,0,2.42),(.75,.68,.72),.14), (box,"5a3a26",(0,.03,2.8),(.82,.76,.2),.07), (box,"222326",(.17,-.35,2.45),(.09,.04,.13),0), (box,"222326",(-.17,-.35,2.45),(.09,.04,.13),0)])
    for n,x in (("ArmL",.64),("ArmR",-.64)): part(n, [(box,"3f6fb5",(x,0,1.66),(.34,.4,.64),.06), (box,"f0c49a",(x,0,1.17),(.3,.34,.34),.07)])
    for n,x in (("LegL",.24),("LegR",-.24)): part(n, [(box,"3a3f4b",(x,0,.62),(.4,.44,.76),.05), (box,"5a3a26",(x,-.05,.14),(.44,.56,.28),.07)])
    for n,ry in (("ArmL",-.28),("ArmR",.28),("Head",0)):
        pb = r.pose.bones[n]; pb.rotation_mode = "XYZ"; pb.rotation_euler = (0,0,ry)
    return r

def stage(res=(900,900)):
    s = bpy.context.scene
    w = bpy.data.worlds.new("w"); s.world = w; w.use_nodes = True
    bg = next(n for n in w.node_tree.nodes if n.type == "BACKGROUND"); bg.inputs[0].default_value = lin("24262b"); bg.inputs[1].default_value = 1
    for rot,e,col in [((.8,0,-.6),3.2,(1,.95,.88)), ((1.1,0,2.2),1.6,(.7,.8,1)), ((.2,0,.9),.8,(1,1,1))]:
        l = bpy.data.lights.new("s","SUN"); l.energy = e; l.color = col; o = bpy.data.objects.new("s",l); o.rotation_euler = rot; s.collection.objects.link(o)
    c = bpy.data.cameras.new("c"); c.lens = 70; cam = bpy.data.objects.new("c",c); s.collection.objects.link(cam); s.camera = cam
    s.render.resolution_x, s.render.resolution_y = res; s.view_settings.view_transform = "Standard"
    return cam

def aim(cam, objs, pad=1.08):
    bpy.context.view_layer.update()
    pts = [o.matrix_world @ Vector(c) for o in objs for c in o.bound_box]
    lo = Vector([min(p[i] for p in pts) for i in range(3)]); hi = Vector([max(p[i] for p in pts) for i in range(3)])
    mid = (lo+hi)/2; d = Vector((.55,-1,.38)).normalized()
    cam.rotation_euler = (-d).to_track_quat("-Z","Y").to_euler()
    cam.location = mid + d*10; bpy.context.view_layer.update()
    co = [x for p in pts for x in p]; loc, _ = cam.camera_fit_coords(bpy.context.evaluated_depsgraph_get(), co)
    cam.location = loc + d*((loc-mid).length*(pad-1))

def clear():
    bpy.ops.wm.read_factory_settings(use_empty=True)

R = os.path.join(OUT, "..", "media", "models")
os.makedirs(R, exist_ok=True)
FNS = [("sword",sword),("low_poly_tree",tree),("medieval_house",house),("wooden_chest",chest),("mossy_rock",rock),("street_lamp",lamp),("rigged_hero",character)]
for name, fn in FNS:
    clear(); res = fn()
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(OUT, name + ".blend"), compress=True)
    cam = stage((700,700)); aim(cam, [o for o in bpy.context.scene.objects if o.type == "MESH"])
    bpy.context.scene.render.filepath = os.path.join(R, name + ".png"); bpy.ops.render.render(write_still=True)
    print("OK", name, sum(len(o.data.polygons) for o in bpy.context.scene.objects if o.type == "MESH"))
