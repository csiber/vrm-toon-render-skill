---
name: vrm-toon-render
description: Game-quality anime/toon rendering of a VRM (VRoid) character in Blender EEVEE, the soft gacha-trailer look - custom toon shader built from the VRM's MToon data, sphere-mapped face normals, a sun with no self-shadow faceting, dappled leaf shadow, 4x AI-upscaled textures, a mocap walk with no foot sliding, baked spring bones for hair/tail/skirt. Use when asked to render a VRM/VRoid avatar as a polished anime still, portrait, turntable or walk clip in Blender, to make a VRM look "like a gacha game" instead of flat MToon, or to fix faceted shading, flat black clothes, blurry textures or foot sliding on a VRM render.
---

# VRM toon render (Blender + EEVEE)

The target look is a modern anime gacha game trailer: a two-tone shadow edge that is soft and clean, a cool violet shadow color, warm sunlight,
dappled leaf shadows that cross the body, a thin colored outline, and readable dark clothes. Plain VRM MToon in Blender looks flat and
faceted, and the textures look pixelated up close. This skill rebuilds every material from the VRM's own MToon parameters, so it works on
any VRM without hand-tuning per material.

Everything is in `scripts/`. The numbers come from iterating against reference footage, and every fix below was measured, not guessed.

## Requirements
- Blender 5.x (tested 5.3) with the **VRM Add-on for Blender** extension (tested 4.10.5). EEVEE.
- A motion clip as FBX whose bones are **named like the VRM's bones** (a clip generated for this exact character by a motion service, or
  any mocap you retargeted onto the VRM in Blender and exported). A walk cycle works best for the default set and cameras.
- Optional, for the texture upscale: a CUDA GPU, Python with torch + spandrel + pillow (ComfyUI portable's embedded Python has them), and
  `RealESRGAN_x4plus_anime_6B.pth` (BSD-3-Clause, Real-ESRGAN releases on GitHub).

## Workflow
1. **Textures (optional, recommended):**
   `blender -b -P scripts/extract_textures.py -- model.vrm tex/orig`
   `python scripts/upscale_textures.py tex/orig tex/4x RealESRGAN_x4plus_anime_6B.pth 4096`
   VRoid textures are 1024-2048 px, and at portrait distance the cloth and eyes look pixelated. The anime model keeps line art crisp.
2. **Draft:** write `draft.json`:
   `{"frames": 60, "resolution_pct": 50, "samples": 16, "textures": "tex/4x", "stills": [{"frame": 40, "cam": "portrait"}, {"frame": 22, "cam": "three_quarter"}, {"frame": 40, "cam": "front"}]}`
   then `blender -b -P scripts/vrm_toon.py -- model.vrm walk.fbx out/draft draft.json`.
   Add `{"variant": "plain"}` in a second file for the add-on's own MToon look, as a before/after comparison.
3. **Look at the stills, then fix one thing at a time.** When something looks wrong, render a diagnostic first (for example shadows
   on vs off side by side), then change the shader. See "Failure modes".
4. **Measure the motion:** add `"save_blend": true`, then `blender -b out/draft/scene_toon.blend -P scripts/foot_slide.py`.
   Planted toes should move under 0.1 m/s. Our walk measured 0.03-0.06 m/s.
5. **Final:** `"resolution_pct": 100, "samples": 64, "frames": 180, "video": true`. 1080×1920, 180 frames takes about 10 min on an RTX 5060 Ti 16 GB.
   Before calling a video done, check a grid of every 4th frame plus 5-6 frames at full size. Hair clipping and floating accessories
   only show up there.

All options and their defaults are listed at the top of `vrm_toon.py`. The shader math, with every constant, is in
`references/shader.md`, which is also written as a spec for porting the look to a game engine.

## How the look is built (short)
- **Lighting is measured, not computed:** a white Diffuse BSDF → Shader to RGB → luminance / sun strength = `v`. This includes
  cast shadows, so the leaf pattern and the hair's shadow on the face reach the toon step. `t = smoothstep(thr ± width, v)`, and the width
  comes from MToon `shading_toony_factor`.
- **Colors from MToon:** `lerp(shade, lit, t)`. The shade is cooled toward violet on non-skin, the lit side is warmed. Dark cloth gets a
  blue-grey lift on the lit side and a broad velvet sheen, so a black outfit still reads as form.
- **Extras, all additive:** a rim, gloss on hair only (none on cloth), hair emission from the VRM, AO, bloom. Output is an Emission shader with the
  **Standard** view transform. Filmic/AgX would bend the toon colors.
- **Face:** custom normals transferred from an ellipsoid parented to the head bone (only on face skin, 85 %). This gives one clean anime shadow
  shape instead of a nose-and-cheek patchwork.
- **Sun split with light linking:** sun 1 lights only the character, and only the canopy may block it. Sun 2 (identical) lights the set with
  all shadows, so the character still casts its floor shadow.
- **Set:** paved floor, wall, and an invisible canopy plane (noise clumps × voronoi holes) that casts the dappled shadow and drifts slowly.

## Failure modes we hit, and the fixes (all verified)
- **`bpy.ops.import_scene.vrm` missing:** `read_factory_settings()` disables the add-on. Delete the objects instead.
- **Faceted triangles on the chest/cloth:** the character's self-shadow. Coarse VRoid polygons shadow themselves in the shadow map, and the toon
  threshold amplifies it. A finer shadow map made it **worse**, and shadows off was perfectly smooth → split the sun with light linking (above).
  Also add one subdivision render level on the body mesh, and widen the cloth threshold 1.7×.
- **Subdivision side effects:** thin box accessories (belts, straps) round off and detach if subdivided. If only the body is subdivided, its
  surface shrinks slightly and accessories sitting on it can **float**. Check hips and waist at full size, and either subdivide those too
  or leave the body alone.
- **Black clothes are a flat silhouette:** lift the lit side toward blue-grey `(1-lum)^4 · 0.075` and add the velvet sheen.
- **Black clothes look like latex:** that is a specular highlight blob on cloth. Cloth gloss = 0.
- **Leaf shadows are 10 m blobs:** the canopy plane's scale was not applied, so Object-space textures stretched. `transform_apply(scale=True)`.
- **Leaf shadows look dalmatian:** voronoi alone. Multiply big noise clumps by voronoi holes.
- **Hands above the head, character not moving:** the FBX arrived turned 180° around Z. The script measures the turn from the
  shoulder line and conjugates every delta with it. Also, VRoid hips are `use_connect` to the root, so disconnect them, or the hips cannot translate.
- **Moonwalk / foot sliding:** the clip's root motion did not match its feet (wrong sign, and 20 % too fast). The script ignores root motion and
  derives travel from the feet: whichever toe is lower is planted, and the body moves relative to it.
- **Outputs land in an odd folder:** Blender resolves relative render paths against the .blend, so use absolute paths.
- **Options get mangled over ssh (Windows):** pass options as a JSON file, not inline JSON.
- **Foot-slide measurement says "sliding" when it is not:** a walking toe lifts only 1-6 cm, so a fixed `z < 2 cm` test counts swing
  frames as planted. `foot_slide.py` uses "within 6 mm of the toe's lowest point".

## Limits
- This is a shading/lighting/motion pipeline. It does not fix the model. VRoid outfits are mostly textures on a body-hugging mesh, so
  clothes can still look painted on. Real hems, seams, thickness and wrinkles need modeling work (separate cloth meshes, solidified hems,
  baked normal maps, corrective shape keys).
- Spring bones use the VRM 0.x secondary-animation data. For VRM 1.0 spring bones, extend `CHAIN` building.
- Motion should come from capture or a motion model, not from hand-keyed procedural poses. Procedural walks look robotic next to this
  shading.
