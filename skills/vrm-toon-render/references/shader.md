# Toon shader spec (Blender implementation in `scripts/vrm_toon.py`)

Every constant is the script default. MToon values are read per material from the VRM, so they exist in any engine
that imports VRM. Units: Blender meters, Z up, the VRM faces −Y. For Unreal (cm, X forward), multiply lengths by 100.

## 1. Measuring the light (the core idea)
White Diffuse BSDF → Shader to RGB → luminance → divided by the sun strength (`SUN = 3.4`):

    v = luminance(white diffuse lighting) / SUN      (sunlit ≈ cos θ + a little sky; in shadow ≈ 0.1)

`v` includes cast shadows (leaf pattern, the hair's shadow on the face), which a pure N·L toon shader cannot do.

Engine equivalents:
- **Post-process toon:** keep Default Lit materials, and in a post-process material compute
  `v = SceneColor (HDR, before tonemapping) / DiffuseColor (GBuffer) / sun intensity`. Use Custom Stencil to tell skin, hair and cloth
  apart. This reproduces the Blender image, leaf shadow included.
- **Unlit + own lighting (sun direction in a parameter collection):** simpler, but cast shadows must be brought in separately.

### 1b. No self-shadow (measured)
Coarse VRoid polygons shadow themselves in the sun's shadow map, and the toon step amplifies it into triangles on the chest. A finer shadow map
made it worse. With shadows off it was perfectly smooth.
- Blender: light linking. Sun 1 lights only the character, and its blocker collection holds only the canopy. Sun 2 (same settings) lights only the
  set, with all shadows, so the character keeps its floor shadow.
- Engine: keep "Cast Shadow" on the character for the floor, but keep self-shadow out of `v`. Options: lighting channels with a character-only
  sun that the character does not shadow, or `v` computed from N·L × light function (canopy).
- Also add one Catmull-Clark level on the body, but not on thin accessories (see SKILL.md).

## 2. Tone step
    thr   = 0.30
    width = (1 − toony) · 0.35 + 0.04        ; ×1.7 on cloth (softer, hides polygons)
            toony from MToon shading_toony_factor (VRoid: cloth/skin 0.75 → 0.1275, face 0.82, hair 0.84, eyes 0.94)
    t     = smoothstep(thr − width, thr + width, v)

## 3. Colors
    base  = BaseColorTex · base_color_factor
    shade = ShadeMultiplyTex (else base) · shade_color_factor
            · (0.90, 0.88, 1.00) on non-skin                              ← cool, slightly violet shadow
    lit   = base · (1.00, 0.985, 0.96)                                    ← warm sun
            + cloth only: (1 − lum(base))⁴ · 0.075 · (0.86, 0.90, 1.00)   ← dark fabric reads as form; its shadow stays black
    col   = lerp(shade, lit, t)
          · (0.90 + 0.14 · min(v, 1))                                     ← small gradient inside each tone
          · (0.76 + 0.24 · AO)                                            ← AO distance 0.22 m

"Skin" = material name contains `SKIN`, "hair" = `HAIR` (VRoid naming), "cloth" = everything else. All three can be overridden.

## 4. Additive terms
- **Rim:** F = facing (Layer Weight, blend 0.45; in an engine, Fresnel with exponent ≈ 3)
  `rim = F³ · (0.25 + 0.6 t) · 0.22` (×0.6 on skin) · (1.00, 0.96, 0.98)
- **Velvet (cloth only):** F₂ = facing (blend 0.6)
  `velvet = F₂^1.6 · t · 0.07 · (0.85, 0.89, 1.00)`
- **Gloss:** glossy BSDF lighting / SUN → smoothstep(0.35, 0.75); roughness hair 0.28, skin 0.5, cloth 0.4;
  strength hair 0.22, skin 0.03, **cloth 0** (a highlight blob on dark cloth reads as latex) · (1.00, 0.97, 0.95)
- **Emission:** + 0.55 · EmissiveTex · emissive_factor (VRoid hair highlight textures)

## 5. Output
Write the final color as-is: an Emission shader in Blender with the **Standard** view transform and no look. In an engine, write after
tonemapping or use a neutral tonemapper.
Alpha: MToon MASK → cutoff (alpha_cutoff, usually 0.5); BLEND (lashes, eye highlights, blush) → blended. double_sided = false → backface culling.

## 6. Outline
The VRM's own inverted-hull outline (the add-on builds it; widths come from MToon). Color = BaseColorTex · (0.30, 0.24, 0.34): dark and violet,
keeping the surface's hue, never pure black.

## 7. Face sphere normals
Only on face-skin vertices: transfer custom normals from an ellipsoid parented to the head bone, mix 0.85.

    centre = head bone head + (0, +0.012, +0.075) m      (+Y = slightly behind the head centre, and up)
    radii  = (0.092, 0.100, 0.112) m                      (width, depth, height)

In an engine, compute the normal in head-bone space, or bake it in a DCC. It must rotate with the head.

## 8. Lights, sky, post
- Sun: strength 3.4, color (1.00, 0.95, 0.88), angular diameter 1.6° (soft shadow edge).
  Direction the light comes from = front 0.62, character's right 0.42, above 0.66 (normalized).
- Sky (lighting): (0.62, 0.70, 0.82) · 0.38. Sky seen by the camera: (0.80, 0.85, 0.92) · 1.0.
- Bloom: threshold 0.85, strength 0.35, size 0.55.

## 9. Leaf shadow
An invisible, shadow-casting plane 5 m up (14 × 30 m along the walk, **scale applied**):

    clump = smoothstep(0.50, 0.535, Noise(pos; scale 0.42/m, detail 7, roughness 0.62))
    hole  = smoothstep(0.22, 0.30, VoronoiF1 distance(pos; scale 3.2/m))
    cover = clump · hole            (1 = leaf, 0 = light); drift 0.18 m over the clip

In an engine, use the same thing as a light function on the directional light, from world XY. It is cheaper than a plane.

## 10. Motion retarget (if you port it)
World-space rotation delta of each bone from the clip's rest pose, applied to the VRM rest pose. Turn the delta by the measured Z
rotation between the two rigs (shoulder line). Hip height is scaled by the hip-height ratio. Horizontal travel is integrated from the planted
(lower) toe, using a sigmoid weight on the toe height difference (scale 12 mm). In an engine this is root motion plus foot locking.
