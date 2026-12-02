from backgroundrgb.core.metrics import (
    calculate_percentages,
    calculate_percentages_with_discard,
    invert_metrics,
    merge_straw_into_soil,
)
from backgroundrgb.core.rendering import hide_straw
from backgroundrgb.ui.theme import CLASS_COLORS


def _percent_value(text):
    try:
        return float(text.rstrip("%"))
    except ValueError:
        return 0.0


class MetricsDisplayMixin:
    def _reset_metric_vars(self):
        for value in self.metric_vars.values():
            value.set("0%")

    def _displayed_metrics(self, metrics):
        if self.invert_class_var.get():
            metrics = invert_metrics(metrics)
        if self.ignore_straw_var.get():
            metrics = merge_straw_into_soil(metrics)
        return metrics

    def _update_batch_mean_display(self):
        ready = (
            self.batch_mode_var.get()
            and self.processed_batch_results
            and self._batch_results_signature == self._current_batch_results_signature()
        )
        if not ready:
            self.batch_mean_status_var.set("Processe o lote para ver a média.")
            for value in self.batch_mean_vars.values():
                value.set("0%")
            return
        totals = {"planta_%": 0.0, "palha_%": 0.0, "solo_%": 0.0}
        for _name, _img, seg_map, _discard_mask in self.processed_batch_results:
            metrics = self._displayed_metrics(calculate_percentages(seg_map))
            for key in totals:
                totals[key] += float(metrics.get(key, 0))
        count = len(self.processed_batch_results)
        self.batch_mean_status_var.set(f"Média de {count} imagem(ns)")
        for name in ("planta", "palha", "solo"):
            self.batch_mean_vars[name].set(f"{totals[name + '_%'] / count:.2f}%")

    def update_metrics(self, metrics):
        for name in ("planta", "palha", "solo"):
            self.metric_vars[name].set(f"{metrics.get(name + '_%', 0)}%")
        descarte_val = metrics.get("descarte_%", 0)
        self.metric_vars["descarte"].set(f"{descarte_val}%" if descarte_val > 0 else "0%")

    def _on_ignore_straw_toggle(self):
        self.update_metrics_display()
        self._update_batch_mean_display()
        self._sync_directed_controls()
        self._update_directed_status()
        self.change_view_mode()

    def update_metrics_display(self):
        if self.seg_map is None:
            return
        discard_mask = self.canvas_view.discard_mask
        if discard_mask is not None:
            metrics = calculate_percentages_with_discard(self.seg_map, discard_mask)
        else:
            metrics = calculate_percentages(self.seg_map)
        self.update_metrics(self._displayed_metrics(metrics))

    def _get_display_seg_map(self):
        if self.seg_map is None or not self.ignore_straw_var.get():
            return self.seg_map
        return hide_straw(self.seg_map)

    # ------------------------------------------------------------------
    # Cartão "Resultado" (imagem atual ou média do lote)
    # ------------------------------------------------------------------
    def _schedule_result_refresh(self):
        if not getattr(self, "_result_refresh_pending", False):
            self._result_refresh_pending = True
            self.after_idle(self._refresh_result_card)

    def _result_values(self):
        if self.result_scope_var.get() == "Lote":
            return {key: _percent_value(var.get()) for key, var in self.batch_mean_vars.items()}
        return {key: _percent_value(var.get()) for key, var in self.metric_vars.items()}

    def _refresh_result_card(self):
        self._result_refresh_pending = False
        batch_scope = self.result_scope_var.get() == "Lote"
        values = self._result_values()
        hidden = {"palha"} if self.ignore_straw_var.get() else set()
        if batch_scope or values.get("descarte", 0) <= 0:
            hidden.add("descarte")
        for key, row in self.result_rows.items():
            row.pack_forget()
        for key, row in self.result_rows.items():
            if key not in hidden:
                self.result_values[key].configure(text=f"{values.get(key, 0):.2f}%".replace(".", ","))
                row.pack(fill="x", pady=1)
        if batch_scope:
            self.result_hint.configure(text=self.batch_mean_status_var.get())
            self.result_hint.pack(anchor="w", pady=(0, 4), before=self.result_rows["planta"])
        else:
            self.result_hint.pack_forget()
        self._draw_result_bar(values, hidden)

    def _draw_result_bar(self, values=None, hidden=()):
        bar = self.result_bar
        bar.delete("all")
        width = bar.winfo_width()
        if width <= 1:
            return
        if values is None:
            values = self._result_values()
            hidden = {"palha"} if self.ignore_straw_var.get() else set()
        total = sum(v for k, v in values.items() if k not in hidden)
        if total <= 0:
            bar.create_rectangle(0, 0, width, 16, fill=self._palette["border"], width=0)
            return
        x = 0.0
        for key in ("planta", "palha", "solo", "descarte"):
            if key in hidden or not values.get(key):
                continue
            segment = width * values[key] / total
            bar.create_rectangle(x, 0, x + segment, 16, fill=CLASS_COLORS[key], width=0)
            x += segment
