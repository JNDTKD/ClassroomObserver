"""Teacher QR pairing payloads and offline SVG rendering.

The QR is generated locally with the bundled Nayuki qrcodegen library (MIT);
no network request or external chart service is involved. The Android app
only needs the short-lived code, host and port encoded in the QR.
"""
from __future__ import annotations

from urllib.parse import quote

from .qrcodegen import QrCode

PAIRING_SCHEME = "classroom-observer"
PAIRING_VERSION = 1


def build_pairing_payload(host: str, port: int, code: str) -> str:
    """Return the compact URI shown in the QR code.

    Example: classroom-observer://pair?host=192.168.1.20&port=8765&code=ABCD-EFGH&v=1
    """
    return (
        f"{PAIRING_SCHEME}://pair?host={quote(str(host or '').strip(), safe='')}"
        f"&port={int(port)}&code={quote(str(code or '').strip(), safe='')}"
        f"&v={PAIRING_VERSION}"
    )


def qr_svg(text: str, border: int = 4) -> str:
    """Render *text* as a crisp inline SVG (safe to place in innerHTML)."""
    qr = QrCode.encode_text(str(text), QrCode.Ecc.MEDIUM)
    size = qr.get_size()
    dim = size + border * 2
    parts: list[str] = []
    for y in range(size):
        x = 0
        while x < size:
            if not qr.get_module(x, y):
                x += 1
                continue
            start = x
            while x < size and qr.get_module(x, y):
                x += 1
            parts.append(f"M{start + border} {y + border}h{x - start}v1h-{x - start}z")
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {dim} {dim}" '
        'role="img" aria-label="手机配对二维码" shape-rendering="crispEdges">'
        f'<rect width="{dim}" height="{dim}" fill="#ffffff"/>'
        f'<path d="{"".join(parts)}" fill="#142b4d"/>'
        "</svg>"
    )
