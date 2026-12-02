import tkinter as tk

import cv2
import numpy as np
from PIL import Image, ImageTk

from backgroundrgb.config import LOGO_PATH


class CanvasView(tk.Canvas):
    def __init__(self, parent):
        self._background_color = "#f5f5f5"
        super().__init__(parent, background=self._background_color, highlightthickness=0)
        self.image_tk = None
        self.image_id = None
        self.current_img = None
        self.discard_mask = None
        self.discard_actions = []
        self.discard_redo = []
        self.on_discard_change = None
        self.on_crop_callback = None
        self.on_history_change = None
        self.on_pointer = None
        self.view_listeners = []
        self._discard_update_id = None
        self.drawing = False
        self.start_x = None
        self.start_y = None
        self.show_discard = False
        self.draw_mode = False
        self.discard_tool = "rectangle"
        self.brush_size = 40
        self.brush_drawing = False
        self._brush_stroke = None
        self._brush_last_point = None
        self._brush_cursor_position = None
        self._brush_preview_id = None
        self.crop_mode = False
        self.crop_rect = None
        self.crop_temp = None
        self.crop_start = None
        self.crop_aspect = None
        self.watermark_id = None
        self.watermark_tk = None
        self._watermark_base = self._load_watermark_image()
        self._watermark_visible = False

        # selecoes direcionadas (solo/palha) desenhadas pelo usuario
        self.directed_target = None
        self.directed_rectangles = {"straw": [], "soil": []}
        self.directed_temp_rect = None
        self.directed_start = None
        self.directed_drawing = False

        self.base_width = 960
        self.base_height = 540
        self._display_rect = (0, 0, self.base_width, self.base_height)

        # controle de zoom/pan
        self.zoom_factor = 1.0
        self.min_zoom = 0.5
        self.max_zoom = 4.0
        self.offset_x = 0
        self.offset_y = 0
        self._render_size = (1, 1)
        self.is_panning = False
        self.pan_start = (0, 0)
        self.pan_origin = (0, 0)

        self.configure(width=self.base_width, height=self.base_height)

        self.bind("<ButtonPress-1>", self.start_draw)
        self.bind("<B1-Motion>", self.draw_rect)
        self.bind("<ButtonRelease-1>", self.end_draw)
        self.bind("<Motion>", self._on_pointer_motion)
        self.bind("<Leave>", self._on_pointer_leave)
        self.bind("<ButtonPress-3>", self._crop_start)
        self.bind("<B3-Motion>", self._crop_drag)
        self.bind("<ButtonRelease-3>", self._crop_end)
        self.bind("<Configure>", self._handle_resize)
        self.bind("<MouseWheel>", self._on_mousewheel)
        self.bind("<Button-4>", self._on_mousewheel_linux)
        self.bind("<Button-5>", self._on_mousewheel_linux)
        self.after(50, self._maybe_show_watermark)

    def _reset_view(self):
        self.zoom_factor = 1.0
        self.offset_x = 0
        self.offset_y = 0

    # ------------------------------------------------------------------
    # Controle de selecao direcionada (solo/palha)
    # ------------------------------------------------------------------
    def start_directed_selection(self, target: str):
        if target not in ("straw", "soil"):
            return
        self._hide_brush_preview()
        self.directed_target = target
        self.directed_start = None
        self.directed_drawing = False
        self.directed_temp_rect = None
        self.configure(cursor="tcross")

    def finish_directed_selection(self):
        self.directed_target = None
        self.directed_start = None
        self.directed_drawing = False
        self.directed_temp_rect = None
        self.configure(cursor="")
        if self.current_img is not None:
            self.redraw_with_overlays()

    def clear_directed_selections(self, target=None):
        if target is None:
            self.directed_rectangles = {"straw": [], "soil": []}
        elif target in self.directed_rectangles:
            self.directed_rectangles[target] = []
        self.directed_temp_rect = None
        if self.current_img is not None:
            self.redraw_with_overlays()

    def get_directed_rectangles(self, target):
        return list(self.directed_rectangles.get(target, []))

    def restore_directed_selections(self, selections):
        self.directed_rectangles = {
            target: list(selections.get(target, []))
            for target in ("straw", "soil")
        }
        self.directed_temp_rect = None
        self.redraw_with_overlays()

    def has_directed_data(self) -> bool:
        return any(self.directed_rectangles.get(key) for key in self.directed_rectangles)

    def display_image(self, img_bgr):
        if img_bgr is None:
            return
        self._remove_watermark()
        self.current_img = img_bgr.copy()
        self._hide_brush_preview()
        self.crop_rect = None
        self.crop_temp = None
        self.crop_mode = False
        self.clear_directed_selections()
        self.finish_directed_selection()

        self._reset_view()
        self._render(self.current_img)

    def clear_image(self):
        self.current_img = None
        self.image_tk = None
        self.image_id = None
        self.discard_mask = None
        self.discard_actions.clear()
        self.discard_redo.clear()
        self.directed_rectangles = {"straw": [], "soil": []}
        self.directed_target = None
        self.draw_mode = False
        self.crop_mode = False
        self.delete("all")
        self.watermark_id = None
        self._watermark_visible = False
        self._maybe_show_watermark()

    def display_array(self, img_bgr):
        if img_bgr is None:
            return
        self._remove_watermark()
        self.current_img = img_bgr.copy()
        self.redraw_with_overlays()

    def _render(self, img_bgr):
        img_rgb = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2RGB)
        img_pil = Image.fromarray(img_rgb)

        canvas_w = max(1, self.winfo_width())
        canvas_h = max(1, self.winfo_height())
        img_w, img_h = img_pil.size

        fit_scale = min(canvas_w / img_w, canvas_h / img_h)
        base_w = max(1, int(img_w * fit_scale))
        base_h = max(1, int(img_h * fit_scale))

        zoomed_w = max(1, int(base_w * self.zoom_factor))
        zoomed_h = max(1, int(base_h * self.zoom_factor))
        self._render_size = (zoomed_w, zoomed_h)

        img_resized = img_pil.resize((zoomed_w, zoomed_h), Image.LANCZOS)
        self.image_tk = ImageTk.PhotoImage(img_resized)

        if zoomed_w <= canvas_w:
            offset_x = (canvas_w - zoomed_w) // 2
        else:
            max_off_x = 0
            min_off_x = canvas_w - zoomed_w
            offset_x = max(min(self.offset_x, max_off_x), min_off_x)
        if zoomed_h <= canvas_h:
            offset_y = (canvas_h - zoomed_h) // 2
        else:
            max_off_y = 0
            min_off_y = canvas_h - zoomed_h
            offset_y = max(min(self.offset_y, max_off_y), min_off_y)

        self.offset_x = offset_x
        self.offset_y = offset_y
        self._display_rect = (offset_x, offset_y, zoomed_w, zoomed_h)

        if self.image_id is None:
            self.image_id = self.create_image(offset_x, offset_y, anchor="nw", image=self.image_tk)
        else:
            self.coords(self.image_id, offset_x, offset_y)
            self.itemconfig(self.image_id, image=self.image_tk)
        for listener in self.view_listeners:
            listener()

    def set_discard_tool(self, tool):
        if tool not in ("rectangle", "brush", "eraser"):
            return
        self.discard_tool = tool
        self._update_brush_preview()

    def set_brush_size(self, size):
        self.brush_size = max(5, min(200, int(float(size))))
        self._update_brush_preview()

    def _on_pointer_motion(self, event):
        self._brush_cursor_position = (event.x, event.y)
        self._update_brush_preview()
        self.report_pointer(event.x, event.y)

    def _on_pointer_leave(self, _event=None):
        self._hide_brush_preview()
        self.report_pointer(None, None)

    def report_pointer(self, x, y):
        if callable(self.on_pointer):
            self.on_pointer(None if x is None else self._canvas_point_to_image(x, y))

    def _hide_brush_preview(self, event=None):
        self._brush_cursor_position = None
        if self._brush_preview_id is not None:
            self.delete(self._brush_preview_id)
            self._brush_preview_id = None

    def _update_brush_preview(self):
        position = self._brush_cursor_position
        if (
            position is None
            or self.current_img is None
            or not self.draw_mode
            or not self.show_discard
            or self.discard_tool not in ("brush", "eraser")
            or self.directed_target is not None
            or not self._point_inside_display(*position)
        ):
            self._hide_brush_preview()
            return
        radius = max(2, self.brush_size * self._display_rect[2] / self.current_img.shape[1] / 2)
        x, y = position
        bounds = (x - radius, y - radius, x + radius, y + radius)
        if self._brush_preview_id is None:
            self._brush_preview_id = self.create_oval(*bounds, width=2)
        else:
            self.coords(self._brush_preview_id, *bounds)
        self.itemconfigure(
            self._brush_preview_id, outline="#40a0ff" if self.discard_tool == "eraser" else "#ff4040"
        )

    def _canvas_point_to_image(self, x, y):
        if self.current_img is None or not self._point_inside_display(x, y):
            return None
        ox, oy, disp_w, disp_h = self._display_rect
        if disp_w <= 0 or disp_h <= 0:
            return None
        h, w = self.current_img.shape[:2]
        image_x = int((x - ox) * w / disp_w)
        image_y = int((y - oy) * h / disp_h)
        return max(0, min(w - 1, image_x)), max(0, min(h - 1, image_y))

    @staticmethod
    def _paint_brush_segment(mask, start, end, size, value=255):
        radius = max(1, size // 2)
        if start is not None:
            cv2.line(mask, start, end, value, thickness=size, lineType=cv2.LINE_8)
        cv2.circle(mask, end, radius, value, thickness=-1, lineType=cv2.LINE_8)

    def _begin_brush_stroke(self, x, y):
        point = self._canvas_point_to_image(x, y)
        if point is None:
            return
        erase = self.discard_tool == "eraser"
        if self.discard_mask is None:
            if erase:
                return
            self.discard_mask = np.zeros(self.current_img.shape[:2], dtype=np.uint8)
        self._brush_stroke = {"size": self.brush_size, "points": []}
        self.discard_actions.append(("eraser" if erase else "brush", self._brush_stroke))
        self._history_changed(new_action=True)
        self.brush_drawing = True
        self._brush_last_point = None
        self._add_brush_point(x, y, immediate=True)

    def _add_brush_point(self, x, y, immediate=False):
        point = self._canvas_point_to_image(x, y)
        if point is None:
            if self._brush_last_point is not None:
                self._brush_stroke["points"].append(None)
            self._brush_last_point = None
            return
        if point == self._brush_last_point:
            return
        self._brush_stroke["points"].append(point)
        self._paint_brush_segment(
            self.discard_mask, self._brush_last_point, point, self._brush_stroke["size"],
            0 if self.discard_actions[-1][0] == "eraser" else 255
        )
        self._brush_last_point = point
        self.redraw_with_overlays()
        self._notify_discard_change(immediate=immediate)

    def _end_brush_stroke(self, x, y):
        if not self.brush_drawing:
            return
        self._add_brush_point(x, y)
        self.brush_drawing = False
        self._brush_stroke = None
        self._brush_last_point = None
        self._drop_empty_mask()
        self.redraw_with_overlays()
        self._notify_discard_change(immediate=True)

    def _notify_discard_change(self, immediate=False):
        if not callable(self.on_discard_change):
            return
        if immediate:
            if self._discard_update_id is not None:
                self.after_cancel(self._discard_update_id)
                self._discard_update_id = None
            self.on_discard_change()
        elif self._discard_update_id is None:
            self._discard_update_id = self.after(70, self._flush_discard_change)

    def _flush_discard_change(self):
        self._discard_update_id = None
        if callable(self.on_discard_change):
            self.on_discard_change()

    def start_draw(self, event):
        if self.directed_target is not None:
            if not self._point_inside_display(event.x, event.y):
                return
            self.directed_drawing = True
            self.directed_start = (event.x, event.y)
            self.directed_temp_rect = None
            return
        if self.crop_mode:
            self._crop_start(event)
            return
        if self.draw_mode and self.discard_tool in ("brush", "eraser"):
            self._begin_brush_stroke(event.x, event.y)
            return
        if self.draw_mode:
            if not self._point_inside_display(event.x, event.y):
                return
            self.drawing = True
            self.start_x, self.start_y = event.x, event.y
        else:
            if self.current_img is None:
                return
            self.is_panning = True
            self.pan_start = (event.x, event.y)
            self.pan_origin = (self.offset_x, self.offset_y)

    def draw_rect(self, event):
        if self.directed_target is not None and self.directed_drawing:
            self.directed_temp_rect = (self.directed_start[0], self.directed_start[1], event.x, event.y)
            self.redraw_with_overlays()
        elif self.crop_mode:
            self._crop_drag(event)
        elif self.brush_drawing:
            self._brush_cursor_position = (event.x, event.y)
            self._add_brush_point(event.x, event.y)
            self._update_brush_preview()
        elif self.draw_mode and self.drawing:
            self.redraw_with_overlays(temp_rect=(self.start_x, self.start_y, event.x, event.y))
        elif self.is_panning:
            dx = event.x - self.pan_start[0]
            dy = event.y - self.pan_start[1]
            self.offset_x = self.pan_origin[0] + dx
            self.offset_y = self.pan_origin[1] + dy
            if self.current_img is not None:
                self.redraw_with_overlays()

    def end_draw(self, event):
        if self.directed_target is not None and self.directed_drawing:
            self.directed_drawing = False
            mapping = self._safe_display_mapping()
            h_img, w_img = self.current_img.shape[:2]
            rect = self._canvas_rect_to_image(
                (self.directed_start[0], self.directed_start[1], event.x, event.y),
                mapping,
                w_img,
                h_img
            )
            if rect is not None and self.directed_target in self.directed_rectangles:
                self.directed_rectangles[self.directed_target].append(rect)
            self.directed_temp_rect = None
            self.redraw_with_overlays()
        elif self.crop_mode:
            self._crop_end(event)
        elif self.brush_drawing:
            self._end_brush_stroke(event.x, event.y)
        elif self.draw_mode and self.drawing:
            self.drawing = False
            rect = self._canvas_rect_to_image(
                (self.start_x, self.start_y, event.x, event.y),
                self._display_rect,
                self.current_img.shape[1],
                self.current_img.shape[0]
            )
            if rect is not None:
                self.discard_actions.append(("rectangle", rect))
                self._history_changed(new_action=True)
                self.update_discard_mask()
                self.redraw_with_overlays()
                self._notify_discard_change(immediate=True)
        elif self.is_panning:
            self.is_panning = False

    def activate_crop_mode(self):
        self.crop_mode = True
        self.crop_rect = None
        self.crop_temp = None

    def deactivate_crop_mode(self):
        self.crop_mode = False
        self.cancel_crop_selection()

    def cancel_crop_selection(self):
        self.crop_rect = None
        self.crop_temp = None
        self.redraw_with_overlays()

    def apply_crop(self):
        if self.crop_rect is None or self.current_img is None:
            return

        x1, y1, x2, y2 = self.crop_rect
        x1, x2 = sorted((x1, x2))
        y1, y2 = sorted((y1, y2))

        self.current_img = self.current_img[y1:y2, x1:x2].copy()
        self._reset_view()
        self.crop_rect = None
        self.crop_temp = None
        self.clear_discard_areas()
        self.clear_directed_selections()
        self.finish_directed_selection()

        if callable(self.on_crop_callback):
            self.on_crop_callback(self.current_img)
        self._render(self.current_img)

    def _crop_start(self, event):
        if not self.crop_mode or self.current_img is None:
            return
        if not self._point_inside_display(event.x, event.y):
            return
        self.crop_start = (event.x, event.y)
        self.crop_temp = None

    def _crop_drag(self, event):
        if not self.crop_mode or self.crop_start is None:
            return
        self.crop_temp = (self.crop_start[0], self.crop_start[1], *self._crop_end_point(event.x, event.y))
        self.redraw_with_overlays(temp_rect=self.crop_temp)

    def _crop_end(self, event):
        if not self.crop_mode or self.crop_start is None:
            return
        rect = (self.crop_start[0], self.crop_start[1], *self._crop_end_point(event.x, event.y))
        self.crop_start = None

        mapped = self._canvas_rect_to_image(
            rect,
            self._display_rect,
            self.current_img.shape[1],
            self.current_img.shape[0]
        )
        if mapped is not None:
            self.crop_rect = mapped
        self.crop_temp = None
        self.redraw_with_overlays()

    def _crop_end_point(self, x, y):
        # limita à imagem e, com proporção fixa, reduz o lado maior para manter a razão
        if self.crop_aspect is None:
            return x, y
        ox, oy, disp_w, disp_h = self._display_rect
        x = max(ox, min(ox + disp_w, x))
        y = max(oy, min(oy + disp_h, y))
        x0, y0 = self.crop_start
        width, height = abs(x - x0), abs(y - y0)
        if height == 0 or width / height > self.crop_aspect:
            width = height * self.crop_aspect
        else:
            height = width / self.crop_aspect
        return x0 + (width if x >= x0 else -width), y0 + (height if y >= y0 else -height)

    def _on_mousewheel(self, event):
        if self.current_img is None:
            return
        factor = 1.1 if event.delta > 0 else 0.9
        self._apply_zoom(factor, event.x, event.y)

    def _on_mousewheel_linux(self, event):
        # eventos Button-4/5 para sistemas sem delta
        if self.current_img is None:
            return
        factor = 1.1 if event.num == 4 else 0.9
        self._apply_zoom(factor, event.x, event.y)

    def _apply_zoom(self, factor, focal_x, focal_y):
        old_zoom = self.zoom_factor
        new_zoom = max(self.min_zoom, min(self.max_zoom, self.zoom_factor * factor))
        if abs(new_zoom - old_zoom) < 1e-3:
            return
        render_w, render_h = self._render_size
        if render_w <= 0 or render_h <= 0:
            return
        rel_x = (focal_x - self.offset_x) / render_w
        rel_y = (focal_y - self.offset_y) / render_h
        rel_x = min(max(rel_x, 0), 1)
        rel_y = min(max(rel_y, 0), 1)
        scale_ratio = new_zoom / old_zoom
        new_w = render_w * scale_ratio
        new_h = render_h * scale_ratio
        self.zoom_factor = new_zoom
        self.offset_x = int(focal_x - rel_x * new_w)
        self.offset_y = int(focal_y - rel_y * new_h)
        self.redraw_with_overlays()
        self._update_brush_preview()

    def update_discard_mask(self):
        if self.current_img is None:
            self.discard_mask = None
            return
        if not self.discard_actions:
            self.discard_mask = None
            return
        h, w = self.current_img.shape[:2]
        self.discard_mask = np.zeros((h, w), dtype=np.uint8)
        for kind, data in self.discard_actions:
            if kind == "rectangle":
                x1, y1, x2, y2 = data
                cv2.rectangle(self.discard_mask, (x1, y1), (x2, y2), 255, -1)
            else:
                value = 0 if kind == "eraser" else 255
                last = None
                for point in data["points"]:
                    if point is None:
                        last = None
                        continue
                    self._paint_brush_segment(self.discard_mask, last, point, data["size"], value)
                    last = point
        self._drop_empty_mask()

    def _drop_empty_mask(self):
        # tudo apagado pela borracha equivale a não ter descarte
        if self.discard_mask is not None and not self.discard_mask.any():
            self.discard_mask = None

    def redraw_with_overlays(self, temp_rect=None):
        if self.current_img is None:
            return
        display = self.current_img.copy()

        if self.crop_rect is not None or (self.crop_mode and temp_rect is not None):
            display_rgb = cv2.cvtColor(display, cv2.COLOR_BGR2RGB)
            overlay = display_rgb.copy()

            # Retângulo final
            if self.crop_rect is not None:
                x1, y1, x2, y2 = self.crop_rect
                # preenchimento verde transparente
                cv2.rectangle(overlay, (x1, y1), (x2, y2), (0, 255, 0), -1)

            # Retângulo temporário enquanto arrasta
            if temp_rect is not None:
                mapping = self._safe_display_mapping()
                h_img, w_img = self.current_img.shape[:2]
                mapped = self._canvas_rect_to_image(temp_rect, mapping, w_img, h_img)
                if mapped is not None:
                    x1p, y1p, x2p, y2p = mapped
                    # preenchimento verde transparente
                    cv2.rectangle(overlay, (x1p, y1p), (x2p, y2p), (0, 255, 0), -1)

            # aplicar transparência (30%)
            overlay_bgr = cv2.cvtColor(overlay, cv2.COLOR_RGB2BGR)
            display = cv2.addWeighted(overlay_bgr, 0.35, display, 0.65, 0)


        if self.discard_mask is not None or (self.show_discard and temp_rect is not None):
            overlay = display.copy()
            if self.discard_mask is not None and self.discard_mask.shape == display.shape[:2]:
                overlay[self.discard_mask > 0] = (0, 0, 255)
            if self.show_discard and temp_rect is not None:
                mapping = self._safe_display_mapping()
                h_img, w_img = self.current_img.shape[:2]
                converted = self._canvas_rect_to_image(temp_rect, mapping, w_img, h_img)
                if converted is not None:
                    x1p, y1p, x2p, y2p = converted
                    cv2.rectangle(overlay, (x1p, y1p), (x2p, y2p), (0, 0, 255), -1)
            display = cv2.addWeighted(overlay, 0.35, display, 0.65, 0)

        display = self._apply_directed_overlay(display)
        self._render(display)

    def _apply_directed_overlay(self, display):
        if self.current_img is None:
            return display
        if (not self.has_directed_data()) and (self.directed_temp_rect is None):
            return display
        display_rgb = cv2.cvtColor(display, cv2.COLOR_BGR2RGB)
        overlay = display_rgb.copy()
        if self.directed_rectangles.get("straw"):
            self._draw_overlay_rectangles(overlay, self.directed_rectangles["straw"], (255, 255, 0))
        if self.directed_rectangles.get("soil"):
            self._draw_overlay_rectangles(overlay, self.directed_rectangles["soil"], (255, 128, 0))
        if self.directed_temp_rect is not None and self.directed_target is not None:
            mapping = self._safe_display_mapping()
            h_img, w_img = self.current_img.shape[:2]
            converted = self._canvas_rect_to_image(self.directed_temp_rect, mapping, w_img, h_img)
            if converted is not None:
                x1p, y1p, x2p, y2p = converted
                color = (255, 255, 0) if self.directed_target == "straw" else (255, 128, 0)
                cv2.rectangle(overlay, (x1p, y1p), (x2p, y2p), color, -1)
        overlay_bgr = cv2.cvtColor(overlay, cv2.COLOR_RGB2BGR)
        return cv2.addWeighted(overlay_bgr, 0.35, display, 0.65, 0)

    def _draw_overlay_rectangles(self, overlay, rectangles, color):
        for (x1, y1, x2, y2) in rectangles:
            cv2.rectangle(overlay, (x1, y1), (x2, y2), color, -1)

    def apply_theme(self, background_color: str):
        if not background_color:
            return
        if background_color == self._background_color:
            return
        self._background_color = background_color
        self.configure(background=self._background_color)
        if self.current_img is None:
            self._maybe_show_watermark()

    def clear_discard_areas(self):
        self.discard_actions.clear()
        self.discard_redo.clear()
        self.brush_drawing = False
        self._brush_stroke = None
        self._brush_last_point = None
        self.discard_mask = None
        self.redraw_with_overlays()
        self._notify_discard_change(immediate=True)
        self._history_changed()

    def undo_last_discard(self):
        if self.discard_actions:
            self.discard_redo.append(self.discard_actions.pop())
            self._after_history_step()

    def redo_last_discard(self):
        if self.discard_redo:
            self.discard_actions.append(self.discard_redo.pop())
            self._after_history_step()

    def _after_history_step(self):
        self.update_discard_mask()
        self.redraw_with_overlays()
        self._notify_discard_change(immediate=True)
        self._history_changed()

    def _history_changed(self, new_action=False):
        if new_action:
            self.discard_redo.clear()
        if callable(self.on_history_change):
            self.on_history_change()

    # ------------------------------------------------------------------
    # Zoom e deslocamento (botões, atalhos e vista Comparar)
    # ------------------------------------------------------------------
    def display_rect(self):
        return self._display_rect

    def display_scale(self):
        if self.current_img is None:
            return None
        return self._display_rect[2] / max(1, self.current_img.shape[1])

    def zoom_at(self, factor, x, y):
        if self.current_img is not None:
            self._apply_zoom(factor, x, y)

    def zoom_by(self, factor):
        self.zoom_at(factor, self.winfo_width() / 2, self.winfo_height() / 2)

    def fit_to_window(self):
        if self.current_img is None:
            return
        self._reset_view()
        self.redraw_with_overlays()

    def start_pan(self, x, y):
        if self.current_img is None:
            return
        self.is_panning = True
        self.pan_start = (x, y)
        self.pan_origin = (self.offset_x, self.offset_y)

    def drag_pan(self, x, y):
        if not self.is_panning:
            return
        self.offset_x = self.pan_origin[0] + x - self.pan_start[0]
        self.offset_y = self.pan_origin[1] + y - self.pan_start[1]
        self.redraw_with_overlays()

    def end_pan(self):
        self.is_panning = False

    def _handle_resize(self, event):
        if event.width <= 1 or event.height <= 1:
            return
        if self.current_img is not None:
            self.redraw_with_overlays()
            self._update_brush_preview()
        else:
            self._display_rect = (0, 0, event.width, event.height)
            self._maybe_show_watermark()

    def _safe_display_mapping(self):
        ox, oy, w, h = self._display_rect
        return ox, oy, max(1, w), max(1, h)

    def _point_inside_display(self, x, y):
        ox, oy, w, h = self._display_rect
        canvas_w = self.winfo_width()
        canvas_h = self.winfo_height()
        visible_x1 = max(0, ox)
        visible_y1 = max(0, oy)
        visible_x2 = min(canvas_w, ox + w)
        visible_y2 = min(canvas_h, oy + h)
        return visible_x1 <= x <= visible_x2 and visible_y1 <= y <= visible_y2

    def _canvas_rect_to_image(self, rect, mapping, img_w, img_h):
        if rect is None:
            return None
        ox, oy, disp_w, disp_h = mapping
        if disp_w <= 0 or disp_h <= 0:
            return None
        x1, y1, x2, y2 = rect
        x1, x2 = sorted((x1, x2))
        y1, y2 = sorted((y1, y2))
        x1 = max(ox, min(ox + disp_w, x1))
        x2 = max(ox, min(ox + disp_w, x2))
        y1 = max(oy, min(oy + disp_h, y1))
        y2 = max(oy, min(oy + disp_h, y2))
        if x2 - x1 <= 0 or y2 - y1 <= 0:
            return None
        scale_x = img_w / disp_w
        scale_y = img_h / disp_h
        x1p = int((x1 - ox) * scale_x)
        x2p = int((x2 - ox) * scale_x)
        y1p = int((y1 - oy) * scale_y)
        y2p = int((y2 - oy) * scale_y)
        return x1p, y1p, x2p, y2p

    # ------------------------------
    # WATERMARK QUANDO SEM IMAGEM
    # ------------------------------
    def _load_watermark_image(self):
        logo_path = LOGO_PATH
        if not logo_path.exists():
            return None
        try:
            base = Image.open(logo_path).convert("RGBA")
        except (OSError, IOError):
            return None
        bounds = base.getchannel("A").getbbox()
        if bounds is None:
            return None
        base = base.crop(bounds)
        # Mantem a area visivel da marca no mesmo tamanho do logo anterior.
        canvas_side = max(1, round(max(base.size) / 0.79))
        padded = Image.new("RGBA", (canvas_side, canvas_side))
        padded.alpha_composite(
            base,
            ((canvas_side - base.width) // 2, (canvas_side - base.height) // 2)
        )
        base = padded
        alpha = base.split()[-1].point(lambda v: int(v * 0.3))
        gray = base.convert("L").point(lambda v: int(v * 0.5))
        return Image.merge("RGBA", (gray, gray, gray, alpha))

    def _maybe_show_watermark(self):
        if self.current_img is not None or self._watermark_base is None:
            self._remove_watermark()
            return
        canvas_w = max(1, self.winfo_width())
        canvas_h = max(1, self.winfo_height())
        if canvas_w <= 1 or canvas_h <= 1:
            return
        short_side = max(1, min(canvas_w, canvas_h))
        target_w = max(160, int(short_side * 0.45))
        base_w, base_h = self._watermark_base.size
        scale = target_w / max(1, base_w)
        target_h = max(80, int(base_h * scale))
        wm_resized = self._watermark_base.resize((target_w, target_h), Image.LANCZOS)
        self.watermark_tk = ImageTk.PhotoImage(wm_resized)
        center_x = canvas_w // 2
        center_y = canvas_h // 2
        if self.watermark_id is None:
            self.watermark_id = self.create_image(center_x, center_y, image=self.watermark_tk)
        else:
            self.coords(self.watermark_id, center_x, center_y)
            self.itemconfig(self.watermark_id, image=self.watermark_tk)
        self._watermark_visible = True

    def _remove_watermark(self):
        if self.watermark_id is not None and self._watermark_visible:
            self.delete(self.watermark_id)
            self.watermark_id = None
        self.watermark_tk = None
        self._watermark_visible = False
