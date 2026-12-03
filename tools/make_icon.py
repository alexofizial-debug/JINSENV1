"""Genera assets/jinsen.png y assets/jinsen.ico renderizando el núcleo (ejecutar una vez)."""
from pathlib import Path
import sys
import numpy as np
from PIL import Image

root = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(root))
from app.ui.core_render import CoreRenderer  # noqa: E402

r = CoreRenderer(512)
t = 0.0
for _ in range(90):
    t += 1 / 30
    r.step(t, "speaking", .55, "red")
fb = r.render(t)
img = r.to_bgra(fb)[..., [2, 1, 0]].astype(np.float32)
bl = np.kron(r.bloom(fb, 4)[..., [2, 1, 0]].astype(np.float32), np.ones((4, 4, 1)))
rgb = np.clip(img + bl * .6, 0, 255).astype(np.uint8)
# recorte para que el núcleo llene el icono y fondo casi negro
h = rgb.shape[0]; c = int(h * .15)
im = Image.fromarray(rgb[c:h - c, c:h - c]).resize((256, 256), Image.LANCZOS)
bg = Image.new("RGB", (256, 256), (10, 11, 14))
mask = Image.new("L", (256, 256), 0)
from PIL import ImageDraw
ImageDraw.Draw(mask).ellipse((4, 4, 252, 252), fill=255)
out = Image.new("RGBA", (256, 256), (0, 0, 0, 0))
out.paste(Image.blend(bg, im, 1.0), (0, 0), mask)
(root / "assets").mkdir(exist_ok=True)
out.save(root / "assets/jinsen.png")
out.save(root / "assets/jinsen.ico", sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
print("iconos generados")
