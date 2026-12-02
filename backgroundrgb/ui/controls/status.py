import os
import tkinter as tk

CLASS_NAMES = {0: "Solo", 1: "Palha", 2: "Planta"}


class StatusMixin:
    def _build_status(self, status_bar):
        self.status_bar = status_bar
        self.status_image_var = tk.StringVar()
        self.status_cursor_var = tk.StringVar()
        self.status_zoom_var = tk.StringVar()
        self.status_calibration_var = tk.StringVar()
        self.status_path_var = tk.StringVar()
        status_bar.add_segment(self.drive_status_var)
        for variable in (
            self.status_image_var, self.status_cursor_var, self.status_zoom_var,
            self.status_calibration_var, self.status_path_var,
        ):
            status_bar.add_segment(variable)
        self.drive_status_var.trace_add("write", lambda *_: self._update_drive_dot())

    def _update_drive_dot(self):
        connected = self.drive_client is not None
        self.status_bar.set_dot("#2f9e44" if connected else self._palette["muted"])

    def _update_image_status(self):
        self._refresh_export_options()
        if self.img_original is None:
            self.status_image_var.set("")
            self.status_path_var.set("")
            return
        h, w = self.img_original.shape[:2]
        path = self.current_image_path or ""
        name = self.batch_display_names.get(path, os.path.basename(path)) or "imagem"
        self.status_image_var.set(f"{name} · {w} × {h}")
        key = self.active_drive_parcel_key()
        self.status_path_var.set(key.describe() if key is not None else os.path.dirname(path))

    def _update_calibration_status(self):
        state = "pronta" if self.directed_engine.is_ready() else "pendente"
        name = self.active_calibration_name
        self.status_calibration_var.set(f"Calibração: {name} ({state})" if name else f"Calibração {state}")

    def _on_canvas_view_change(self):
        scale = self.canvas_view.display_scale()
        text = f"{round(scale * 100)}%" if scale else ""
        self.zoom_label_var.set(text)
        self.status_zoom_var.set(f"Zoom {text}" if text else "")
        if self.view_mode.get() == "Comparar":
            self.compare_view.refresh()

    def _on_canvas_pointer(self, point):
        if point is None or self.img_original is None:
            self.status_cursor_var.set("")
            return
        x, y = point
        text = f"({x}, {y})"
        seg_map = self._get_display_seg_map()
        if seg_map is not None and seg_map.shape[:2] == self.canvas_view.current_img.shape[:2]:
            discard = self.canvas_view.discard_mask
            if discard is not None and discard.shape == seg_map.shape and discard[y, x]:
                label = "Descarte"
            else:
                label = CLASS_NAMES.get(int(seg_map[y, x]), "")
                if self.invert_class_var.get() and label in ("Solo", "Palha"):
                    label = "Palha" if label == "Solo" else "Solo"
            text += f" · {label}"
        self.status_cursor_var.set(text)
