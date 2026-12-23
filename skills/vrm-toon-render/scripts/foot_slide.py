# foot_slide.py: measure foot sliding in a saved scene (vrm_toon.py with "save_blend": true).
#   blender -b scene_toon.blend -P foot_slide.py -- [first_frame=1] [last_frame=60]
# Prints the toe speed while the toe is planted: within 6 mm of its own lowest height. (A fixed z < 2 cm test is wrong:
# a walking toe only lifts 1-6 cm, so swing frames would count as planted.) Planted toes should move < 0.1 m/s; 0.2+ is visible.
import bpy, sys
a = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else []
f0, f1 = (int(a[0]), int(a[1])) if len(a) > 1 else (1, 60)
sc = bpy.context.scene; ARM = next(o for o in bpy.data.objects if o.type == 'ARMATURE'); PB = ARM.pose.bones; MW = ARM.matrix_world
h = {b.bone: b.node.bone_name for b in ARM.data.vrm_addon_extension.vrm0.humanoid.human_bones if b.node.bone_name}
fps = sc.render.fps
for side in ('left', 'right'):
    bone = h.get(side + 'Toes') or h.get(side + 'Foot') or ARM.data.vrm_addon_extension.vrm1.humanoid.human_bones.__getattribute__(side + '_toes').node.bone_name
    prev = None; rows = []
    for f in range(f0, f1 + 1):
        sc.frame_set(f); p = MW @ PB[bone].head
        if prev is not None: rows.append((f, p.z, (p - prev).length * fps))
        prev = p.copy()
    low = min(r[1] for r in rows); planted = sorted(r[2] for r in rows if r[1] < low + 0.006)
    avg = sum(planted) / max(1, len(planted)); med = planted[len(planted) // 2] if planted else 0
    print(f'SLIDE {side}: {len(planted)}/{len(rows)} planted frames, planted speed mean {avg:.3f} median {med:.3f} m/s',
          '(OK)' if avg < 0.1 else '(SLIDING)')
