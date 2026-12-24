import json
import os
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from backgroundrgb.core.indices import compute_all_indices
from backgroundrgb.core.metrics import calculate_percentages
from backgroundrgb.core.segmentation import adjust_segmentation
from backgroundrgb.storage.images import list_images, read_image
from backgroundrgb.ui.window_utils import center_on_screen


class BatchMixin:
    def _choose_batch_directory(self):
        folder = filedialog.askdirectory()
        if not folder:
            return ""
        has_images = self._load_batch_images_from_folder(folder)
        if not has_images:
            messagebox.showwarning(
                "Processamento em Lote",
                "Nenhuma imagem válida encontrada na pasta selecionada."
            )
            return ""
        self.batch_folder_path = folder
        return folder

    def _load_batch_images_from_folder(self, folder):
        try:
            entries = list_images(folder)
        except OSError as exc:
            messagebox.showerror(
                "Processamento em Lote",
                f"Não foi possível acessar a pasta selecionada.\n{exc}"
            )
            entries = []
        if not entries:
            return False
        display_names = {path: os.path.basename(path) for path in entries}
        return self._set_batch_images(entries, display_names)

    def _set_batch_images(self, entries, display_names=None):
        self.batch_images = list(entries)
        self.batch_display_names = display_names or {
            path: os.path.basename(path) for path in entries
        }
        # Cache compacto: (caminho, nome, métricas). Nunca guardar arrays de
        # imagem/índices/mapas para todas as imagens do lote.
        self.processed_batch_results = []
        self.processed_batch_details = {}
        self._batch_results_signature = None
        self._batch_fully_processed = False
        self.batch_calibration_selections = {}
        self.batch_index = -1
        self.batch_next_index = 0
        self._batch_completed = False
        if entries:
            self.batch_info_var.set(f"{len(entries)} imagem(ns) pronta(s)")
        else:
            self.batch_info_var.set("Nenhuma imagem disponivel")
        self._update_batch_controls_state()
        self._notify_batch_progress()
        self._update_batch_mean_display()
        return bool(entries)

    def _load_batch_image_at_index(self, idx):
        if idx < 0 or idx >= len(self.batch_images):
            return False
        file_path = self.batch_images[idx]
        self._capture_current_batch_selections()
        if not self._load_image_from_path(file_path):
            return False
        self.batch_index = idx
        self.batch_next_index = idx + 1
        self._batch_completed = False
        saved = self.batch_calibration_selections.get(file_path)
        if saved is not None:
            self.canvas_view.restore_directed_selections(saved["rectangles"])
            self._directed_committed = saved["committed"].copy()
        self._restore_processed_batch_image(file_path)
        total = len(self.batch_images)
        self.batch_info_var.set(f"Imagem {self.batch_index + 1} de {total}")
        self._update_batch_controls_state()
        self._notify_batch_progress()
        return True

    def _capture_current_batch_selections(self):
        if not self.batch_mode_var.get() or not 0 <= self.batch_index < len(self.batch_images):
            return
        if self.current_image_path != self.batch_images[self.batch_index]:
            return
        changed = False
        for target in ("straw", "soil"):
            changed = self._commit_directed_selections(target) or changed
        if changed:
            self._update_directed_status()
            self._sync_directed_controls()
            self._notify_calibration_status()
        if self._image_is_cropped:
            self.batch_calibration_selections.pop(self.current_image_path, None)
        else:
            self.batch_calibration_selections[self.current_image_path] = {
                "rectangles": {
                    target: self.canvas_view.get_directed_rectangles(target)
                    for target in ("straw", "soil")
                },
                "committed": self._directed_committed.copy()
            }
        self.canvas_view.finish_directed_selection()
        self._toggle_finish_button("straw", False)
        self._toggle_finish_button("soil", False)

    def _on_load_batch_button(self):
        folder = self._choose_batch_directory()
        if not folder:
            return
        self._clear_drive_parcel_queue()
        self.batch_mode_var.set(True)
        self.load_next_batch_image()

    def _deactivate_batch_mode(self):
        self._capture_current_batch_selections()
        self.batch_mode_var.set(False)
        self.batch_index = -1
        self.batch_next_index = 0
        if self.batch_images:
            self.batch_info_var.set(f"{len(self.batch_images)} imagem(ns) pronta(s)")
        else:
            self.batch_info_var.set("Nenhuma pasta selecionada")
        self._update_batch_controls_state()
        self._notify_batch_progress()
        self._update_batch_mean_display()

    def _update_batch_controls_state(self):
        has_batch = bool(self.batch_mode_var.get() and self.batch_images)
        states = (
            (self.btn_prev_batch, has_batch and self.batch_index > 0),
            (self.btn_next_batch, has_batch and self.batch_index < len(self.batch_images) - 1),
            (self.btn_process, self._can_process()),
        )
        for button, enabled in states:
            button.config(state="normal" if enabled else "disabled")

    def _notify_batch_progress(self):
        self._refresh_export_options()
        self._refresh_filmstrip()

    def load_next_batch_image(self):
        if not self.batch_mode_var.get():
            return
        if not self.batch_images:
            messagebox.showwarning(
                "Processamento em Lote",
                "Nenhuma imagem disponível. Escolha uma pasta para continuar."
            )
            return
        total = len(self.batch_images)
        start_index = max(self.batch_next_index, self.batch_index + 1)
        skipped_any = False
        for idx in range(start_index, total):
            if self._load_batch_image_at_index(idx):
                if skipped_any:
                    messagebox.showinfo(
                        "Processamento em Lote",
                        "Algumas imagens foram puladas por não serem válidas."
                    )
                return
            skipped_any = True
        messagebox.showinfo(
            "Processamento em Lote",
            "Todas as imagens da pasta já foram exibidas."
        )
        processed = self.batch_index + 1 if self.batch_index >= 0 else 0
        self.batch_info_var.set(f"Processo concluído ({processed}/{total})")
        self._batch_completed = True
        self._update_batch_controls_state()
        self._notify_batch_progress()
        self.batch_next_index = total

    def load_previous_batch_image(self):
        if not self.batch_mode_var.get():
            return
        if not self.batch_images:
            messagebox.showwarning(
                "Processamento em Lote",
                "Nenhuma imagem disponível. Escolha uma pasta para continuar."
            )
            return
        if self.batch_index <= 0:
            messagebox.showinfo(
                "Processamento em Lote",
                "Você já está na primeira imagem do lote."
            )
            self._update_batch_controls_state()
            return
        for idx in range(self.batch_index - 1, -1, -1):
            if self._load_batch_image_at_index(idx):
                return
        messagebox.showwarning(
            "Processamento em Lote",
            "Não foi possível carregar a imagem anterior do lote."
        )
        self._update_batch_controls_state()

    def remove_current_batch_image(self):
        if not self.batch_mode_var.get() or not 0 <= self.batch_index < len(self.batch_images):
            return
        index = self.batch_index
        file_path = self.batch_images[index]
        cache_is_current = self._batch_results_signature == self._current_batch_results_signature()
        self.batch_images.pop(index)
        self.batch_calibration_selections.pop(file_path, None)
        self.processed_batch_details.pop(os.path.abspath(file_path), None)
        if cache_is_current:
            self.processed_batch_results = [item for item in self.processed_batch_results if item[0] != os.path.abspath(file_path)]
            self._batch_results_signature = self._current_batch_results_signature()
        else:
            self.processed_batch_results = []
            self.processed_batch_details = {}
            self._batch_results_signature = None
            self._batch_fully_processed = False
        self.batch_index = -1
        self.batch_next_index = 0
        self._batch_completed = False
        candidates = list(range(index, len(self.batch_images))) + list(range(index - 1, -1, -1))
        if not any(self._load_batch_image_at_index(candidate) for candidate in candidates):
            self._batch_fully_processed = False
            self.batch_mode_var.set(False)
            self.current_image_path = None
            self.img_original = None
            self.indices = None
            self.seg_map = None
            self.base_seg_map = None
            self.canvas_view.clear_image()
            self._reset_metric_vars()
            self._directed_committed = {"straw": 0, "soil": 0}
            self.batch_info_var.set(
                "Nenhuma imagem no lote" if not self.batch_images else "Nenhuma imagem válida no lote"
            )
            self._update_image_status()
            self._sync_directed_controls()
            self._update_batch_controls_state()
            self._notify_batch_progress()
        self._update_batch_mean_display()

    def _current_batch_results_signature(self):
        if not self.directed_engine.is_ready():
            return None
        sens_planta, bias_palha = self._current_slider_values()
        return (
            tuple(self.batch_images),
            sens_planta,
            bias_palha,
            float(self.slider_limpeza.get()),
            bool(self.reduce_quality_var.get()),
            json.dumps(self.directed_engine.export_profile(), sort_keys=True)
        )

    def _classify_batch_image(self, file_path, sens_planta, bias_palha):
        detail = self._classify_batch_image_details(file_path, sens_planta, bias_palha)
        return detail[0] if detail is not None else None

    def _classify_batch_image_details(self, file_path, sens_planta, bias_palha):
        img = read_image(file_path)
        if img is None:
            return None
        img = self._prepare_image(img)
        indices = compute_all_indices(img)
        base_map = adjust_segmentation(
            img,
            indices,
            sens_planta=sens_planta,
            bias_palha=bias_palha,
            limpeza=self.slider_limpeza.get()
        )
        seg_map = self.directed_engine.apply(img, base_map, bias_palha=bias_palha)
        item = (
            self.batch_display_names.get(file_path, os.path.basename(file_path)),
            img, seg_map, None,
        )
        return item, indices, base_map

    def _restore_processed_batch_image(self, file_path):
        if self._batch_results_signature != self._current_batch_results_signature():
            return False
        if os.path.abspath(file_path) not in self.processed_batch_details:
            return False
        # Reconstruir somente a imagem atualmente aberta. O resultado do lote
        # guarda percentuais compactos, não arrays grandes por imagem.
        sens_planta, bias_palha = self._current_slider_values()
        detail = self._classify_batch_image_details(file_path, sens_planta, bias_palha)
        if detail is None:
            return False
        (name, img, seg_map, _discard), indices, base_map = detail
        self.img_original = img
        self.indices = indices
        self.base_seg_map = base_map
        self.seg_map = seg_map
        self.change_view_mode()
        self.update_metrics_display()
        return True

    def process_all_batch_images(self):
        if not self.batch_images:
            messagebox.showwarning(
                "Processar todas",
                "Carregue um lote de imagens antes de iniciar o processamento."
            )
            return
        if not self.directed_engine.is_ready():
            messagebox.showwarning(
                "Processar todas",
                "Conclua a calibração direcionada antes de processar o lote."
            )
            return

        results = []
        details_by_path = {}
        skipped = []
        total = len(self.batch_images)
        sens_planta, bias_palha = self._current_slider_values()
        previous_info = self.batch_info_var.get()
        self.btn_process.config(state="disabled")
        self._batch_fully_processed = False
        progress_dialog = tk.Toplevel(self)
        progress_dialog.title("Processando lote")
        progress_dialog.transient(self.winfo_toplevel())
        progress_dialog.resizable(False, False)
        progress_dialog.protocol("WM_DELETE_WINDOW", lambda: None)
        progress_body = ttk.Frame(progress_dialog, padding=20)
        progress_body.pack(fill="both", expand=True)
        progress_text = tk.StringVar(value=f"Processando imagem 1 de {total}...")
        ttk.Label(progress_body, textvariable=progress_text).pack(anchor="w", pady=(0, 10))
        progress_bar = ttk.Progressbar(progress_body, mode="determinate", maximum=total, length=340)
        progress_bar.pack(fill="x")
        center_on_screen(progress_dialog)
        progress_dialog.lift()
        progress_dialog.update_idletasks()
        try:
            for index, file_path in enumerate(self.batch_images, start=1):
                status = f"Processando imagem {index} de {total}..."
                self.batch_info_var.set(status)
                progress_text.set(status)
                progress_dialog.update_idletasks()
                detail = self._classify_batch_image_details(file_path, sens_planta, bias_palha)
                if detail is None:
                    skipped.append(os.path.basename(file_path))
                else:
                    result, _indices, _base_map = detail
                    metrics = calculate_percentages(result[2])
                    absolute_path = os.path.abspath(file_path)
                    results.append((absolute_path, result[0], metrics))
                    details_by_path[absolute_path] = metrics
                    # Permitir que NumPy/OpenCV liberem os arrays antes da
                    # próxima imagem do lote.
                    del detail, result, _indices, _base_map
                progress_bar["value"] = index
                progress_dialog.update_idletasks()

            self.processed_batch_results = results
            self.processed_batch_details = details_by_path
            self._batch_results_signature = self._current_batch_results_signature()
            self._update_batch_mean_display()
            self._batch_completed = True
            self._batch_fully_processed = True
            if self.current_image_path:
                self._restore_processed_batch_image(self.current_image_path)
            self.batch_info_var.set(f"Processamento concluído ({len(results)}/{total})")
            progress_dialog.destroy()
            if skipped:
                messagebox.showwarning(
                    "Processar todas",
                    f"{len(results)} de {total} imagens processadas.\n"
                    f"{len(skipped)} imagem(ns) inválida(s) foram ignoradas."
                )
            else:
                messagebox.showinfo(
                    "Processar todas",
                    f"Processamento concluído para {len(results)} imagem(ns)."
                )
        except Exception as exc:
            self.processed_batch_results = []
            self.processed_batch_details = {}
            self._batch_results_signature = None
            self._update_batch_mean_display()
            self.batch_info_var.set(previous_info)
            if progress_dialog.winfo_exists():
                progress_dialog.destroy()
            messagebox.showerror("Processar todas", f"O processamento do lote falhou.\n{exc}")
        finally:
            if progress_dialog.winfo_exists():
                progress_dialog.destroy()
            self._sync_directed_controls()
            self._refresh_filmstrip()
