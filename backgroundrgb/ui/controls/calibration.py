import json
import os
import tkinter as tk
from tkinter import filedialog, messagebox

import numpy as np

from backgroundrgb.storage import calibration_profile
from backgroundrgb.storage.user_settings import recent_calibrations, remember_calibration


class CalibrationMixin:
    def _on_sensitivity_change(self, *_):
        if self._applying_sensitivity:
            return
        self._update_slider_labels()
        self.update_realtime()

    def _update_slider_labels(self):
        self.plant_adjustment_var.set(f"{self.slider_planta.get():.2f}")
        self.straw_adjustment_var.set(f"{self.slider_palha.get():.2f}")
        self.cleanup_adjustment_var.set(f"{self.slider_limpeza.get():.2f}")

    def _save_calibration_profile(self):
        if not self.directed_engine.is_ready():
            messagebox.showwarning(
                "Calibração das classes",
                "Selecione áreas de palhada e solo antes de salvar a calibração."
            )
            return
        snapshot = self._current_slider_snapshot()
        if snapshot is None:
            return
        file_path = filedialog.asksaveasfilename(
            title="Salvar calibração direcionada",
            defaultextension=calibration_profile.PROFILE_EXTENSION,
            filetypes=calibration_profile.PROFILE_FILETYPES
        )
        if not file_path:
            return
        try:
            calibration_profile.write_profile(
                file_path, snapshot, self.directed_engine.export_profile()
            )
        except OSError as exc:
            messagebox.showerror("Calibração das classes", f"Não foi possível salvar a calibração.\n{exc}")
            return
        self.profile_status_var.set(f"Calibração salva em {os.path.basename(file_path)}.")
        self._set_active_calibration(file_path)

    def _load_calibration_profile(self):
        file_path = filedialog.askopenfilename(
            title="Carregar calibração direcionada",
            filetypes=calibration_profile.PROFILE_FILETYPES
        )
        if not file_path:
            return
        self._load_calibration_from_path(file_path)

    # ------------------------------------------------------------------
    # Calibrações recentes
    # ------------------------------------------------------------------
    @staticmethod
    def _calibration_display_name(file_path):
        name = os.path.basename(file_path)
        for suffix in (calibration_profile.PROFILE_EXTENSION, ".json"):
            if name.lower().endswith(suffix):
                return name[:-len(suffix)]
        return name

    def _refresh_recent_calibrations(self):
        self._recent_calibration_paths = recent_calibrations()
        names = [self._calibration_display_name(p) for p in self._recent_calibration_paths]
        # nomes repetidos recebem a pasta entre parênteses
        labels = [
            f"{name} ({os.path.basename(os.path.dirname(path))})" if names.count(name) > 1 else name
            for name, path in zip(names, self._recent_calibration_paths)
        ]
        self.recent_calibration_combo.configure(values=labels)

    def _on_recent_calibration_selected(self, _event=None):
        index = self.recent_calibration_combo.current()
        if 0 <= index < len(self._recent_calibration_paths):
            if not self._load_calibration_from_path(self._recent_calibration_paths[index]):
                self.recent_calibration_var.set(self.active_calibration_name or "")
                self._refresh_recent_calibrations()

    def _set_active_calibration(self, file_path):
        self.active_calibration_name = self._calibration_display_name(file_path)
        remember_calibration(file_path)
        self._refresh_recent_calibrations()
        self.recent_calibration_var.set(self.active_calibration_name)
        self._update_calibration_status()

    def _load_calibration_from_path(self, file_path):
        try:
            payload = calibration_profile.read_profile(file_path)
        except (OSError, json.JSONDecodeError) as exc:
            messagebox.showerror("Calibração das classes", f"Não foi possível ler a calibração.\n{exc}")
            return False
        if not calibration_profile.is_directed_profile(payload):
            messagebox.showwarning(
                "Calibração das classes",
                "Este arquivo não contém uma calibração direcionada completa."
            )
            return False
        snapshot = self._extract_sensitivity_snapshot(payload)
        try:
            if snapshot is None:
                raise ValueError("Ajustes finos ausentes ou inválidos")
            self.directed_engine.load_profile(payload.get("calibracao"))
        except (TypeError, ValueError, np.linalg.LinAlgError) as exc:
            messagebox.showerror("Calibração das classes", f"Calibração inválida.\n{exc}")
            return False
        self.directed_counts = {
            target: self.directed_engine.sample_count(target)
            for target in ("straw", "soil")
        }
        self.batch_calibration_selections.clear()
        self._directed_committed = {"straw": 0, "soil": 0}
        self.canvas_view.clear_directed_selections()
        self.canvas_view.finish_directed_selection()
        self._toggle_finish_button("straw", False)
        self._toggle_finish_button("soil", False)
        self._apply_slider_snapshot(snapshot)
        self._update_directed_status()
        self._sync_directed_controls()
        self._notify_calibration_status()
        self.profile_status_var.set(f"Calibração carregada de {os.path.basename(file_path)}.")
        self._set_active_calibration(file_path)
        if self.img_original is not None:
            self.generate_indices()
        return True

    def _extract_sensitivity_snapshot(self, payload):
        values = calibration_profile.extract_sensitivities(payload)
        if values is None:
            return None
        return {
            "planta": self._clamp_slider_value(self.slider_planta, values["planta"]),
            "palha": self._clamp_slider_value(self.slider_palha, values["palha"]),
            "limpeza": self._clamp_slider_value(self.slider_limpeza, values["limpeza"])
        }

    @staticmethod
    def _clamp_slider_value(slider_widget, value):
        minimum = float(slider_widget.cget("from"))
        maximum = float(slider_widget.cget("to"))
        return max(minimum, min(maximum, value))

    def _current_slider_snapshot(self):
        try:
            return {
                "planta": float(self.slider_planta.get()),
                "palha": float(self.slider_palha.get()),
                "limpeza": float(self.slider_limpeza.get())
            }
        except (TypeError, tk.TclError):
            return None

    def _apply_slider_snapshot(self, snapshot):
        self._applying_sensitivity = True
        try:
            self.slider_planta.set(snapshot["planta"])
            self.slider_palha.set(snapshot["palha"])
            self.slider_limpeza.set(snapshot["limpeza"])
        finally:
            self._applying_sensitivity = False
        self._update_slider_labels()

    @staticmethod
    def _scale_directed_slider(value, center, factor, min_val, max_val):
        scaled = center + factor * (value - center)
        return max(min_val, min(max_val, scaled))

    def _current_slider_values(self):
        planta = self._scale_directed_slider(self.slider_planta.get(), 0.5, 2.0, 0.0, 1.0)
        palha = self._scale_directed_slider(self.slider_palha.get(), 0.75, 3.0, 0.0, 1.5)
        return planta, palha

    def _sync_directed_controls(self):
        has_image = self.img_original is not None
        for button in (self.btn_select_straw, self.btn_select_soil):
            button.config(state="normal" if has_image else "disabled")
        self.btn_reset_directed.config(
            state="normal" if has_image or any(self.directed_counts.values()) else "disabled"
        )
        self.btn_process.config(state="normal" if self._can_process() else "disabled")

    def _can_process(self):
        has_batch = bool(self.batch_mode_var.get() and self.batch_images)
        return self.directed_engine.is_ready() and (self.img_original is not None or has_batch)

    def _toggle_finish_button(self, target, show):
        self.sample_buttons[target].configure(
            text="Concluir" if show else "Amostrar", style="Accent.TButton" if show else "TButton"
        )

    def _toggle_sampling(self, target):
        if self.canvas_view.directed_target == target:
            self._finish_directed_selection(target)
        else:
            self._start_directed_selection(target)

    def _stop_sampling(self):
        target = self.canvas_view.directed_target
        if target is not None:
            self._finish_directed_selection(target)

    def _start_directed_selection(self, target):
        if self.img_original is None:
            return
        self.canvas_view.finish_directed_selection()
        self.canvas_view.start_directed_selection(target)
        other = "soil" if target == "straw" else "straw"
        self._toggle_finish_button(other, False)
        self._toggle_finish_button(target, True)

    def _finish_directed_selection(self, target):
        if self.img_original is None:
            return
        self.canvas_view.finish_directed_selection()
        self._toggle_finish_button(target, False)
        self._apply_tool_cursor()
        if not self._commit_directed_selections(target):
            self._update_directed_status()
            return
        self._update_directed_status()
        self._sync_directed_controls()
        self._notify_calibration_status()
        if self.directed_engine.is_ready():
            self.generate_indices()
        else:
            self._clear_classification()

    def _commit_directed_selections(self, target):
        rectangles = self.canvas_view.get_directed_rectangles(target)
        start = min(self._directed_committed[target], len(rectangles))
        if start == len(rectangles):
            return False
        previous_count = self.directed_engine.sample_count(target)
        count = self.directed_engine.add_samples(
            self.img_original, rectangles[start:], target
        )
        self._directed_committed[target] = len(rectangles)
        self.directed_counts[target] = count
        changed = count > previous_count
        if changed and self.active_calibration_name and not self.active_calibration_name.endswith(" (modificada)"):
            # amostras novas sobre uma calibração carregada: registra que ela foi alterada
            self.active_calibration_name += " (modificada)"
            self.recent_calibration_var.set(self.active_calibration_name)
            self._update_calibration_status()
        return changed

    def _reset_directed_samples(self):
        self.directed_engine.reset()
        self.directed_counts = {"straw": 0, "soil": 0}
        self.batch_calibration_selections.clear()
        self._directed_committed = {"straw": 0, "soil": 0}
        self.canvas_view.clear_directed_selections()
        self.canvas_view.finish_directed_selection()
        self._toggle_finish_button("straw", False)
        self._toggle_finish_button("soil", False)
        self._clear_classification()
        self.profile_status_var.set("")
        self.active_calibration_name = None
        self.recent_calibration_var.set("")
        self._update_directed_status()
        self._sync_directed_controls()
        self._notify_calibration_status()

    def _update_directed_status(self):
        if self.directed_engine.is_ready():
            message = "Calibração pronta"
        elif self.directed_counts["straw"]:
            message = "Palhada calibrada"
        elif self.directed_counts["soil"]:
            message = "Solo calibrado"
        else:
            message = "Calibração pendente"
        for target in ("straw", "soil"):
            self.sample_count_vars[target].set(f"{self.directed_counts[target]:,} px".replace(",", "."))
        self.directed_status_var.set(message)

    def _notify_calibration_status(self):
        self._update_calibration_status()
