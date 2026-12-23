# vrm_toon.py: game-quality anime/toon render of a VRM (VRoid) character in Blender EEVEE.
#
#   blender -b -P vrm_toon.py -- <model.vrm> <motion.fbx> <out_dir> [options.json]
#
# Needs the "VRM format" Blender add-on (VRM Add-on for Blender, tested with 4.10.5 on Blender 5.3).
# The motion FBX must use the SAME bone names as the VRM, for example a clip that a motion service generated for
# this exact character, or one you retargeted onto it in Blender and exported. The script takes the clip's
# world-space rotation delta from the rest pose, so A-pose and T-pose sources both work.
#
# options.json (all keys optional, defaults in brackets):
#   variant "toon" | "plain" ["toon"]        "plain" = the add-on's own MToon look, for before/after comparisons
#   frames [180]  samples [64]  resolution_pct [100]  size [[1080, 1920]]
#   stills [{"frame": 40, "cam": "front|three_quarter|portrait", "name": "x"}]   video [false]
#   textures "dir"     PNGs named like the Blender images (see extract_textures.py) replace the originals
#   sun [3.4]  sky [0.38]  sun_dir [[0.62, 0.42, 0.66]] (from front, from the character's right, from above)
#   threshold [0.30]  cloth_softness [1.7]  rim [0.22]  dark_lift [0.075]  velvet [0.07]
#   gloss_hair [0.22]  gloss_skin [0.03]  gloss_cloth [0.0]  emission [0.55]  face_normal_mix [0.85]
#   subdivide ["Body"]   meshes that get one Catmull-Clark render level (leave thin straps/belts out)
#   split_sun [true]     character lit by a sun whose only shadow caster is the canopy (no self-shadow faceting)
#   canopy_clump [0.42]  canopy_threshold [0.5]  canopy_hole [3.2]    leaf-shadow look
#   bloom [0.35]  skin_tag ["SKIN"]  hair_tag ["HAIR"]  face_mesh ["Face"]  face_skin_tag ["Face_00_SKIN"]
#   blink_key ["Fcl_EYE_Close"]  wobble_groups [["tail"]]  save_blend [false]  suffix [""]
import bpy, sys, os, math, json, random, re
from mathutils import Vector, Matrix, Quaternion

A = sys.argv[sys.argv.index('--') + 1:]
VRM, FBX, OUT = A[0], A[1], os.path.abspath(A[2])   # Blender treats relative output paths oddly: make them absolute
O = json.load(open(A[3], encoding='utf-8')) if len(A) > 3 else {}   # a file, not inline JSON: shells (Windows ssh) eat quotes
VARIANT = O.get('variant', 'toon'); TOON = VARIANT == 'toon'; FPS = 30; N = O.get('frames', 180)
os.makedirs(OUT, exist_ok=True)
random.seed(7)
sc = bpy.context.scene
# Do NOT use read_factory_settings() to clear the scene: it also disables the VRM add-on.
for o in list(bpy.data.objects): bpy.data.objects.remove(o)
bpy.ops.import_scene.vrm(filepath=VRM)
ARM = next(o for o in bpy.data.objects if o.type == 'ARMATURE')
PB = ARM.pose.bones; MW = ARM.matrix_world.copy(); MWi = MW.inverted()


def _humanoid():
    """humanoid name ('hips', 'leftToes', ...) -> armature bone name, from the VRM 0.x or 1.0 metadata."""
    e = ARM.data.vrm_addon_extension; m = {}
    for b in e.vrm0.humanoid.human_bones:
        if b.node.bone_name: m[b.bone] = b.node.bone_name
    if not m:
        h1 = e.vrm1.humanoid.human_bones
        for k in ('hips', 'head', 'left_upper_arm', 'right_upper_arm', 'left_shoulder', 'right_shoulder', 'left_upper_leg',
                  'right_upper_leg', 'left_lower_leg', 'right_lower_leg', 'left_toes', 'right_toes', 'left_foot', 'right_foot'):
            try:
                n = getattr(h1, k).node.bone_name
                if n: m[re.sub(r'_(\w)', lambda x: x.group(1).upper(), k)] = n
            except Exception: pass
    return m


HB = _humanoid()
def hb(name): return HB[name]
TOES = (HB.get('leftToes') or hb('leftFoot'), HB.get('rightToes') or hb('rightFoot'))
HIPS, HEAD = hb('hips'), hb('head')
print('HUMANOID', len(HB), 'bones; hips', HIPS, 'toes', TOES, flush=True)

FACE = bpy.data.objects.get(O.get('face_mesh', 'Face'))
KB = FACE.data.shape_keys.key_blocks if FACE and FACE.data.shape_keys else {}

if O.get('textures'):
    td = os.path.abspath(O['textures']); n_ = 0
    for im in list(bpy.data.images):
        p = os.path.join(td, im.name + '.png')
        if os.path.exists(p):
            new = bpy.data.images.load(p); new.alpha_mode = im.alpha_mode; new.colorspace_settings.name = im.colorspace_settings.name
            im.user_remap(new); n_ += 1
    print('TEXTURES replaced', n_, flush=True)
for pb in PB: pb.rotation_mode = 'QUATERNION'

# ── face: sphere normals (outward from an ellipsoid tied to the head) → one clean anime shadow shape on the face ──
HEAD_REST = MW @ ARM.data.bones[HEAD].head_local
if TOON and FACE:
    bpy.ops.mesh.primitive_uv_sphere_add(segments=48, ring_count=32, radius=0.1)
    sph = bpy.context.active_object; sph.name = 'FaceNormalSphere'; sph.data.shade_smooth()
    centre = HEAD_REST + Vector((0, 0.012, 0.075))          # VRM faces -Y: +Y is slightly behind the head centre
    sph.parent = ARM; sph.parent_type = 'BONE'; sph.parent_bone = HEAD
    bpy.context.view_layer.update(); sph.matrix_world = Matrix.Translation(centre) @ Matrix.Diagonal((0.92, 1.0, 1.12, 1.0))
    for a_ in ('visible_camera', 'visible_shadow', 'visible_diffuse', 'visible_glossy', 'visible_transmission', 'visible_volume_scatter'):
        setattr(sph, a_, False)
    tag = O.get('face_skin_tag', 'Face_00_SKIN')
    skin_i = [i for i, m in enumerate(FACE.data.materials) if m and tag in m.name]
    vg = FACE.vertex_groups.new(name='FaceSkin'); idx = set()
    for p in FACE.data.polygons:
        if p.material_index in skin_i: idx.update(p.vertices)
    vg.add(list(idx), 1.0, 'REPLACE')
    dt = FACE.modifiers.new('FaceNormals', 'DATA_TRANSFER'); dt.object = sph; dt.use_loop_data = True
    dt.data_types_loops = {'CUSTOM_NORMAL'}; dt.loop_mapping = 'POLYINTERP_NEAREST'; dt.vertex_group = 'FaceSkin'
    dt.mix_factor = O.get('face_normal_mix', 0.85)
    FACE.modifiers.move(FACE.modifiers.find('FaceNormals'), 1)   # right after the armature, before the outline
    print('FACE normals on', len(idx), 'vertices', flush=True)

# One subdivision level: VRoid polygons show up on the toon threshold, and armhole edges stop looking stepped.
# Thin box accessories (belts, straps) must stay out: they round off and float away from the body.
if TOON:
    for name in O.get('subdivide', ['Body']):
        o = bpy.data.objects.get(name)
        if not o: continue
        sd = o.modifiers.new('Subdiv', 'SUBSURF'); sd.levels = 0; sd.render_levels = 1
        sd.uv_smooth = 'PRESERVE_BOUNDARIES'; sd.boundary_smooth = 'PRESERVE_CORNERS'
        o.modifiers.move(o.modifiers.find('Subdiv'), 1)

# VRoid hips are connected to the root bone; disconnect so the hips can take a translation.
bpy.context.view_layer.objects.active = ARM; bpy.ops.object.mode_set(mode='EDIT')
ARM.data.edit_bones[HIPS].use_connect = False
bpy.ops.object.mode_set(mode='OBJECT')

# ── motion: world-space rotation delta from the clip's rest pose, applied onto the VRM rest pose ─────────────
before = set(bpy.data.objects)
bpy.ops.import_scene.fbx(filepath=FBX)
new_objs = [o for o in bpy.data.objects if o not in before]
FB = next(o for o in new_objs if o.type == 'ARMATURE'); FBW = FB.matrix_world.copy()
f0, f1 = map(int, FB.animation_data.action.frame_range)
NAMES = [b.name for b in ARM.data.bones if b.name in FB.data.bones]
print('MOTION', len(NAMES), 'shared bones, frames', f0, f1, flush=True)
# The FBX can arrive turned (ours came 180° around Z): measure the turn from the shoulder line of both rigs.
LUA, RUA = hb('leftUpperArm'), hb('rightUpperArm')
def _shoulders(arm, W): return (W @ arm.data.bones[LUA].head_local) - (W @ arm.data.bones[RUA].head_local)
_a, _b = _shoulders(FB, FBW), _shoulders(ARM, MW)
R = Quaternion((0, 0, 1), math.atan2(_b.y, _b.x) - math.atan2(_a.y, _a.x)); Ri = R.inverted()
print('MOTION turn', round(math.degrees(R.angle), 1), 'deg', flush=True)
fb_rest = {n: (FBW @ FB.data.bones[n].matrix_local).to_quaternion() for n in NAMES}
vrm_rest = {n: (MW @ ARM.data.bones[n].matrix_local).to_quaternion() for n in NAMES}
ratio = (MW @ ARM.data.bones[HIPS].head_local).z / (FBW @ FB.data.bones[HIPS].head_local).z
clip = []
for f in range(f0, f1 + 1):
    sc.frame_set(f)
    d = {n: R @ ((FBW @ FB.pose.bones[n].matrix).to_quaternion() @ fb_rest[n].inverted()) @ Ri for n in NAMES}
    clip.append((d, R @ (FBW @ FB.pose.bones[HIPS].head)))
for o in new_objs: bpy.data.objects.remove(o, do_unlink=True)
L = len(clip) - 1                       # a looping clip: last frame == first frame of the next cycle
CHILDREN = {}
for b in ARM.data.bones: CHILDREN.setdefault(b.parent.name if b.parent else None, []).append(b)
HIPS_WORLD = []


def fk(d, hips_w, frame=None):
    """Armature-space pose matrices for all bones; with frame given, also inserts the keyframes."""
    res = {}
    def walk(b, Mp):
        Mr = (Mp @ (b.parent.matrix_local.inverted() @ b.matrix_local)) if b.parent else b.matrix_local.copy()
        if b.name in d:
            q = MWi.to_quaternion() @ (d[b.name] @ vrm_rest[b.name])
            t = (MWi @ hips_w) if b.name == HIPS else Mr.translation
            Md = Matrix.Translation(t) @ q.to_matrix().to_4x4()
            if frame is not None:
                base = Mr.inverted() @ Md; pb = PB[b.name]
                pb.rotation_quaternion = base.to_quaternion(); pb.keyframe_insert('rotation_quaternion', frame=frame)
                if b.name == HIPS: pb.location = base.translation; pb.keyframe_insert('location', frame=frame)
        else:
            Md = Mr
        res[b.name] = Md
        for c in CHILDREN.get(b.name, []): walk(c, Md)
    for r in CHILDREN[None]: walk(r, Matrix())
    return res


# Foot-locked travel. Root motion from a clip rarely matches the feet after retargeting (ours also had a flipped sign),
# so the hips' horizontal path is derived from the feet: the lower toe is planted, the body moves relative to it.
rel = []
for ph in range(L + 1):
    d_, h_ = clip[ph]; M_ = fk(d_, Vector((0, 0, h_.z * ratio)))
    rel.append([MW @ M_[t].translation for t in TOES])
inc = []
for ph in range(L):
    (la, ra), (lb, rb) = rel[ph], rel[ph + 1]
    w = 1 / (1 + math.exp(-((ra.z + rb.z) - (la.z + lb.z)) / 0.012))   # w → 1 while the left foot is the lower one
    dv = -((lb - la) * w + (rb - ra) * (1 - w)); dv.z = 0; inc.append(dv)
cycle = sum(inc, Vector()); T = [Vector()]
for fr in range(N): T.append(T[-1] + inc[fr % L])
print(f'TRAVEL {L} frames/cycle, {cycle.length:.2f} m/cycle ({cycle.length / max(L, 1) * FPS:.2f} m/s, from the planted foot)', flush=True)
for fr in range(N):
    hw = T[fr] + Vector((0, 0, clip[fr % L][1].z * ratio)); HIPS_WORLD.append(hw); fk(clip[fr % L][0], hw, fr + 1)
sc.render.fps = FPS; sc.frame_start, sc.frame_end = 1, N

# blinks every ~3 s, slightly irregular (a living face; this is not body motion)
bk = O.get('blink_key', 'Fcl_EYE_Close')
if bk in KB:
    t = 1.1
    while t < N / FPS - 0.3:
        f = int(t * FPS) + 1
        for df, v in ((-1, 0), (2, 1), (3, 1), (7, 0)):
            KB[bk].value = v; KB[bk].keyframe_insert('value', frame=f + df)
        t += random.uniform(2.4, 3.8)

# ── spring bones (VRM 0.x secondary animation), baked with a Verlet chain like UniVRM's ─────────────────────────
sa = ARM.data.vrm_addon_extension.vrm0.secondary_animation
CHAIN = []; WOBBLE = [w.lower() for w in O.get('wobble_groups', ['tail'])]


def _tuned(comment, depth, rnd):
    c = (comment or '').lower()
    if 'hair' in c:   # looser tips, a little randomness per strand
        return max(0.18, 0.62 - 0.09 * (depth - 1)) * (1 + 0.15 * rnd), 0.32 * (1 - 0.15 * rnd), 0.22 + 0.06 * (depth - 1)
    return None


for g in sa.bone_groups:
    def add(name, depth, rnd, g=g):
        r = _tuned(g.comment, depth, rnd)
        c = (g.comment or '').lower()
        st, dr, gr = r if r else (g.stiffiness, g.drag_force,   # (sic) the add-on spells it "stiffiness"
                                  max(g.gravity_power, 0.15) if ('skirt' in c or 'sleeve' in c) else g.gravity_power)
        CHAIN.append((name, st, dr, gr, g.hit_radius, c))
        for ch in ARM.data.bones[name].children: add(ch.name, depth + 1, rnd)
    for b_ in g.bones:
        if b_.bone_name in ARM.data.bones: add(b_.bone_name, 1, random.uniform(-1, 1))
COLL = [o for o in bpy.data.objects if o.type == 'EMPTY' and '_collider_' in o.name]
state = {}; SUB = 3; DT = 1 / (FPS * SUB); _NOW = None
LIMBS = []
for s in ('left', 'right'):
    try: LIMBS.append((hb(s + 'Shoulder'), hb(s + 'UpperArm'), hb(s + 'UpperLeg'), hb(s + 'LowerLeg')))
    except KeyError: pass


def chain_step():
    pose = {}
    spheres = [(o.matrix_world.translation, o.empty_display_size * o.matrix_world.to_scale()[0]) for o in COLL]
    for sh, ua_, ul, ll in LIMBS:   # extra colliders: arms, and thighs so skirts/tails do not pass through while walking
        ua = PB[ua_]
        spheres += [(MW @ ua.head, 0.055), (MW @ ua.head.lerp(ua.tail, 0.45), 0.045), (MW @ PB[sh].head.lerp(ua.head, 0.5), 0.05)]
        for bn, r in ((ul, 0.075), (ll, 0.055)):
            lb = PB[bn]; spheres += [(MW @ lb.head.lerp(lb.tail, 0.35), r), (MW @ lb.head.lerp(lb.tail, 0.7), r * 0.9)]
    def grav_dir(c):
        if _NOW is None or not any(w in c for w in WOBBLE): return Vector((0, 0, -1))
        x = 0.7 * math.sin(0.55 * _NOW) + 0.25 * math.sin(1.31 * _NOW + 1.2); z3 = -0.35 + 0.2 * math.sin(0.37 * _NOW + 2.1)
        return Vector((x, -z3, -1)).normalized()
    for name, stiff, drag, grav, hit, c in CHAIN:
        pb = PB[name]; b = pb.bone; p = b.parent
        Mp = pose.get(p.name) if p.name in pose else pb.parent.matrix
        M0 = Mp @ (p.matrix_local.inverted() @ b.matrix_local)
        head = MW @ M0.translation; rest_dir = (MW.to_3x3() @ M0.to_3x3().col[1]).normalized()
        length = (MW.to_3x3() @ (M0.to_3x3().col[1] * b.length)).length
        if name not in state: state[name] = (head + rest_dir * length, head + rest_dir * length)
        cur, prev = state[name]
        for _ in range(SUB):
            nxt = cur + (cur - prev) * (1 - drag) + rest_dir * stiff * DT + grav_dir(c) * grav * DT
            nxt = head + (nxt - head).normalized() * length
            for cc, r in spheres:
                d_ = nxt - cc
                if d_.length < r + hit: nxt = cc + d_.normalized() * (r + hit); nxt = head + (nxt - head).normalized() * length
            prev, cur = cur, nxt
        state[name] = (cur, prev)
        new_dir = (MWi.to_3x3() @ (cur - head)).normalized(); old_dir = M0.to_3x3().col[1].normalized()
        M = Matrix.Translation(M0.translation) @ (old_dir.rotation_difference(new_dir).to_matrix() @ M0.to_3x3()).to_4x4()
        pose[name] = M
        pb.rotation_quaternion = (M0.inverted() @ M).to_quaternion()


sc.frame_set(1)
for _ in range(60): chain_step()   # settle before frame 1
for f in range(1, N + 1):
    sc.frame_set(f); _NOW = (f - 1) / FPS; chain_step()
    for name, *_ in CHAIN: PB[name].keyframe_insert('rotation_quaternion', frame=f)
print('SPRING baked', len(CHAIN), 'bones', flush=True)

# ── toon material, built from each material's MToon data ───────────────────────────────────────────────────────
SUN = O.get('sun', 3.4)
SKIN, HAIR = O.get('skin_tag', 'SKIN'), O.get('hair_tag', 'HAIR')


def img_of(t):
    try: return t.index.source
    except Exception: return None


def vmul(nt, a, b):
    n = nt.nodes.new('ShaderNodeVectorMath'); n.operation = 'MULTIPLY'; nt.links.new(a, n.inputs[0])
    if isinstance(b, (int, float)): n.inputs[1].default_value = (b, b, b)
    else: nt.links.new(b, n.inputs[1])
    return n.outputs[0]


def toon_material(m):
    t = m.vrm_addon_extension.mtoon1; c = t.extensions.vrmc_materials_mtoon; p = t.pbr_metallic_roughness
    bimg, simg, eimg = img_of(p.base_color_texture), img_of(c.shade_multiply_texture), img_of(t.emissive_texture)
    if eimg and eimg.name.startswith('Shader_None'): eimg = None
    bf = list(p.base_color_factor); sf = list(c.shade_color_factor) + [1]; ef = list(t.emissive_factor) + [1]
    toony = c.shading_toony_factor; amode = t.alpha_mode; cutoff = t.alpha_cutoff; two_sided = t.double_sided
    skin = SKIN in m.name; hair = HAIR in m.name; cloth = not skin and not hair
    nt = m.node_tree; nt.nodes.clear(); New = nt.nodes.new; Lk = nt.links.new
    def math_(op, a, b, clamp=False):
        n = New('ShaderNodeMath'); n.operation = op; n.use_clamp = clamp
        for i, v in enumerate((a, b)):
            if isinstance(v, (int, float)): n.inputs[i].default_value = v
            else: Lk(v, n.inputs[i])
        return n.outputs[0]
    def mix(fac, a, b, mode='MIX'):
        n = New('ShaderNodeMix'); n.data_type = 'RGBA'; n.blend_type = mode
        for s, v in ((0, fac), (6, a), (7, b)):
            if isinstance(v, (int, float, tuple, list)): n.inputs[s].default_value = v
            else: Lk(v, n.inputs[s])
        return n.outputs[2]
    def tex(img):
        n = New('ShaderNodeTexImage'); n.image = img; n.interpolation = 'Cubic'; return n
    if bimg:
        bt = tex(bimg); base = mix(1.0, bt.outputs['Color'], tuple(bf), 'MULTIPLY'); alpha = math_('MULTIPLY', bt.outputs['Alpha'], bf[3])
    else:
        base = mix(0.0, tuple(bf), tuple(bf)); alpha = None
    shade = mix(1.0, tex(simg).outputs['Color'] if simg else base, tuple(sf), 'MULTIPLY')
    if not skin: shade = mix(1.0, shade, (0.90, 0.88, 1.0, 1), 'MULTIPLY')   # cool, slightly violet shadow on cloth and hair
    lit = mix(1.0, base, (1.0, 0.985, 0.96, 1), 'MULTIPLY')                   # warm sunlit side
    if cloth:   # dark fabric: lift the lit side to blue-grey (anime paint-over); the shadow side stays black → readable form
        lum = New('ShaderNodeRGBToBW'); Lk(base, lum.inputs[0])
        lift = math_('MULTIPLY', math_('POWER', math_('SUBTRACT', 1.0, lum.outputs[0], True), 4.0), O.get('dark_lift', 0.075))
        lit = mix(lift, lit, (0.86, 0.9, 1.0, 1), 'ADD')
    # lighting: white diffuse → Shader to RGB (includes cast shadows, so the leaf pattern shows) → soft threshold
    df = New('ShaderNodeBsdfDiffuse'); df.inputs['Color'].default_value = (1, 1, 1, 1)
    s2r = New('ShaderNodeShaderToRGB'); Lk(df.outputs[0], s2r.inputs[0])
    bw = New('ShaderNodeRGBToBW'); Lk(s2r.outputs[0], bw.inputs[0])
    v = math_('DIVIDE', bw.outputs[0], SUN)
    width = ((1 - toony) * 0.35 + 0.04) * (O.get('cloth_softness', 1.7) if cloth else 1.0); thr = O.get('threshold', 0.30)
    mr = New('ShaderNodeMapRange'); mr.interpolation_type = 'SMOOTHSTEP'; Lk(v, mr.inputs['Value'])
    mr.inputs['From Min'].default_value = thr - width; mr.inputs['From Max'].default_value = thr + width
    tt = mr.outputs[0]
    col = mix(tt, shade, lit)
    col = vmul(nt, col, math_('ADD', math_('MULTIPLY', math_('MINIMUM', v, 1.0), 0.14), 0.9))   # gentle gradient in each tone
    ao = New('ShaderNodeAmbientOcclusion'); ao.inputs['Distance'].default_value = 0.22
    col = vmul(nt, col, math_('ADD', math_('MULTIPLY', ao.outputs['AO'], 0.24), 0.76))
    lw = New('ShaderNodeLayerWeight'); lw.inputs['Blend'].default_value = 0.45
    rim = math_('MULTIPLY', math_('POWER', lw.outputs['Facing'], 3.0), math_('ADD', math_('MULTIPLY', tt, 0.6), 0.25))
    rim = math_('MULTIPLY', rim, O.get('rim', 0.22) * (0.6 if skin else 1.0))
    col = mix(rim, col, (1.0, 0.96, 0.98, 1), 'ADD')
    if cloth:   # velvet sheen: broad, toward lit silhouette edges; a broad glow, not a highlight blob (blobs read as latex)
        lw2 = New('ShaderNodeLayerWeight'); lw2.inputs['Blend'].default_value = 0.6
        vel = math_('MULTIPLY', math_('MULTIPLY', math_('POWER', lw2.outputs['Facing'], 1.6), tt), O.get('velvet', 0.07))
        col = mix(vel, col, (0.85, 0.89, 1.0, 1), 'ADD')
    gl = New('ShaderNodeBsdfGlossy'); gl.inputs['Roughness'].default_value = 0.28 if hair else (0.5 if skin else 0.4)
    g2r = New('ShaderNodeShaderToRGB'); Lk(gl.outputs[0], g2r.inputs[0]); gbw = New('ShaderNodeRGBToBW'); Lk(g2r.outputs[0], gbw.inputs[0])
    gmr = New('ShaderNodeMapRange'); gmr.interpolation_type = 'SMOOTHSTEP'; Lk(math_('DIVIDE', gbw.outputs[0], SUN), gmr.inputs['Value'])
    gmr.inputs['From Min'].default_value = 0.35; gmr.inputs['From Max'].default_value = 0.75
    strength = O.get('gloss_hair', 0.22) if hair else (O.get('gloss_skin', 0.03) if skin else O.get('gloss_cloth', 0.0))
    col = mix(math_('MULTIPLY', gmr.outputs[0], strength), col, (1.0, 0.97, 0.95, 1), 'ADD')
    if eimg:
        et = tex(eimg); col = mix(O.get('emission', 0.55), col, mix(1.0, et.outputs['Color'], tuple(ef), 'MULTIPLY'), 'ADD')
    em = New('ShaderNodeEmission'); Lk(col, em.inputs['Color'])
    out = New('ShaderNodeOutputMaterial')
    if alpha is not None and amode in ('MASK', 'BLEND'):
        tr = New('ShaderNodeBsdfTransparent'); ms = New('ShaderNodeMixShader')
        fa = math_('GREATER_THAN', alpha, cutoff) if amode == 'MASK' else alpha
        Lk(fa, ms.inputs[0]); Lk(tr.outputs[0], ms.inputs[1]); Lk(em.outputs[0], ms.inputs[2]); Lk(ms.outputs[0], out.inputs[0])
    else:
        Lk(em.outputs[0], out.inputs[0])
    m.surface_render_method = 'BLENDED' if amode == 'BLEND' else 'DITHERED'
    m.use_backface_culling = not two_sided
    try: m.use_transparent_shadow = True
    except Exception: pass


def outline_material(m, src):
    """The add-on's inverted-hull outline, coloured with the surface's own texture darkened toward violet (not black)."""
    p = src.vrm_addon_extension.mtoon1.pbr_metallic_roughness; img = img_of(p.base_color_texture)
    nt = m.node_tree; cull = m.use_backface_culling; nt.nodes.clear()
    em = nt.nodes.new('ShaderNodeEmission'); out = nt.nodes.new('ShaderNodeOutputMaterial'); nt.links.new(em.outputs[0], out.inputs[0])
    dark = (0.30, 0.24, 0.34, 1)
    if img:
        tx = nt.nodes.new('ShaderNodeTexImage'); tx.image = img
        mx = nt.nodes.new('ShaderNodeMix'); mx.data_type = 'RGBA'; mx.blend_type = 'MULTIPLY'; mx.inputs[0].default_value = 1.0
        nt.links.new(tx.outputs['Color'], mx.inputs[6]); mx.inputs[7].default_value = dark; nt.links.new(mx.outputs[2], em.inputs['Color'])
    else:
        em.inputs['Color'].default_value = tuple(x * y for x, y in zip(p.base_color_factor, dark))
    m.use_backface_culling = cull


if TOON:
    sources = {m.name: m for m in bpy.data.materials if not m.name.startswith('MToon Outline')}
    n_ = 0
    for m in list(bpy.data.materials):
        if m.name.startswith('MToon Outline'):
            mm = re.match(r'MToon Outline \((.*)\)(\.\d+)?$', m.name)
            if mm and mm.group(1) in sources and m.node_tree: outline_material(m, sources[mm.group(1)])
        elif m.node_tree and m.vrm_addon_extension.mtoon1.enabled:
            toon_material(m); n_ += 1
    print('MATERIALS toon', n_, flush=True)

# ── set: paved courtyard, wall behind, an invisible canopy overhead that casts dappled leaf shadow ──────────────
step = cycle / ratio
heading = step.normalized() if step.length > 1e-4 else Vector((0, -1, 0))
speed = step.length * ratio / max(L, 1)        # m / frame


def material(name):
    m = bpy.data.materials.new(name); m.use_nodes = True; return m, m.node_tree


def plane(name, size, loc, rot=(0, 0, 0)):
    bpy.ops.mesh.primitive_plane_add(size=1, location=loc, rotation=rot); o = bpy.context.active_object; o.name = name
    o.scale = (size[0], size[1], 1); return o


floor = plane('Floor', (80, 80), (0, 0, 0))
m, nt = material('Paving'); bs = nt.nodes['Principled BSDF']; bs.inputs['Roughness'].default_value = 0.85
br = nt.nodes.new('ShaderNodeTexBrick'); br.inputs['Scale'].default_value = 1.0
tc = nt.nodes.new('ShaderNodeTexCoord'); mp = nt.nodes.new('ShaderNodeMapping'); mp.inputs['Scale'].default_value = (0.9, 1.8, 1)
nt.links.new(tc.outputs['Object'], mp.inputs[0]); nt.links.new(mp.outputs[0], br.inputs['Vector'])
br.inputs['Color1'].default_value = (0.47, 0.46, 0.44, 1); br.inputs['Color2'].default_value = (0.52, 0.51, 0.49, 1)
br.inputs['Mortar'].default_value = (0.36, 0.35, 0.34, 1); br.inputs['Mortar Size'].default_value = 0.012; br.offset = 0.0
nz = nt.nodes.new('ShaderNodeTexNoise'); nz.inputs['Scale'].default_value = 6.0; nz.inputs['Detail'].default_value = 8
nt.links.new(tc.outputs['Object'], nz.inputs['Vector'])
mx = nt.nodes.new('ShaderNodeMix'); mx.data_type = 'RGBA'; mx.blend_type = 'OVERLAY'; mx.inputs[0].default_value = 0.25
nt.links.new(br.outputs['Color'], mx.inputs[6]); nt.links.new(nz.outputs['Color'], mx.inputs[7]); nt.links.new(mx.outputs[2], bs.inputs['Base Color'])
floor.data.materials.append(m)

side = 1 if heading.y > 0 else -1
wall_y = -4.5 * side                    # behind the character, as seen from the camera
wall = plane('Wall', (60, 3.2), (0, wall_y, 1.6), (math.radians(90), 0, 0))
m, nt = material('Wall'); bs = nt.nodes['Principled BSDF']; bs.inputs['Base Color'].default_value = (0.66, 0.66, 0.66, 1)
bs.inputs['Roughness'].default_value = 0.55; bs.inputs['Metallic'].default_value = 0.35
wv = nt.nodes.new('ShaderNodeTexWave'); wv.wave_type = 'BANDS'; wv.bands_direction = 'X'; wv.inputs['Scale'].default_value = 30
tc = nt.nodes.new('ShaderNodeTexCoord'); nt.links.new(tc.outputs['Object'], wv.inputs['Vector'])
bu = nt.nodes.new('ShaderNodeBump'); bu.inputs['Strength'].default_value = 0.25; nt.links.new(wv.outputs['Fac'], bu.inputs['Height'])
nt.links.new(bu.outputs['Normal'], bs.inputs['Normal']); wall.data.materials.append(m)
curb = plane('Curb', (60, 0.22), (0, wall_y + 0.12 * side, 0.11), (math.radians(90), 0, 0))
m, nt = material('Curb'); nt.nodes['Principled BSDF'].inputs['Base Color'].default_value = (0.62, 0.62, 0.6, 1); curb.data.materials.append(m)

canopy = plane('Canopy', (14, 30), tuple(heading * 4 + Vector((0, 0, 5.0))))
# Apply the scale: with an unapplied 14×30 scale the Object-space textures stretch into 10 m blobs.
bpy.ops.object.select_all(action='DESELECT'); canopy.select_set(True); bpy.context.view_layer.objects.active = canopy
bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
for a_ in ('visible_camera', 'visible_diffuse', 'visible_glossy', 'visible_transmission', 'visible_volume_scatter'): setattr(canopy, a_, False)
m, nt = material('Canopy'); nt.nodes.clear(); New = nt.nodes.new; Lk = nt.links.new
# Real foliage = big irregular clumps (noise) × small light holes inside them (voronoi). Voronoi alone looks dalmatian.
tc = New('ShaderNodeTexCoord'); mp = New('ShaderNodeMapping'); Lk(tc.outputs['Object'], mp.inputs[0])
cl = New('ShaderNodeTexNoise'); cl.inputs['Scale'].default_value = O.get('canopy_clump', 0.42); cl.inputs['Detail'].default_value = 7
cl.inputs['Roughness'].default_value = 0.62; Lk(mp.outputs[0], cl.inputs['Vector'])
clm = New('ShaderNodeMapRange'); Lk(cl.outputs['Fac'], clm.inputs['Value'])
clm.inputs['From Min'].default_value = O.get('canopy_threshold', 0.5); clm.inputs['From Max'].default_value = O.get('canopy_threshold', 0.5) + 0.035
vo = New('ShaderNodeTexVoronoi'); vo.inputs['Scale'].default_value = O.get('canopy_hole', 3.2); Lk(mp.outputs[0], vo.inputs['Vector'])
vom = New('ShaderNodeMapRange'); Lk(vo.outputs['Distance'], vom.inputs['Value'])
vom.inputs['From Min'].default_value = 0.22; vom.inputs['From Max'].default_value = 0.30
cov = New('ShaderNodeMath'); cov.operation = 'MULTIPLY'; Lk(clm.outputs[0], cov.inputs[0]); Lk(vom.outputs[0], cov.inputs[1])
tr = New('ShaderNodeBsdfTransparent'); df = New('ShaderNodeBsdfDiffuse'); ms = New('ShaderNodeMixShader'); out = New('ShaderNodeOutputMaterial')
Lk(cov.outputs[0], ms.inputs[0]); Lk(tr.outputs[0], ms.inputs[1]); Lk(df.outputs[0], ms.inputs[2]); Lk(ms.outputs[0], out.inputs[0])
m.surface_render_method = 'DITHERED'
try: m.use_transparent_shadow = True
except Exception: pass
canopy.data.materials.append(m)
for f_, x_ in ((1, 0.0), (N, 0.18)):    # slow drift in the wind
    mp.inputs['Location'].default_value = (x_, x_ * 0.4, 0); mp.inputs['Location'].keyframe_insert('default_value', frame=f_)

sun = bpy.data.lights.new('Sun', 'SUN'); sun.energy = SUN; sun.color = (1.0, 0.95, 0.88); sun.angle = math.radians(1.6)
sun_o = bpy.data.objects.new('Sun', sun); sc.collection.objects.link(sun_o)
right = heading.cross(Vector((0, 0, 1)))   # the character's right hand side
sd_ = O.get('sun_dir', (0.62, 0.42, 0.66))  # where the light comes FROM: front, character's right, above
nd = -(heading * sd_[0] + right * sd_[1] + Vector((0, 0, sd_[2]))).normalized()
sun_o.rotation_euler = Vector((0, 0, -1)).rotation_difference(nd).to_euler()
# No self-shadow on the character: coarse VRoid polygons cast faceted blotches onto themselves in the sun's shadow map,
# and the toon threshold amplifies them (a finer shadow map made it WORSE; shadows off was perfectly smooth).
# Sun 1 lights only the character and only the canopy may block it; sun 2 (identical) lights the set with all shadows,
# so the character still casts its shadow on the floor.
if TOON and O.get('split_sun', True):
    def coll(name, objs):
        c = bpy.data.collections.new(name)
        for o in objs: c.objects.link(o)
        return c
    char = [o for o in bpy.data.objects if o.type == 'MESH' and o.parent == ARM]
    sun_o.light_linking.receiver_collection = coll('SunCharacter', char)
    sun_o.light_linking.blocker_collection = coll('SunBlockers', [canopy])
    sun2 = bpy.data.objects.new('SunSet', sun); sc.collection.objects.link(sun2); sun2.rotation_euler = sun_o.rotation_euler
    sun2.light_linking.receiver_collection = coll('SunSetReceivers', [floor, wall, curb])
    print('SUN split:', len(char), 'character meshes', flush=True)

w = bpy.data.worlds.new('Sky'); sc.world = w; w.use_nodes = True; nt = w.node_tree; nt.nodes.clear()
lp = nt.nodes.new('ShaderNodeLightPath'); b1 = nt.nodes.new('ShaderNodeBackground'); b2 = nt.nodes.new('ShaderNodeBackground')
b1.inputs['Color'].default_value = (0.62, 0.70, 0.82, 1); b1.inputs['Strength'].default_value = O.get('sky', 0.38)
b2.inputs['Color'].default_value = (0.80, 0.85, 0.92, 1); b2.inputs['Strength'].default_value = 1.0
ms = nt.nodes.new('ShaderNodeMixShader'); wo = nt.nodes.new('ShaderNodeOutputWorld')
nt.links.new(lp.outputs['Is Camera Ray'], ms.inputs[0]); nt.links.new(b1.outputs[0], ms.inputs[1]); nt.links.new(b2.outputs[0], ms.inputs[2])
nt.links.new(ms.outputs[0], wo.inputs[0])

# ── cameras ────────────────────────────────────────────────────────────────────────────────────────────────────
cam = bpy.data.objects.new('Camera', bpy.data.cameras.new('Camera')); sc.collection.objects.link(cam); sc.camera = cam
sc.render.resolution_x, sc.render.resolution_y = O.get('size', (1080, 1920)); sc.render.resolution_percentage = O.get('resolution_pct', 100)


def look(pos, target):
    cam.location = pos; cam.rotation_euler = (target - pos).to_track_quat('-Z', 'Y').to_euler()


def place_camera(f, kind):
    if kind == 'video':     # steady dolly backwards at the average walking speed, from the front, slightly low
        P = heading * speed * (f - 1); cam.data.lens = 50
        look(P + heading * 3.3 + Vector((0, 0, 0.92)), P + Vector((0, 0, 0.86))); return
    h = HIPS_WORLD[min(f - 1, len(HIPS_WORLD) - 1)]; P = Vector((h.x, h.y, 0))
    if kind == 'front':
        cam.data.lens = 50; look(P + heading * 3.2 + Vector((0, 0, 0.95)), P + Vector((0, 0, 0.86)))
    elif kind == 'three_quarter':
        a = math.radians(32); d = (heading * math.cos(a) - right * math.sin(a)) * 3.1
        cam.data.lens = 50; look(P + d + Vector((0, 0, 1.15)), P + Vector((0, 0, 0.86)))
    elif kind == 'portrait':
        a = math.radians(24); d = (heading * math.cos(a) - right * math.sin(a)) * 1.75
        hz = (MW @ PB[HEAD].head).z
        cam.data.lens = 85; look(P + d + Vector((0, 0, hz - 0.02)), Vector((P.x, P.y, hz - 0.07)))


# ── render ─────────────────────────────────────────────────────────────────────────────────────────────────────
sc.render.engine = 'BLENDER_EEVEE'
sc.view_settings.view_transform = 'Standard'; sc.view_settings.look = 'None'   # no filmic curve over the toon colours
ee = sc.eevee
for k, v in (('taa_render_samples', O.get('samples', 64)), ('use_shadows', True), ('shadow_ray_count', 2), ('shadow_step_count', 8),
             ('use_raytracing', True), ('fast_gi_method', 'GLOBAL_ILLUMINATION'), ('use_fast_gi', True)):
    try: setattr(ee, k, v)
    except Exception as e: print('EEVEE', k, e)
if O.get('bloom', 0.35):
    ng = bpy.data.node_groups.new('Bloom', 'CompositorNodeTree')
    ng.interface.new_socket('Image', in_out='OUTPUT', socket_type='NodeSocketColor')
    rl = ng.nodes.new('CompositorNodeRLayers'); gl = ng.nodes.new('CompositorNodeGlare'); go = ng.nodes.new('NodeGroupOutput')
    try: gl.inputs['Type'].default_value = 'Bloom'
    except Exception: pass
    gl.inputs['Threshold'].default_value = 0.85; gl.inputs['Strength'].default_value = O.get('bloom', 0.35)
    try: gl.inputs['Size'].default_value = 0.55
    except Exception: pass
    ng.links.new(rl.outputs['Image'], gl.inputs['Image']); ng.links.new(gl.outputs[0], go.inputs[0])
    sc.compositing_node_group = ng

im = sc.render.image_settings
for s in O.get('stills', []):
    sc.frame_set(s['frame']); place_camera(s['frame'], s['cam'])
    im.media_type = 'IMAGE'; im.file_format = 'PNG'
    sc.render.filepath = os.path.join(OUT, f"{s.get('name', s['cam'])}_{VARIANT}{O.get('suffix', '')}.png"); bpy.ops.render.render(write_still=True)
    print('STILL', sc.render.filepath, flush=True)
if O.get('video'):
    for f in range(1, N + 1):
        place_camera(f, 'video'); cam.keyframe_insert('location', frame=f); cam.keyframe_insert('rotation_euler', frame=f)
    im.media_type = 'VIDEO'; im.file_format = 'FFMPEG'; ff = sc.render.ffmpeg; ff.format = 'MPEG4'; ff.codec = 'H264'; ff.constant_rate_factor = 'HIGH'
    sc.render.filepath = os.path.join(OUT, f"walk_{VARIANT}{O.get('suffix', '')}.mp4"); bpy.ops.render.render(animation=True)
    print('VIDEO', sc.render.filepath, flush=True)
if O.get('save_blend'): bpy.ops.wm.save_as_mainfile(filepath=os.path.join(OUT, f'scene_{VARIANT}.blend'))
