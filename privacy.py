"""Local privacy firewall: mask sensitive screenshot regions before encoding/upload."""
from PIL import ImageDraw

def redact_image(img, boxes, label="REDACTED"):
    """Black out (x, y, w, h) screenshot-pixel boxes on `img` in place. Returns count masked."""
    if not boxes:
        return 0
    d = ImageDraw.Draw(img)
    iw, ih = img.size
    masked = 0
    for box in boxes:
        x, y, w, h = (int(v) for v in box)
        x0, y0 = max(0, x), max(0, y)
        x1, y1 = min(iw, x + w), min(ih, y + h)
        if x1 <= x0 or y1 <= y0:
            continue
        d.rectangle((x0, y0, x1, y1), fill=(12, 16, 24), outline=(252, 163, 17), width=1)
        if x1 - x0 >= 64 and y1 - y0 >= 18:
            d.text((x0 + 4, y0 + 2), label, fill=(252, 163, 17))
        masked += 1
    return masked
