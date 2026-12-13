"""Generate the full-resolution cutout without touching the source."""
from collections import deque
from pathlib import Path
from tempfile import NamedTemporaryFile

from PIL import Image, ImageChops, ImageFilter


def remove_exterior(image: Image.Image, threshold: int = 244) -> Image.Image:
    """Only flood four-connected near-white pixels reachable from the border."""
    rgb = image.convert("RGB")
    w, h = rgb.size
    r, g, b = rgb.split()
    minimum = ImageChops.darker(ImageChops.darker(r, g), b)
    eligible = bytearray(minimum.point(lambda v: int(v >= threshold)).tobytes())
    alpha = bytearray(b"\xff") * (w * h)
    queue: deque[int] = deque()

    def visit(i: int) -> None:
        if eligible[i]:
            eligible[i] = 0
            alpha[i] = 0
            queue.append(i)

    for x in range(w):
        visit(x)
        visit((h - 1) * w + x)
    for row in range(0, w * h, w):
        visit(row)
        visit(row + w - 1)

    while queue:
        i = queue.popleft()
        x = i % w
        if x:
            visit(i - 1)
        if x < w - 1:
            visit(i + 1)
        if i >= w:
            visit(i - w)
        if i < w * (h - 1):
            visit(i + w)

    mask = Image.frombytes("L", rgb.size, bytes(alpha))
    # Feather inward only at the boundary. Preserve enclosed whites and dark ink.
    rim = ImageChops.subtract(mask, mask.filter(ImageFilter.MinFilter(3)))
    softness = minimum.point(lambda v: max(0, min(220, (v - 160) * 3)))
    rgb.putalpha(ImageChops.subtract(mask, ImageChops.multiply(rim, softness)))
    return rgb


def ensure_cutout(source: Path, destination: Path) -> Path:
    if source.resolve() == destination.resolve():
        raise ValueError("Source and cache must be different files")
    if destination.exists() and destination.stat().st_mtime_ns >= source.stat().st_mtime_ns:
        return destination
    destination.parent.mkdir(parents=True, exist_ok=True)
    with Image.open(source) as original:
        transparent = original.mode == "RGBA" and original.getchannel("A").getextrema()[0] == 0
        result = original.copy() if transparent else remove_exterior(original)
    with NamedTemporaryFile(dir=destination.parent, delete=False) as temp:
        path = Path(temp.name)
    try:
        result.save(path, format="PNG")
        path.replace(destination)
    finally:
        path.unlink(missing_ok=True)
    return destination
