TOOLS = {
    "move": ("move", "Mover (M)"),
    "crop": ("crop", "Recortar (C)"),
    "rectangle": ("rectangle", "Descarte em retângulo (R)"),
    "brush": ("brush", "Pincel de descarte (B)"),
    "eraser": ("eraser", "Borracha de descarte (E)"),
}
DISCARD_TOOLS = ("rectangle", "brush", "eraser")
CROP_ASPECTS = {"Livre": None, "Quadrado": 1.0, "4:3": 4 / 3, "16:9": 16 / 9}


class ToolsMixin:
    def select_tool(self, tool):
        self.tool_var.set(tool)
        self._on_tool_change()

    def _on_tool_change(self):
        tool = self.tool_var.get()
        canvas = self.canvas_view
        if tool != "move":
            self._stop_sampling()
        self._apply_crop_mode_state(tool == "crop")
        discard = tool in DISCARD_TOOLS
        canvas.draw_mode = discard
        canvas.show_discard = discard
        if discard:
            canvas.set_discard_tool(tool)
        self._apply_tool_cursor()
        self.slider_brush_size.config(state="normal" if tool in ("brush", "eraser") else "disabled")
        if canvas.current_img is not None:
            canvas.redraw_with_overlays()

    def _apply_tool_cursor(self):
        if self.canvas_view.directed_target is None:
            self.canvas_view.configure(cursor="fleur" if self.tool_var.get() == "move" else "tcross")

    def _apply_crop_mode_state(self, enabled):
        if enabled:
            self.canvas_view.activate_crop_mode()
        elif self.canvas_view.crop_mode:
            self.canvas_view.deactivate_crop_mode()

    def _on_crop_aspect_change(self):
        self.canvas_view.crop_aspect = CROP_ASPECTS[self.crop_aspect_var.get()]

    def apply_crop(self):
        if self.canvas_view.crop_rect is None:
            return
        self.canvas_view.apply_crop()
        self.select_tool("move")

    def _on_brush_size_change(self, value):
        self.canvas_view.set_brush_size(value)
        self.brush_size_var.set(f"{self.canvas_view.brush_size} px")

    def undo_discard(self):
        self.canvas_view.undo_last_discard()

    def redo_discard(self):
        self.canvas_view.redo_last_discard()

    def clear_discard(self):
        self.canvas_view.clear_discard_areas()

    def _sync_history_controls(self):
        canvas = self.canvas_view
        for buttons, enabled in (
            ((self.btn_undo, self.btn_undo_discard), bool(canvas.discard_actions)),
            ((self.btn_redo, self.btn_redo_discard), bool(canvas.discard_redo)),
        ):
            for button in buttons:
                button.config(state="normal" if enabled else "disabled")
