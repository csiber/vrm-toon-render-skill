# extract_textures.py: save every image of a VRM as <image name>.png, ready for upscale_textures.py
#   blender -b -P extract_textures.py -- <model.vrm> <out_dir>
import bpy, os, sys
a = sys.argv[sys.argv.index('--') + 1:]
out = os.path.abspath(a[1]); os.makedirs(out, exist_ok=True)
for o in list(bpy.data.objects): bpy.data.objects.remove(o)   # not read_factory_settings(): that disables the VRM add-on
bpy.ops.import_scene.vrm(filepath=a[0])
for im in bpy.data.images:
    if im.size[0] == 0 or im.name.startswith(('Shader_None', 'Render', 'Viewer')): continue
    p = os.path.join(out, im.name + '.png')
    im2 = im.copy(); im2.filepath_raw = p; im2.file_format = 'PNG'; im2.save(); bpy.data.images.remove(im2)
    print('SAVED', im.name, tuple(im.size))
