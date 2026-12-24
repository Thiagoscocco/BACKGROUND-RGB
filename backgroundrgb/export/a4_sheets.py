import os
from itertools import chain, islice

import cv2
from PIL import Image, ImageDraw, ImageFont

from backgroundrgb.core.rendering import create_color_map, hide_straw
from backgroundrgb.export.files import unique_export_path

A4_PORTRAIT_300DPI = (2480, 3508)
PAGE_MARGIN = 30
LANCZOS = Image.Resampling.LANCZOS


def load_export_font(size):
    for font_name in ("arial.ttf", "DejaVuSans.ttf"):
        try:
            return ImageFont.truetype(font_name, size)
        except OSError:
            continue
    return ImageFont.load_default()


def _text_width(draw, text, font):
    return draw.textbbox((0, 0), text, font=font)[2]


def _fit_text(draw, text, font, max_width):
    while text and _text_width(draw, text, font) > max_width:
        text = text[:-4] + "..." if len(text) > 4 else text[:-1]
    return text


def _paste_centered(page, rgb_image, box_x, box_y, box_w, box_h):
    rendered = Image.fromarray(rgb_image)
    rendered.thumbnail((box_w, box_h), LANCZOS)
    page.paste(rendered, (box_x + (box_w - rendered.width) // 2, box_y + (box_h - rendered.height) // 2))


def _save_page(page, folder, name):
    page.save(unique_export_path(folder, name), dpi=(300, 300))


def save_grouped_a4(items, folder, render, on_item_done=None):
    items = iter(items)
    page_w, page_h = A4_PORTRAIT_300DPI
    gap = 20
    columns = 2
    cell_w = (page_w - 2 * PAGE_MARGIN - gap) // columns
    cell_h = (page_h - 2 * PAGE_MARGIN - 4 * gap) // 5
    label_h = 48
    label_font = load_export_font(30)

    page_number = 0
    item_number = 0
    while True:
        first_item = next(items, None)
        if first_item is None:
            break
        page_number += 1
        page = Image.new("RGB", A4_PORTRAIT_300DPI, "white")
        draw = ImageDraw.Draw(page)
        for offset, item in enumerate(chain((first_item,), islice(items, 9))):
            name, img, seg_map, discard_mask = item
            x = PAGE_MARGIN + (offset % columns) * (cell_w + gap)
            y = PAGE_MARGIN + (offset // columns) * (cell_h + gap)
            rgb = cv2.cvtColor(render(img, seg_map, discard_mask), cv2.COLOR_BGR2RGB)
            _paste_centered(page, rgb, x, y, cell_w, cell_h - label_h)
            item_number += 1
            if on_item_done is not None:
                on_item_done(item_number)
            label = _fit_text(draw, os.path.basename(name), label_font, cell_w - 12)
            draw.text((x + 4, y + cell_h - label_h + 8), label, fill="black", font=label_font)
        _save_page(page, folder, f"processamento_A4_{page_number:03d}.png")


def save_comparison_a4(items, folder, invert, ignore_straw, on_item_done=None):
    items = iter(items)
    page_w, page_h = A4_PORTRAIT_300DPI
    row_gap = 20
    image_gap = 20
    row_h = (page_h - 2 * PAGE_MARGIN - 3 * row_gap) // 4
    image_w = (page_w - 2 * PAGE_MARGIN - image_gap) // 2
    label_h = 64
    image_h = row_h - label_h
    font = load_export_font(30)
    small_font = load_export_font(26)
    left_x = PAGE_MARGIN
    right_x = PAGE_MARGIN + image_w + image_gap

    page_number = 0
    item_number = 0
    while True:
        first_item = next(items, None)
        if first_item is None:
            break
        page_number += 1
        page = Image.new("RGB", A4_PORTRAIT_300DPI, "white")
        draw = ImageDraw.Draw(page)
        for offset, item in enumerate(chain((first_item,), islice(items, 3))):
            name, img, seg_map, _discard_mask = item
            row_y = PAGE_MARGIN + offset * (row_h + row_gap)
            filename = _fit_text(draw, os.path.basename(name), font, page_w - 2 * PAGE_MARGIN)
            draw.text((left_x + 4, row_y + 2), filename, fill="black", font=font)
            draw.text((left_x + 4, row_y + 34), "Original", fill="black", font=small_font)
            draw.text((right_x + 4, row_y + 34), "Mapa", fill="black", font=small_font)

            shown_map = hide_straw(seg_map) if ignore_straw else seg_map
            map_rgb = cv2.cvtColor(create_color_map(shown_map, invert=invert), cv2.COLOR_BGR2RGB)
            _paste_centered(page, cv2.cvtColor(img, cv2.COLOR_BGR2RGB), left_x, row_y + label_h, image_w, image_h)
            _paste_centered(page, map_rgb, right_x, row_y + label_h, image_w, image_h)
            item_number += 1
            if on_item_done is not None:
                on_item_done(item_number)
        _save_page(page, folder, f"comparativo_A4_{page_number:03d}.png")
