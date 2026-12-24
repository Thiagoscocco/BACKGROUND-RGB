import os
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from backgroundrgb.core.metrics import (
    build_metrics_rows, invert_metrics, merge_straw_into_soil,
)
from backgroundrgb.export.a4_sheets import save_comparison_a4, save_grouped_a4
from backgroundrgb.export.files import unique_export_path
from backgroundrgb.export.result_image import render_result_image, save_result_image
from backgroundrgb.export.tables import save_results_csv, save_results_workbook
from backgroundrgb.ui.window_utils import center_on_screen



class ExportMixin:
    def _open_export_progress(self, total):
        dialog = tk.Toplevel(self)
        dialog.title("Salvando processamento")
        dialog.transient(self.winfo_toplevel())
        dialog.resizable(False, False)
        dialog.protocol("WM_DELETE_WINDOW", lambda: None)
        body = ttk.Frame(dialog, padding=20)
        body.pack(fill="both", expand=True)
        text_var = tk.StringVar(value="Preparando exportação...")
        ttk.Label(body, textvariable=text_var).pack(anchor="w", pady=(0, 10))
        bar = ttk.Progressbar(body, mode="determinate", maximum=max(total, 1), length=340)
        bar.pack(fill="x")
        center_on_screen(dialog)
        dialog.lift()
        dialog.update_idletasks()
        return {"dialog": dialog, "text": text_var, "bar": bar, "done": 0, "total": max(total, 1)}

    @staticmethod
    def _export_progress_update(progress, label, completed=False):
        if progress is None:
            return
        progress["text"].set(label)
        if completed:
            progress["done"] += 1
            progress["bar"]["value"] = min(progress["done"], progress["total"])
        progress["dialog"].update_idletasks()

    # ------------------------------------------------------------------
    # Aba Exportar (opções usadas pelo botão Salvar)
    # ------------------------------------------------------------------
    def _build_export_tab(self, tab):
        self._export_context = None
        self.export_drive_var = tk.BooleanVar(value=False)
        self.export_png_var = tk.BooleanVar(value=True)
        self.export_individual_var = tk.BooleanVar(value=True)
        self.export_grouped_var = tk.BooleanVar(value=False)
        self.export_comparison_var = tk.BooleanVar(value=False)
        self.export_excel_var = tk.BooleanVar(value=False)
        self.export_csv_var = tk.BooleanVar(value=False)
        self.export_drive_target_var = tk.StringVar()
        self.export_local_title_var = tk.StringVar(value="No computador")

        self.export_drive_box = ttk.Frame(tab)
        self._title(self.export_drive_box, "Google Drive", first=True)
        ttk.Checkbutton(
            self.export_drive_box, text="Salvar no banco de dados do Drive", variable=self.export_drive_var
        ).pack(anchor="w")
        self._hint(self.export_drive_box, textvariable=self.export_drive_target_var, padx=(28, 0), pady=(2, 0))
        self._hint(
            self.export_drive_box,
            text="Usado na Análise de dados (comparação entre parcelas e variação temporal).",
            padx=(28, 0), pady=(2, 0)
        )
        ttk.Separator(self.export_drive_box).pack(fill="x", pady=12)

        self.export_local_box = ttk.Frame(tab)
        self.export_local_box.pack(fill="x")
        ttk.Label(self.export_local_box, textvariable=self.export_local_title_var, style="Title.TLabel").pack(
            anchor="w", pady=(0, 6)
        )
        ttk.Checkbutton(
            self.export_local_box, text="Imagens em PNG", variable=self.export_png_var,
            command=self._refresh_export_options
        ).pack(anchor="w")
        png_options = ttk.Frame(self.export_local_box)
        png_options.pack(fill="x", padx=(28, 0))
        self.export_png_checks = {}
        for key, text, variable in (
            ("individual", "Individualmente", self.export_individual_var),
            ("grouped", "Agrupadas (10 por folha A4)", self.export_grouped_var),
            ("comparison", "Comparativas: original e mapa (4 por A4)", self.export_comparison_var),
            ("footer", "Com rodapé de percentuais", self.save_with_footer_var),
        ):
            check = ttk.Checkbutton(png_options, text=text, variable=variable)
            check.pack(anchor="w")
            self.export_png_checks[key] = check
        self.export_grouped_hint = self._hint(png_options, text="A folha A4 agrupada fica disponível ao carregar um lote.")
        ttk.Checkbutton(self.export_local_box, text="Planilha do Excel", variable=self.export_excel_var).pack(
            anchor="w", pady=(6, 0)
        )
        self.export_csv_check = ttk.Checkbutton(
            self.export_local_box, text="Dados CSV para análise", variable=self.export_csv_var
        )
        self.export_csv_check.pack(anchor="w")

        ttk.Separator(tab).pack(fill="x", pady=12)
        self._hint(
            tab,
            text="Ignorar palha e Inverter classificação seguem a aba Classificação. "
                 "As imagens usam o modo de visualização atual.",
        )
        self.btn_export_save = ttk.Button(
            tab, text="Salvar processamento", style="Accent.TButton", command=self.open_export_options
        )
        self.btn_export_save.pack(fill="x", pady=(12, 0))

    def _refresh_export_options(self):
        is_batch = bool(self.batch_mode_var.get() and self.batch_images)
        drive_key = self.active_drive_parcel_key()
        context = "drive" if drive_key is not None else "batch" if is_batch else "single"
        if context != self._export_context:
            # padrões por tipo de carga, como no antigo "Salvar Processamento"
            self._export_context = context
            self.export_drive_var.set(context == "drive")
            self.export_png_var.set(context != "drive")
            self.export_csv_var.set(context == "batch")
        if drive_key is not None:
            self.export_drive_target_var.set(f"{drive_key.describe()}  •  {len(self.batch_images)} imagem(ns)")
            if not self.export_drive_box.winfo_manager():
                self.export_drive_box.pack(fill="x", before=self.export_local_box)
            self.export_local_title_var.set("No computador (opcional)")
        else:
            self.export_drive_box.pack_forget()
            self.export_local_title_var.set("No computador")
        png_state = "normal" if self.export_png_var.get() else "disabled"
        for key, check in self.export_png_checks.items():
            check.configure(state=png_state if key != "grouped" or is_batch else "disabled")
        if is_batch:
            self.export_grouped_hint.pack_forget()
        elif not self.export_grouped_hint.winfo_manager():
            self.export_grouped_hint.pack(anchor="w")
        self.export_csv_check.configure(state="normal" if is_batch else "disabled")

    def _collect_export_options(self):
        title = "Salvar Processamento"
        save_drive = bool(self.active_drive_parcel_key() is not None and self.export_drive_var.get())
        is_batch = bool(self.batch_mode_var.get() and self.batch_images)
        save_csv = bool(is_batch and self.export_csv_var.get())
        if not any((save_drive, self.export_png_var.get(), self.export_excel_var.get(), save_csv)):
            messagebox.showwarning(title, "Selecione ao menos um destino para salvar na aba Exportar.")
            return None
        grouped = bool(is_batch and self.export_grouped_var.get())
        if self.export_png_var.get() and not any(
            (self.export_individual_var.get(), grouped, self.export_comparison_var.get())
        ):
            messagebox.showwarning(title, "Selecione ao menos uma organização das imagens na aba Exportar.")
            return None
        return {
            "save_drive": save_drive,
            "save_png": self.export_png_var.get(),
            "save_excel": self.export_excel_var.get(),
            "save_csv": save_csv,
            "individual": self.export_individual_var.get(),
            "grouped": grouped,
            "comparison": self.export_comparison_var.get(),
            "footer": self.save_with_footer_var.get(),
            "ignore_straw": self.ignore_straw_var.get(),
        }

    # ------------------------------------------------------------------
    # Salvar
    # ------------------------------------------------------------------
    def open_export_options(self):
        if self.batch_mode_var.get() and self.batch_images:
            if not self.directed_engine.is_ready():
                messagebox.showwarning(
                    "Salvar Processamento",
                    "Conclua a calibração direcionada antes de exportar o lote."
                )
                return
        elif self.img_original is None or self.seg_map is None:
            messagebox.showwarning(
                "Salvar Processamento",
                "Carregue e processe uma imagem antes de salvar."
            )
            return

        options = self._collect_export_options()
        if options is not None:
            self._export_processing(options)

    def _iter_export_items(self, progress=None, phase="Salvando imagem"):
        if self.batch_mode_var.get() and self.batch_images:
            sens_planta, bias_palha = self._current_slider_values()
            total = len(self.batch_images)
            for index, file_path in enumerate(self.batch_images, start=1):
                self._export_progress_update(progress, f"{phase} {index} de {total}...")
                result = self._classify_batch_image(file_path, sens_planta, bias_palha)
                if result is not None:
                    yield result
                else:
                    self._export_progress_update(progress, f"{phase} {index} de {total}: imagem ignorada", completed=True)
            return
        if self.img_original is None or self.seg_map is None:
            return
        discard_mask = self.canvas_view.discard_mask
        yield (os.path.basename(self.current_image_path or "imagem"), self.img_original, self.seg_map, discard_mask)

    def _get_export_metrics_rows(self, ignore_straw, progress=None):
        signature = self._current_batch_results_signature() if self.batch_mode_var.get() else None
        if self.batch_mode_var.get() and signature == self._batch_results_signature and self.processed_batch_results:
            rows = [(name, dict(metrics)) for _path, name, metrics in self.processed_batch_results]
            if self.invert_class_var.get():
                rows = [(name, invert_metrics(metrics)) for name, metrics in rows]
            if ignore_straw:
                rows = [(name, merge_straw_into_soil(metrics)) for name, metrics in rows]
            return rows
        rows = []
        for index, (name, _img, seg_map, discard_mask) in enumerate(
            self._iter_export_items(progress, "Calculando métricas da imagem"), start=1
        ):
            item = (name, _img, seg_map, discard_mask)
            rows.extend(build_metrics_rows([item], self.invert_class_var.get(), ignore_straw))
            total = len(self.batch_images) if self.batch_mode_var.get() else 1
            self._export_progress_update(progress, f"Calculando métricas: imagem {index} de {total}...", completed=True)
        return rows

    def _export_processing(self, options):
        local = options["save_png"] or options["save_excel"] or options.get("save_csv")
        if options.get("save_drive"):
            saved = self._save_to_drive_database(options)
            if not local:
                return
            if saved is None:
                # falha ou cancelamento no Drive: confirma se ainda quer salvar no computador
                if not messagebox.askyesno(
                    "Salvar Processamento",
                    "A parcela não foi salva no Drive. Deseja continuar salvando no computador?"
                ):
                    return
        if local:
            self._export_to_computer(options)

    def _export_to_computer(self, options):
        is_batch = bool(self.batch_mode_var.get() and self.batch_images)
        batch_name = os.path.basename(os.path.normpath(self.batch_folder_path)) if is_batch else ""
        processed_folder_name = f"{batch_name or 'lote'}_processado" if is_batch else ""
        folder = None
        if options["save_png"] or options["save_excel"]:
            folder = filedialog.askdirectory(title="Pasta para imagens e planilha")
            if not folder:
                return
            if is_batch:
                folder = os.path.join(folder, processed_folder_name)
        csv_path = None
        if options.get("save_csv"):
            data_folder = filedialog.askdirectory(title="Pasta para os CSVs de análise")
            if not data_folder:
                return
            if is_batch:
                data_folder = os.path.join(data_folder, processed_folder_name)
            csv_name = (batch_name or os.path.basename(os.path.normpath(self.batch_folder_path))) + ".csv"
            csv_path = os.path.join(data_folder, csv_name)
            if os.path.exists(csv_path) and not messagebox.askyesno(
                "Salvar Processamento", f"O arquivo {csv_name} já existe. Substituir?"
            ):
                return
        try:
            is_batch = bool(self.batch_mode_var.get() and self.batch_images)
            cached = (
                is_batch
                and self._batch_results_signature == self._current_batch_results_signature()
                and bool(self.processed_batch_results)
            )
            image_count = len(self.batch_images) if is_batch else 1
            png_runs = int(bool(options["save_png"] and options["individual"]))
            png_runs += int(bool(options["save_png"] and options["grouped"]))
            png_runs += int(bool(options["save_png"] and options["comparison"]))
            metrics_run = int(bool(options["save_excel"] or csv_path) and not cached)
            table_runs = int(bool(options["save_excel"])) + int(bool(csv_path))
            progress = self._open_export_progress(image_count * (png_runs + metrics_run) + table_runs)
            metrics_rows = self._get_export_metrics_rows(options["ignore_straw"], progress) if (options["save_excel"] or csv_path) else None
            if is_batch:
                item_count = (
                    len(metrics_rows) if metrics_rows is not None
                    else sum(1 for file_path in self.batch_images if os.path.exists(file_path))
                )
            else:
                item_count = int(self.img_original is not None and self.seg_map is not None)
            if item_count == 0:
                messagebox.showwarning("Salvar Processamento", "Nenhuma imagem válida para exportar.")
                return

            for output_folder in (folder, os.path.dirname(csv_path) if csv_path else None):
                if output_folder:
                    os.makedirs(output_folder, exist_ok=True)

            if options["save_png"]:
                if options["individual"]:
                    self._save_individual_pngs(self._iter_export_items(progress, "Salvando imagem"), folder, options, progress)
                if options["grouped"]:
                    self._save_grouped_a4(self._iter_export_items(progress, "Montando folha A4"), folder, options, progress)
                if options["comparison"]:
                    self._save_comparison_a4(self._iter_export_items(progress, "Montando comparativo"), folder, options, progress)
            if options["save_excel"] or csv_path:
                if options["save_excel"]:
                    self._save_export_workbook(metrics_rows, folder)
                    self._export_progress_update(progress, "Salvando planilha Excel...", completed=True)
                if csv_path:
                    self._save_export_csv(metrics_rows, csv_path)
                    self._export_progress_update(progress, "Salvando arquivo CSV...", completed=True)

            messagebox.showinfo(
                "Salvar Processamento",
                f"Exportação concluída: {item_count} imagem(ns)."
            )
        except Exception as exc:
            messagebox.showerror("Salvar Processamento", f"Não foi possível concluir a exportação.\n{exc}")
        finally:
            if "progress" in locals() and progress["dialog"].winfo_exists():
                progress["dialog"].destroy()

    # ------------------------------------------------------------------
    # Banco de dados no Drive
    # ------------------------------------------------------------------
    def _save_to_drive_database(self, options):
        from backgroundrgb.integrations.google_drive import DriveSourceError
        from backgroundrgb.integrations.results_sync import ResultsSync, mark_pending_upload
        from backgroundrgb.storage import results_db

        title = "Salvar no Drive"
        key = self.active_drive_parcel_key()
        if key is None:
            messagebox.showwarning(
                title,
                "Esta parcela não segue a estrutura Experimento / Leitura / Talhão / Parcela "
                "da pasta BackgroundRGB e não pode ser salva no banco de dados."
            )
            return None
        if self.drive_client is None:
            messagebox.showwarning(title, "Conecte ao Google Drive antes de salvar no banco de dados.")
            return None

        top = self.winfo_toplevel()
        top.config(cursor="watch")
        top.update_idletasks()
        try:
            sync = ResultsSync(self.drive_client)
            try:
                warning = sync.pull()
            except (DriveSourceError, OSError) as exc:
                messagebox.showerror(title, f"Não foi possível obter o banco de dados do Drive.\n{exc}")
                return None
            if warning:
                messagebox.showwarning(title, warning)

            existing = results_db.find_processamento(key)
            if existing is not None:
                when = existing["processado_em"].replace("T", " ")
                if not messagebox.askyesno(
                    title,
                    f"Esta parcela já está salva no banco de dados:\n{key.describe()}\n"
                    f"Processada em {when}, {existing['n_imagens']} imagem(ns).\n\n"
                    "Deseja sobrescrever com o processamento atual?"
                ):
                    return None

            rows = self._get_export_metrics_rows(options["ignore_straw"])
            if not rows:
                messagebox.showwarning(title, "Nenhuma imagem válida para salvar.")
                return None
            mark_pending_upload()
            results_db.save_processamento(
                key,
                rows,
                calibration_name=self.active_calibration_name,
                calibration=self.directed_engine.export_profile() if self.directed_engine.is_ready() else None,
                adjustments=self._current_slider_snapshot(),
                ignore_straw=options["ignore_straw"],
                inverted=self.invert_class_var.get(),
            )
            try:
                sync.push()
            except (DriveSourceError, OSError) as exc:
                messagebox.showwarning(
                    title,
                    "A parcela foi salva no banco local, mas o envio ao Drive falhou. "
                    f"Ele será refeito na próxima conexão.\n{exc}"
                )
            else:
                messagebox.showinfo(title, f"Parcela salva no Drive:\n{key.describe()}\n{len(rows)} imagem(ns).")
            return True
        except Exception as exc:
            messagebox.showerror(title, f"Não foi possível salvar no banco de dados.\n{exc}")
            return None
        finally:
            top.config(cursor="")
            self._refresh_drive_parcel_labels()

    # ------------------------------------------------------------------
    # Formatos de saída
    # ------------------------------------------------------------------
    def _render_export_image(self, img, seg_map, discard_mask, options):
        return render_result_image(
            img,
            seg_map,
            discard_mask,
            mode=self._export_view_mode(),
            invert=self.invert_class_var.get(),
            ignore_straw=options["ignore_straw"],
            with_footer=options["footer"]
        )

    def _save_individual_pngs(self, items, folder, options, progress=None):
        for index, (name, img, seg_map, discard_mask) in enumerate(items, start=1):
            stem = os.path.splitext(name)[0] or f"imagem_{index:03d}"
            destination = unique_export_path(folder, f"{stem}_processada.png")
            save_result_image(destination, self._render_export_image(img, seg_map, discard_mask, options))
            self._export_progress_update(progress, f"Salvando imagem {index}...", completed=True)

    def _save_grouped_a4(self, items, folder, options, progress=None):
        save_grouped_a4(
            items,
            folder,
            lambda img, seg_map, discard_mask: self._render_export_image(img, seg_map, discard_mask, options),
            on_item_done=lambda index: self._export_progress_update(progress, f"Montando folha A4: imagem {index}...", completed=True),
        )

    def _save_comparison_a4(self, items, folder, options, progress=None):
        save_comparison_a4(
            items,
            folder,
            invert=self.invert_class_var.get(),
            ignore_straw=options["ignore_straw"],
            on_item_done=lambda index: self._export_progress_update(progress, f"Montando comparativo: imagem {index}...", completed=True),
        )

    def _build_export_metrics(self, items, ignore_straw):
        return build_metrics_rows(items, self.invert_class_var.get(), ignore_straw)

    @staticmethod
    def _save_export_csv(rows, path):
        save_results_csv(rows, path)

    @staticmethod
    def _save_export_workbook(rows, folder):
        save_results_workbook(rows, folder)
