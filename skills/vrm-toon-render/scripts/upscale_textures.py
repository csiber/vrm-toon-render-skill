# upscale_textures.py <in_dir> <out_dir> <model.pth> [max_side=4096]: 4x upscale of anime textures.
# Model: RealESRGAN_x4plus_anime_6B.pth (BSD-3-Clause, github.com/xinntao/Real-ESRGAN releases).
# Needs torch (CUDA) + spandrel + pillow + numpy; the Python that ships with ComfyUI portable has all of them.
# RGB goes through the model; the alpha channel is resized with Lanczos (the model would smear cut-out edges).
# Tiled (512 px, 32 px overlap), so it fits beside other jobs on a 16 GB GPU.
import sys, os, torch, numpy as np
from PIL import Image
from spandrel import ModelLoader
src, dst, mp = sys.argv[1], sys.argv[2], sys.argv[3]; max_side = int(sys.argv[4]) if len(sys.argv) > 4 else 4096
os.makedirs(dst, exist_ok=True)
model = ModelLoader().load_from_state_dict(torch.load(mp, map_location='cpu', weights_only=True)).model.eval().cuda().half()
T, P = 512, 32


@torch.no_grad()
def upscale(rgb):
    x = torch.from_numpy(rgb).permute(2, 0, 1)[None].float().div(255).cuda().half()
    _, _, h, w = x.shape; out = torch.zeros((1, 3, h * 4, w * 4), device='cuda', dtype=torch.half)
    for y in range(0, h, T):
        for x0 in range(0, w, T):
            y1, x1 = max(0, y - P), max(0, x0 - P); y2, x2 = min(h, y + T + P), min(w, x0 + T + P)
            o = model(x[:, :, y1:y2, x1:x2]).clamp(0, 1)
            oy, ox = (y - y1) * 4, (x0 - x1) * 4; th, tw = min(T, h - y) * 4, min(T, w - x0) * 4
            out[:, :, y * 4:y * 4 + th, x0 * 4:x0 * 4 + tw] = o[:, :, oy:oy + th, ox:ox + tw]
    return (out[0].permute(1, 2, 0).float().cpu().numpy() * 255).round().astype(np.uint8)


for f in sorted(os.listdir(src)):
    if not f.lower().endswith('.png'): continue
    im = Image.open(os.path.join(src, f)); w, h = im.size
    if max(w, h) >= max_side: print('SKIP', f, w, h, flush=True); continue
    rgba = np.array(im.convert('RGBA')); big = Image.fromarray(upscale(rgba[:, :, :3]))
    if (rgba[:, :, 3] < 255).any():
        big.putalpha(Image.fromarray(rgba[:, :, 3]).resize(big.size, Image.LANCZOS))
    if max(big.size) > max_side:
        s = max_side / max(big.size); big = big.resize((round(big.size[0] * s), round(big.size[1] * s)), Image.LANCZOS)
    big.save(os.path.join(dst, f)); print('DONE', f, (w, h), '->', big.size, flush=True)
