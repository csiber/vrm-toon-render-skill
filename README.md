# vrm-toon-render: an agent skill for gacha-quality anime renders of VRM characters in Blender

This is a skill for coding agents (Claude Code and others that read `SKILL.md`). It takes a **VRM / VRoid avatar** and a motion clip and renders
them in **Blender EEVEE** with a modern anime-game look. The output is a portrait, stills, and a walk video with a slow dolly camera.

Searching for this turns up generic Blender agent tooling and MToon shader ports, but nothing that encodes the *craft*. This skill is
that craft: what to build, in which order, and the fixes for what goes wrong:

- **Faceted triangles on the shading.** VRoid meshes shadow themselves. A finer shadow map makes it worse. The fix is a light-linked
  split sun, where the character takes only the leaf shadow and still casts its floor shadow.
- **Flat black clothes, or latex-looking ones.** A blue-grey lift on the lit side plus a velvet sheen, and no specular on cloth.
- **A patchy face.** Sphere-mapped face normals from an ellipsoid on the head bone.
- **Pixelated textures up close.** A 4× RealESRGAN anime upscale, tiled, with the alpha kept clean.
- **Moonwalking and foot sliding.** Travel is derived from the planted foot instead of the clip's root motion, and a measuring script checks it.
- **Hair, tail and skirt motion.** The VRM's spring bones are baked with a Verlet chain plus limb colliders.

The shader is rebuilt **from each material's own MToon data**, so it adapts to any VRM. `references/shader.md` is a complete spec with every
constant, also written for porting the look to Unreal/Unity (post-process toon, light function, etc.).

## Contents
```
skills/vrm-toon-render/
  SKILL.md                     workflow, how the look is built, failure modes and fixes
  references/shader.md         full shader/lighting spec with all constants (engine-port friendly)
  scripts/vrm_toon.py          the render: VRM + FBX clip → toon materials, set, sun split, cameras, stills/video
  scripts/extract_textures.py  dumps the VRM's images to PNG
  scripts/upscale_textures.py  4× anime upscale (RealESRGAN_x4plus_anime_6B via spandrel), tiled, alpha-safe
  scripts/foot_slide.py        measures planted-foot speed in the saved scene
```

## Install
Use one of these:
- `npx skills add https://github.com/csiber/vrm-toon-render-skill --skill vrm-toon-render`
- or copy `skills/vrm-toon-render/` into `~/.claude/skills/` (or your agent's skills folder).

## Requirements
- Blender 5.x (tested 5.3) and the **VRM Add-on for Blender** extension (tested 4.10.5).
- A motion FBX with the VRM's bone names (a clip generated for that character, or one retargeted onto it).
- Optional: CUDA, Python with torch + spandrel + pillow, and `RealESRGAN_x4plus_anime_6B.pth` for the texture upscale.

It was tested on a VRoid-made VRM 0.x avatar with an RTX 5060 Ti 16 GB. Draft stills take under a minute. A 1080×1920, 180-frame walk at 64 samples
takes about 10 minutes.

## Contributing
Field notes are welcome, especially for VRM 1.0 spring bones, non-VRoid VRMs, other set/lighting presets, and engine ports of the shader.
Please open an issue or PR with before/after images.

## License
MIT for this repository: the text and the scripts. The VRM add-on, Blender, the upscale model and your character/motion files are not
included and keep their own licenses. Make sure your avatar's VRM license allows the use you have in mind.

---
*Magyarul röviden:* ez egy skill AI-ügynököknek, amellyel egy VRM- (VRoid-) karakterből Blenderben gacha-játék minőségű anime-render
készül: tiszta toon-árnyék önárnyék-foltok nélkül, olvasható fekete ruha, gömbnormálos arc, lombárnyék, 4×-es textúra, csúszásmentes séta.
