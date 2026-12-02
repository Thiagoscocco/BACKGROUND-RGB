import os
import tkinter as tk
from tkinter import ttk

import cv2
import numpy as np
from PIL import Image, ImageTk

from backgroundrgb.storage.images import ensure_horizontal_orientation

THUMB_W, THUMB_H, THUMB_GAP, STRIP_MARGIN = 128, 72, 10, 12
STRIP_HEIGHT = THUMB_H + 34


def _load_thumbnail(path):
    try:
        data = np.fromfile(path, dtype=np.uint8)
    except OSError:
        return None
    img = cv2.imdecode(data, cv2.IMREAD_REDUCED_COLOR_4) if data.size else None
    if img is None:
        return None
    img = ensure_horizontal_orientation(img)
    h, w = img.shape[:2]
    scale = max(THUMB_W / w, THUMB_H / h)
    img = cv2.resize(img, (max(THUMB_W, int(w * scale)), max(THUMB_H, int(h * scale))), interpolation=cv2.INTER_AREA)
    y = (img.shape[0] - THUMB_H) // 2
    x = (img.shape[1] - THUMB_W) // 2
    return Image.fromarray(cv2.cvtColor(img[y:y + THUMB_H, x:x + THUMB_W], cv2.COLOR_BGR2RGB))


class FilmstripMixin:
    def _build_filmstrip(self, region):
        self.filmstrip_region = region
        head = ttk.Frame(region, padding=(STRIP_MARGIN, 6, STRIP_MARGIN, 2))
        head.pack(fill="x")
        self.filmstrip_title_var = tk.StringVar()
        ttk.Label(head, textvariable=self.filmstrip_title_var, style="Value.TLabel").pack(side="left")
        self.btn_next_batch = self._tool_button(
            head, "next", tooltip="Próxima imagem (→)", command=self.load_next_batch_image, state="disabled"
        )
        self.btn_next_batch.pack(side="right")
        ttk.Label(head, textvariable=self.batch_info_var, style="Hint.TLabel").pack(side="right", padx=6)
        self.btn_prev_batch = self._tool_button(
            head, "prev", tooltip="Imagem anterior (←)", command=self.load_previous_batch_image, state="disabled"
        )
        self.btn_prev_batch.pack(side="right")
        self.filmstrip_canvas = tk.Canvas(region, height=STRIP_HEIGHT, highlightthickness=0)
        self.filmstrip_canvas.pack(fill="x")
        self.filmstrip_canvas.wheel_scroll = lambda delta: self.filmstrip_canvas.xview_scroll(
            -3 if delta > 0 else 3, "units"
        )
        self.filmstrip_canvas.bind("<Button-1>", self._on_filmstrip_click)
        self.filmstrip_canvas.bind("<Button-3>", self._on_filmstrip_menu)
        self.filmstrip_menu = tk.Menu(self, tearoff=False)
        self.filmstrip_menu.add_command(label="Remover do lote", command=self.remove_current_batch_image)
        self._thumbnails = {}
        self._thumbnail_job = None
        self._filmstrip_pack = region.pack_info()
        region.pack_forget()

    def _filmstrip_index_at(self, event):
        x = self.filmstrip_canvas.canvasx(event.x) - STRIP_MARGIN
        index = int(x // (THUMB_W + THUMB_GAP))
        if x < 0 or x - index * (THUMB_W + THUMB_GAP) > THUMB_W or not 0 <= index < len(self.batch_images):
            return None
        return index

    def _on_filmstrip_click(self, event):
        index = self._filmstrip_index_at(event)
        if index is not None and index != self.batch_index:
            self._load_batch_image_at_index(index)

    def _on_filmstrip_menu(self, event):
        index = self._filmstrip_index_at(event)
        if index is None:
            return
        if index != self.batch_index and not self._load_batch_image_at_index(index):
            return
        try:
            self.filmstrip_menu.tk_popup(event.x_root, event.y_root)
        finally:
            self.filmstrip_menu.grab_release()

    def _processed_batch_paths(self):
        if not self.processed_batch_details or self._batch_results_signature != self._current_batch_results_signature():
            return set()
        return set(self.processed_batch_details)

    def _refresh_filmstrip(self):
        visible = bool(self.batch_mode_var.get() and self.batch_images)
        region = self.filmstrip_region
        if visible and not region.winfo_manager():
            region.pack(**self._filmstrip_pack)
        elif not visible and region.winfo_manager():
            region.pack_forget()
        if not visible:
            return
        palette = self._palette
        canvas = self.filmstrip_canvas
        canvas.delete("all")
        processed = self._processed_batch_paths()
        pending = False
        for index, path in enumerate(self.batch_images):
            x = STRIP_MARGIN + index * (THUMB_W + THUMB_GAP)
            y = 6
            photo = self._thumbnails.get(path)
            if photo:
                canvas.create_image(x, y, image=photo, anchor="nw")
            else:
                pending = pending or path not in self._thumbnails
                canvas.create_rectangle(x, y, x + THUMB_W, y + THUMB_H, fill=palette["border"], width=0)
            if index == self.batch_index:
                canvas.create_rectangle(x - 3, y - 3, x + THUMB_W + 3, y + THUMB_H + 3, outline=palette["accent"], width=3)
            if os.path.abspath(path) in processed:
                canvas.create_oval(x + THUMB_W - 20, y + 4, x + THUMB_W - 4, y + 20, fill="#2f9e44", outline="white")
                canvas.create_text(x + THUMB_W - 12, y + 12, text="✓", fill="white", font=("Segoe UI", 8, "bold"))
            name = self.batch_display_names.get(path, os.path.basename(path))
            if len(name) > 22:
                name = name[:20] + "…"
            canvas.create_text(x + 1, y + THUMB_H + 12, text=name, anchor="w", fill=palette["muted"], font=("Segoe UI", 8))
        total_width = STRIP_MARGIN * 2 + len(self.batch_images) * (THUMB_W + THUMB_GAP)
        canvas.configure(scrollregion=(0, 0, total_width, STRIP_HEIGHT))
        self._scroll_filmstrip_to_current(total_width)
        title = f"{self._batch_source_name()} · {len(self.batch_images)} imagem(ns)"
        if processed:
            title += f" · {len(processed)} processada(s)"
        self.filmstrip_title_var.set(title)
        if pending and self._thumbnail_job is None:
            self._thumbnail_job = self.after(10, self._load_next_thumbnail)

    def _scroll_filmstrip_to_current(self, total_width):
        if not 0 <= self.batch_index < len(self.batch_images):
            return
        canvas = self.filmstrip_canvas
        view_w = canvas.winfo_width()
        if view_w <= 1 or total_width <= view_w:
            return
        x = STRIP_MARGIN + self.batch_index * (THUMB_W + THUMB_GAP)
        left = canvas.canvasx(0)
        if x < left or x + THUMB_W > left + view_w:
            canvas.xview_moveto(max(0, x - (view_w - THUMB_W) / 2) / total_width)

    def _batch_source_name(self):
        if self.active_drive_parcel_index is not None and self.drive_parcels:
            return self.drive_parcels[self.active_drive_parcel_index]["name"]
        return os.path.basename(os.path.normpath(self.batch_folder_path)) or "Lote"

    def _load_next_thumbnail(self):
        self._thumbnail_job = None
        path = next((p for p in self.batch_images if p not in self._thumbnails), None)
        if path is None:
            return
        image = _load_thumbnail(path)
        self._thumbnails[path] = ImageTk.PhotoImage(image, master=self) if image is not None else None
        self._refresh_filmstrip()
