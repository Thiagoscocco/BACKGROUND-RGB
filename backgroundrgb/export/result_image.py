import os

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

from backgroundrgb.config import AUTHOR_CREDIT, LOGO_PATH
from backgroundrgb.core.metrics import (
    calculate_percentages,
    calculate_percentages_with_discard,
    discard_percentage,
    invert_metrics,
    merge_straw_into_soil,
)
from backgroundrgb.core.rendering import (
    apply_discard_tint,
    create_color_map,
    create_overlay,
    hide_straw,
)


def render_result_image(img, seg_map, discard_mask, mode, invert, ignore_straw, with_footer):
    seg_for_display = hide_straw(seg_map) if ignore_straw else seg_map
    if mode == "Original":
        img_to_save = img.copy()
    elif mode == "Mapa":
        img_to_save = create_color_map(seg_for_display, invert=invert).copy()
    else:
        img_to_save = create_overlay(img, seg_for_display, invert=invert).copy()

    img_to_save = apply_discard_tint(img_to_save, discard_mask)

    if not with_footer:
        return img_to_save

    if discard_mask is not None:
        metrics = calculate_percentages_with_discard(seg_map, discard_mask)
    else:
        metrics = calculate_percentages(seg_map)
    if invert:
        metrics = invert_metrics(metrics)
    if ignore_straw:
        metrics = merge_straw_into_soil(metrics)

    return _add_footer(img_to_save, metrics, discard_percentage(discard_mask), ignore_straw)


def save_result_image(file_path, img):
    cv2.imwrite(file_path, img)


def _load_arial(size):
    font_file = "arial.ttf"
    candidates = [font_file, font_file.upper()]
    windir = os.environ.get("WINDIR")
    if windir:
        candidates += [
            os.path.join(windir, "Fonts", font_file),
            os.path.join(windir, "Fonts", font_file.upper()),
        ]
    candidates += [
        f"/usr/share/fonts/truetype/msttcorefonts/{name}"
        for name in (font_file, font_file.upper(), font_file.capitalize())
    ]
    for candidate in candidates:
        try:
            return ImageFont.truetype(candidate, size)
        except OSError:
            continue
    return ImageFont.load_default()


def _measure_text(draw_ctx, text, font):
    bbox = draw_ctx.textbbox((0, 0), text, font=font)
    return bbox[2] - bbox[0], bbox[3] - bbox[1]


def _paste_logo(canvas, path, max_height, image_size, footer_height, margin):
    w, h = image_size
    if not os.path.exists(path):
        return 0
    try:
        source = Image.open(path).convert("RGBA")
    except OSError:
        return 0
    logo = Image.new("RGBA", source.size, (70, 70, 70, 0))
    logo.putalpha(source.getchannel("A"))
    logo.thumbnail((max(int(max_height * 1.7), max_height), max_height), Image.Resampling.LANCZOS)
    x = max(0, min(margin, w - logo.width))
    y = h + (footer_height - logo.height) // 2
    canvas.paste(logo, (x, y), logo)
    return logo.width


def _centered_x(text_width, safe_left, safe_right, text_safe_width):
    max_x = safe_right - text_width
    if max_x < safe_left:
        return safe_left
    return min(safe_left + max((text_safe_width - text_width) // 2, 0), max_x)


def _add_footer(img_to_save, metrics, discard_pct, ignore_straw):
    h, w, _ = img_to_save.shape
    rodape_h = max(int(h * 0.12), 110)
    rodape = 255 * np.ones((rodape_h, w, 3), dtype=np.uint8)
    final_img_pil = Image.fromarray(cv2.cvtColor(np.vstack((img_to_save, rodape)), cv2.COLOR_BGR2RGB))
    draw = ImageDraw.Draw(final_img_pil)

    legend_font = _load_arial(max(28, int(rodape_h * 0.32)))
    secondary_font = _load_arial(max(22, int(rodape_h * 0.26)))
    dev_font = _load_arial(max(16, int(rodape_h * 0.2)))

    if ignore_straw:
        main_line = f"PLANTA {metrics['planta_%']:.2f}%   |   SOLO {metrics['solo_%']:.2f}%"
    else:
        main_line = (
            f"PLANTA {metrics['planta_%']:.2f}%   |   PALHA {metrics['palha_%']:.2f}%"
            f"   |   SOLO {metrics['solo_%']:.2f}%"
        )

    edge_margin = max(int(w * 0.015), int(rodape_h * 0.08))
    inner_spacing = int(rodape_h * 0.12)
    logo_width = _paste_logo(
        final_img_pil, str(LOGO_PATH), int(rodape_h * 0.82), (w, h), rodape_h, edge_margin
    )

    safe_left = edge_margin + logo_width + inner_spacing
    safe_right = w - (edge_margin + inner_spacing)
    if safe_right <= safe_left:
        safe_left = edge_margin
        safe_right = w - edge_margin
    text_safe_width = max(80, safe_right - safe_left)

    main_w, main_h = _measure_text(draw, main_line, legend_font)
    main_x = _centered_x(main_w, safe_left, safe_right, text_safe_width)
    main_y = max(h + int(rodape_h * 0.18), h + int(rodape_h * 0.32) - main_h // 2)
    draw.text((main_x, main_y), main_line, font=legend_font, fill=(0, 0, 0))

    if discard_pct is not None:
        discard_text = f"DESCARTE {discard_pct:.2f}%"
        discard_w, discard_h = _measure_text(draw, discard_text, secondary_font)
        discard_x = _centered_x(discard_w, safe_left, safe_right, text_safe_width)
        discard_y = min(
            h + rodape_h - discard_h - int(rodape_h * 0.15),
            main_y + main_h + int(rodape_h * 0.12)
        )
        draw.text((discard_x, discard_y), discard_text, font=secondary_font, fill=(0, 0, 0))

    dev_w, dev_h = _measure_text(draw, AUTHOR_CREDIT, dev_font)
    dev_x = w - dev_w - max(edge_margin, int(rodape_h * 0.05))
    dev_y = max(h + rodape_h // 2 + int(rodape_h * 0.02), h + int(rodape_h * 0.55))
    dev_y = min(dev_y, h + rodape_h - dev_h - int(rodape_h * 0.05))
    draw.text((dev_x, dev_y), AUTHOR_CREDIT, font=dev_font, fill=(70, 70, 70))

    return cv2.cvtColor(np.array(final_img_pil), cv2.COLOR_RGB2BGR)
