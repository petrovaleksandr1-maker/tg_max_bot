from __future__ import annotations

import asyncio
import io
from typing import Optional

from PIL import Image, ImageDraw, ImageFont

DEFAULT_OPACITY = 160
DEFAULT_PADDING = 16


async def add_watermark(image_bytes: bytes, text: str, font_path: Optional[str] = None) -> bytes:
    return await asyncio.to_thread(_add_watermark_sync, image_bytes, text, font_path)


def _add_watermark_sync(image_bytes: bytes, text: str, font_path: Optional[str]) -> bytes:
    with Image.open(io.BytesIO(image_bytes)).convert("RGBA") as base:
        width, height = base.size
        drawable = Image.new("RGBA", base.size)
        draw = ImageDraw.Draw(drawable)

        font_size = max(24, width // 20)
        font = ImageFont.truetype(font_path, font_size) if font_path else ImageFont.load_default()
        text_width, text_height = draw.textsize(text, font=font)
        position = (width - text_width - DEFAULT_PADDING, height - text_height - DEFAULT_PADDING)

        draw.text(position, text, font=font, fill=(255, 255, 255, DEFAULT_OPACITY))
        watermarked = Image.alpha_composite(base, drawable)

        output = io.BytesIO()
        watermarked.convert("RGB").save(output, format="JPEG", quality=90)
        return output.getvalue()
