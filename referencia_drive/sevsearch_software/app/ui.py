import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path
from queue import Empty, Queue
from threading import Event
from tkinter import Canvas, Label as TkLabel, StringVar, filedialog, messagebox

import ttkbootstrap as ttk
from ttkbootstrap.scrolled import ScrolledFrame
from PIL import Image, ImageOps, ImageTk

from .catalog import CatalogItem, child_folder_kinds, folder_name, parse_folder, parse_image
from .config import (
    DAMAGE_MODES, DEFAULT_DAMAGE_MODE, IMAGE_SUFFIXES, PROCESSING_VERSION, ROOT_FOLDER_ID,
    TOKEN_PATH,
)
from .drive import DriveClient
from .export import ProcessedImageExporter
from .processing import Processor
from .processing_job import ProcessingJob
from .progress_window import ProcessingWindow
from .settings import Settings, normalize_folder_id
from .store import Store
from .processing_engine.config import DEFAULT_MODEL_REVISION


PRIMARY = "primary"
SECONDARY = "secondary"
DANGER = "danger"


class DesktopApp(ttk.Window):
    def __init__(self):
        super().__init__(themename="flatly")
        self.title("SevSearch Software")
        self.geometry("1280x800")
        self.minsize(980, 620)

        self.settings = Settings.load()
        self.store = Store()
        self.drive = DriveClient()
        self.processor = Processor()
        self.exporter = ProcessedImageExporter()
        self.executor = ThreadPoolExecutor(max_workers=1)
        self.processing_executor = ThreadPoolExecutor(max_workers=1)
        self.ui_events = Queue()
        self.closing = False
        self.busy = False
        self.processing_active = False
        self.processing_cancel = Event()
        self.progress_window = None
        self.page_mode = "home"
        self.path_stack = []
        self.experiments = []
        self.items = []
        self.current_image = None
        self.preview_path = None
        self.preview_mode = "original"
        self.preview_photo = None
        self.preview_canvas = None
        self.preview_source_image = None
        self.preview_source_path = None
        self.preview_zoom = 1.0
        self.preview_pan_x = 0
        self.preview_pan_y = 0
        self.preview_drag_origin = None
        self.preview_fit_scale = 1.0
        self.preview_mode_buttons = {}
        self.unit_images = []
        self.unit_index = 0
        self.unit_image_label = None
        self.unit_metric_labels = []
        self.default_damage_mode = DEFAULT_DAMAGE_MODE
        self.status_var = StringVar(value="Configure o Google Drive para carregar experimentos.")

        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(2, weight=1)
        self._build_shell()
        self._render()
        self.protocol("WM_DELETE_WINDOW", self._close)
        self.after(80, self._drain_ui_events)
        if TOKEN_PATH.exists() and self.settings.credentials_path:
            self.after(200, self._connect_drive)

    def _build_shell(self):
        header = ttk.Frame(self, padding=(18, 12))
        header.grid(row=0, column=0, sticky="ew")
        header.grid_columnconfigure(1, weight=1)
        ttk.Label(header, text="SevSearch", font=("Arial", 18, "bold")).grid(
            row=0, column=0, sticky="w", padx=(0, 14)
        )
        ttk.Label(header, text="Análise de imagens", bootstyle="dark").grid(
            row=0, column=1, sticky="w"
        )
        self._button(header, "Início", self._go_home, SECONDARY).grid(row=0, column=2, padx=4)
        self._button(header, "Configurações", self._go_settings, SECONDARY).grid(
            row=0, column=3, padx=(4, 0)
        )
        self.progress_button = self._button(
            header, "Progresso", self._show_processing_window, SECONDARY,
        )
        self.progress_button.grid(row=0, column=4, padx=(4, 0))
        self.progress_button.grid_remove()
        ttk.Separator(self, orient="horizontal").grid(row=1, column=0, sticky="ew")

        workspace = ttk.Frame(self)
        workspace.grid(row=2, column=0, padx=14, pady=12, sticky="nsew")
        workspace.grid_rowconfigure(0, weight=1)
        workspace.grid_columnconfigure(0, weight=1)

        self.main_panel = ttk.Frame(workspace)
        self.main_panel.grid(row=0, column=0, padx=(0, 12), sticky="nsew")

        self.sidebar = ttk.Frame(workspace, width=350)
        self.sidebar.grid(row=0, column=1, sticky="ns")
        self.sidebar.grid_propagate(False)

        ttk.Separator(self, orient="horizontal").grid(row=3, column=0, sticky="ew")
        footer = ttk.Frame(self, padding=(18, 7))
        footer.grid(row=4, column=0, sticky="ew")
        footer.grid_columnconfigure(0, weight=1)
        self.status_label = ttk.Label(footer, textvariable=self.status_var, bootstyle="dark")
        self.status_label.grid(row=0, column=0, sticky="w")
        ttk.Label(
            footer, text="Thiagoscocco 2026",
            font=("Arial", 9, "italic"), bootstyle="secondary",
        ).grid(row=0, column=1, sticky="e", padx=(18, 0))

    def _clear(self):
        for panel in (self.main_panel, self.sidebar):
            for child in panel.winfo_children():
                child.destroy()

    def _render(self):
        self._clear()
        if self.page_mode == "settings":
            self._render_settings()
        elif self.page_mode == "unit":
            self._render_unit()
        elif not self.path_stack:
            self._render_home()
        elif self.path_stack[-1].kind == "parcel":
            self._render_parcel()
        else:
            self._render_folder()

    def _label(self, parent, text, size=11, color=None, weight="normal", **kwargs):
        if color == SECONDARY:
            kwargs["bootstyle"] = "dark"
        elif color == PRIMARY:
            kwargs["bootstyle"] = PRIMARY
        return ttk.Label(parent, text=text, font=("Arial", size, weight), **kwargs)

    def _button(self, parent, text, command, color=PRIMARY, **kwargs):
        width = kwargs.pop("width", None)
        height = kwargs.pop("height", None)
        if width is not None:
            kwargs["width"] = max(12, int(width / 10))
        if height is not None and height >= 55:
            kwargs["padding"] = (8, 10)
        style = PRIMARY if color == PRIMARY else f"{color} outline"
        return ttk.Button(parent, text=text, command=command, bootstyle=style, **kwargs)

    def _heading(self, text, subtitle=""):
        top = ttk.Frame(self.main_panel)
        top.pack(fill="x", padx=16, pady=(12, 10))
        self._label(top, text, size=18, weight="bold", anchor="w").pack(fill="x")
        if subtitle:
            self._label(top, subtitle, size=10, color=SECONDARY, anchor="w").pack(fill="x", pady=(4, 0))

    def _side_section(self, title):
        section = ttk.Labelframe(self.sidebar, text=title, padding=10)
        section.pack(fill="x", padx=8, pady=(0, 10))
        return section

    def _card(self, parent, title, subtitle, command, metrics=None):
        card = ttk.Frame(parent, relief="solid", borderwidth=1, padding=(10, 7))
        card.pack(fill="x", padx=(2, 4), pady=(3, 4))
        content = ttk.Frame(card)
        content.pack(fill="x")
        text_area = ttk.Frame(content)
        text_area.pack(side="left", fill="x", expand=True)
        self._label(text_area, title, anchor="w", weight="bold").pack(fill="x")
        if subtitle:
            self._label(
                text_area, subtitle, size=9, color=SECONDARY, anchor="w"
            ).pack(fill="x", pady=(2, 0))
        if metrics:
            self._metric_badges(content, metrics).pack(side="right", padx=(10, 2))

        def activate(_event=None):
            command()
            return "break"

        def bind_card(widget):
            widget.configure(cursor="hand2")
            widget.bind("<Button-1>", activate)
            for child in widget.winfo_children():
                bind_card(child)

        bind_card(card)

    def _metric_badges(self, parent, summary):
        badges = ttk.Frame(parent)
        TkLabel(
            badges, text=f"Sadia {summary['healthy_pct']:.2f}%",
            bg="#e5f3e9", fg="#26703e", padx=7, pady=4,
            font=("Arial", 9, "bold"), borderwidth=0,
        ).pack(side="left", padx=(0, 4))
        TkLabel(
            badges, text=f"Doente {summary['severity_pct']:.2f}%",
            bg="#fff0df", fg="#a85b13", padx=7, pady=4,
            font=("Arial", 9, "bold"), borderwidth=0,
        ).pack(side="left")
        return badges

    def _summary_for_item(self, item):
        reading = item if item.kind == "reading" else self._reading_item()
        if reading is None:
            return None
        block_id = None
        parcel_id = None
        if item.kind == "block":
            block_id = item.id
        elif item.kind == "parcel":
            parcel_id = item.id
            block = next((entry for entry in self.path_stack if entry.kind == "block"), None)
            block_id = block.id if block else None
        damage_mode = self.store.get_reading_mode(reading.id) or self.default_damage_mode
        return self.store.get_reading_summary(
            reading.id,
            confidence=self.settings.confidence,
            damage_mode=damage_mode,
            block_id=block_id,
            parcel_id=parcel_id,
            model_revision=self.settings.model_revision,
        )

    def _set_status(self, text, error=False):
        self.status_var.set(text)
        self.status_label.configure(bootstyle=DANGER if error else "dark")

    def _drain_ui_events(self):
        if self.closing:
            return
        while True:
            try:
                callback = self.ui_events.get_nowait()
            except Empty:
                break
            callback()
        self.after(80, self._drain_ui_events)

    def _run_task(self, label, work, success):
        if self.busy:
            self._set_status("Aguarde a tarefa atual terminar.")
            return
        self.busy = True
        self._set_status(label)
        future = self.executor.submit(work)

        def finished(done):
            def apply():
                self.busy = False
                try:
                    result = done.result()
                    success(result)
                except Exception as exc:
                    self._set_status(f"Erro: {exc}", error=True)
                    messagebox.showerror("SevSearch", str(exc), parent=self)

            self.ui_events.put(apply)

        future.add_done_callback(finished)

    def _connect_drive(self):
        if self.processing_active:
            self._set_status("Aguarde o processamento terminar antes de reconectar o Drive.")
            return
        self.settings.save()

        def work():
            email = self.drive.connect(self.settings.credentials_path)
            root = self.drive.get_root(self.settings.root_folder_id)
            folders = self.drive.list_children(root["id"])
            experiments = [item for file in folders
                           if (item := parse_folder(file, "experiment")) is not None]
            experiments.sort(key=lambda item: item.label.casefold())
            return email, root, experiments

        def success(result):
            email, root, self.experiments = result
            self.page_mode = "home"
            self.path_stack.clear()
            self._set_status(f"Drive conectado: {email} • pasta {root['name']}")
            self._render()

        self._run_task("Conectando ao Google Drive…", work, success)

    def _refresh_drive(self):
        if self.drive.service is None:
            self._go_settings()
            self._set_status("Selecione as credenciais e conecte o Drive.")
            return

        def work():
            root = self.drive.get_root(self.settings.root_folder_id)
            files = self.drive.list_children(root["id"])
            experiments = [item for file in files
                           if (item := parse_folder(file, "experiment")) is not None]
            experiments.sort(key=lambda item: item.label.casefold())
            return experiments

        def success(experiments):
            self.experiments = experiments
            self._set_status(f"{len(experiments)} experimento(s) encontrado(s) no Drive.")
            self._render()

        self._run_task("Atualizando experimentos…", work, success)

    def _go_home(self):
        self.page_mode = "home"
        self.path_stack.clear()
        self.current_image = None
        self._render()

    def _go_settings(self):
        self.page_mode = "settings"
        self._render()

    def _render_home(self):
        self._heading("Experimentos em andamento", "Selecione um experimento para navegar pelas leituras do Drive.")
        actions = ttk.Frame(self.main_panel)
        actions.pack(fill="x", padx=24, pady=(0, 12))
        self._button(actions, "+ Novo experimento", self._new_experiment).pack(side="left", padx=(0, 8))
        self._button(actions, "Teste unitário", self._start_unit_test, SECONDARY).pack(side="left", padx=8)
        self._button(actions, "Atualizar Drive", self._refresh_drive, SECONDARY).pack(side="right")
        listing = ScrolledFrame(self.main_panel, autohide=False)
        listing.pack(fill="both", expand=True, padx=20, pady=(0, 18))
        if self.experiments:
            for experiment in self.experiments:
                metadata = self.store.get_experiment(experiment.id)
                details = " • ".join(filter(None, [
                    metadata["culture"] if metadata else "",
                    metadata["start_date"] if metadata else "",
                ]))
                self._card(
                    listing, experiment.label, details,
                    lambda item=experiment: self._open_folder(item),
                )
        else:
            self._label(
                listing,
                "Nenhum experimento carregado. Conecte o Drive nas configurações.",
                size=11, color=SECONDARY,
            ).pack(pady=30)

        section = self._side_section("Conexão")
        connection = f"Conectado como\n{self.drive.email}" if self.drive.email else "Google Drive desconectado"
        self._label(section, connection, color=PRIMARY if self.drive.email else SECONDARY,
                    anchor="w", justify="left", wraplength=285).pack(fill="x", padx=14, pady=(0, 12))
        self._button(section, "Abrir configurações", self._go_settings, SECONDARY).pack(fill="x", padx=14, pady=(0, 14))

    def _new_experiment(self):
        if self.processing_active:
            self._set_status("Conclua ou cancele o processamento antes de criar um experimento.")
            return
        if self.drive.service is None:
            self._go_settings()
            self._set_status("Conecte o Drive antes de criar um experimento.", error=True)
            return
        dialog = ttk.Toplevel(master=self)
        dialog.title("Novo experimento")
        dialog.geometry("440x445")
        dialog.resizable(False, False)
        dialog.transient(self)
        dialog.after(50, dialog.grab_set)
        fields = {}
        for label, key, initial in (
            ("Nome do experimento", "name", ""),
            ("Cultura", "culture", "Trigo"),
            ("Data de início (DD/MM/AAAA)", "date", datetime.now().strftime("%d/%m/%Y")),
            ("Descrição (opcional)", "description", ""),
        ):
            self._label(dialog, label, anchor="w").pack(fill="x", padx=24, pady=(14, 2))
            entry = ttk.Entry(dialog)
            entry.insert(0, initial)
            entry.pack(fill="x", padx=24)
            fields[key] = entry

        def create():
            name = fields["name"].get().strip()
            culture = fields["culture"].get().strip()
            description = fields["description"].get().strip()
            try:
                start_date = datetime.strptime(fields["date"].get().strip(), "%d/%m/%Y").strftime("%d/%m/%Y")
            except ValueError:
                messagebox.showerror("Data inválida", "Use DD/MM/AAAA.", parent=dialog)
                return
            if not name or not culture:
                messagebox.showerror("Dados incompletos", "Informe nome e cultura.", parent=dialog)
                return
            item_id = uuid.uuid4().hex
            folder = folder_name("E", item_id[:8], name)
            dialog.destroy()

            def work():
                root = self.drive.get_root(self.settings.root_folder_id)
                if not root.get("capabilities", {}).get("canAddChildren", False):
                    raise PermissionError("A conta conectada precisa de permissão para criar pastas na raiz SevSearch.")
                created = self.drive.create_folder(folder, root["id"])
                self.store.save_experiment(created["id"], name, culture, start_date, description)
                return CatalogItem(created["id"], folder, name, "experiment")

            def success(item):
                self.experiments.append(item)
                self.experiments.sort(key=lambda entry: entry.label.casefold())
                self._set_status(f"Experimento {name} criado no Drive.")
                self._open_folder(item)

            self._run_task("Criando experimento no Drive…", work, success)

        self._button(dialog, "Criar experimento", create).pack(fill="x", padx=24, pady=22)

    def _open_folder(self, item):
        if self.busy:
            self._set_status("Aguarde a tarefa atual terminar.")
            return
        self.page_mode = "home"
        self.path_stack.append(item)
        self.current_image = None
        self.preview_path = None
        self._load_current_folder()

    def _load_current_folder(self):
        if not self.path_stack:
            self._refresh_drive()
            return
        parent = self.path_stack[-1]
        grandparent_kind = self.path_stack[-2].kind if len(self.path_stack) > 1 else None
        folder_kinds = child_folder_kinds(parent.kind, grandparent_kind)

        def work():
            files = self.drive.list_children(parent.id)
            if parent.kind == "parcel":
                items = [item for file in files if (item := parse_image(file)) is not None]
            else:
                items = []
                for file in files:
                    if file.get("mimeType") != "application/vnd.google-apps.folder":
                        continue
                    for kind in folder_kinds:
                        item = parse_folder(file, kind)
                        if item is not None:
                            items.append(item)
                            break
            items.sort(key=lambda item: (
                0 if item.kind == "reading" else 1 if item.kind == "block" else 2,
                item.sequence, item.label.casefold(),
            ))
            return items

        def success(items):
            self.items = items
            self._set_status(f"{len(items)} item(ns) em {parent.label}.")
            self._render()

        self._run_task(f"Carregando {parent.label}…", work, success)

    def _navigate_to(self, index):
        if self.busy:
            self._set_status("Aguarde a tarefa atual terminar.")
            return
        if index < 0:
            self._go_home()
            return
        self.path_stack = self.path_stack[:index + 1]
        self.current_image = None
        self.preview_path = None
        self._load_current_folder()

    def _breadcrumbs(self):
        row = ttk.Frame(self.main_panel)
        row.pack(fill="x", padx=24, pady=(18, 0))
        self._button(row, "Experimentos", lambda: self._navigate_to(-1), SECONDARY,
                     width=110).pack(side="left", padx=(0, 4))
        for index, item in enumerate(self.path_stack):
            self._label(row, "›", color=SECONDARY).pack(side="left", padx=2)
            self._button(row, item.label[:20], lambda i=index: self._navigate_to(i),
                         SECONDARY, width=100).pack(side="left", padx=2)

    def _render_folder(self):
        current = self.path_stack[-1]
        self._breadcrumbs()
        if current.kind == "experiment":
            kinds = {item.kind for item in self.items}
            next_label = "Blocos" if kinds == {"block"} else (
                "Leituras e blocos" if "block" in kinds else "Leituras"
            )
        else:
            grandparent_kind = self.path_stack[-2].kind
            next_kind = child_folder_kinds(current.kind, grandparent_kind)[0]
            next_label = {"block": "Blocos", "reading": "Leituras", "parcel": "Parcelas"}[next_kind]
        self._heading(current.label, f"{next_label} disponíveis no Drive")
        listing = ScrolledFrame(self.main_panel, autohide=False)
        listing.pack(fill="both", expand=True, padx=20, pady=(0, 18))
        if not self.items:
            self._label(listing, f"Nenhum item em {next_label.lower()}.",
                        color=SECONDARY).pack(pady=26)
        for item in self.items:
            subtitle = {
                "block": f"Bloco {item.sequence:02d}",
                "reading": f"Leitura {item.sequence:02d}",
                "parcel": f"Parcela {item.sequence:02d}",
            }[item.kind]
            metrics = None
            if item.kind == "reading":
                subtitle = ""
                metrics = self._summary_for_item(item)
            elif item.kind in {"block", "parcel"}:
                metrics = self._summary_for_item(item)
            self._card(listing, item.label, subtitle,
                       lambda selected=item: self._open_folder(selected), metrics)
        self._render_context_sidebar()

    def _render_context_sidebar(self):
        section = self._side_section("Experimento")
        for item in self.path_stack:
            self._label(section, item.label, color=SECONDARY, anchor="w",
                        wraplength=280).pack(fill="x", padx=14, pady=3)
        if self.path_stack[-1].kind == "experiment":
            metadata = self.store.get_experiment(self.path_stack[0].id)
            if metadata:
                self._label(
                    section,
                    f"{metadata['culture']} • início {metadata['start_date']}",
                    color=PRIMARY, anchor="w",
                ).pack(fill="x", padx=14, pady=(8, 12))
        self._label(section, "", size=4).pack()

        reading = self._reading_item()
        if reading:
            mode = self.store.get_reading_mode(reading.id) or self.default_damage_mode
            reading_summary = self.store.get_reading_summary(
                reading.id, self.settings.confidence, mode,
                model_revision=self.settings.model_revision,
            )
            summary = self._side_section("Leitura")
            image_count = reading_summary["image_count"] if reading_summary else 0
            self._label(summary, f"{image_count} imagem(ns) processada(s)",
                        color=SECONDARY, anchor="w").pack(fill="x", padx=14, pady=(0, 6))
            if reading_summary:
                self._render_result_metrics(
                    summary, reading_summary["healthy_pct"],
                    reading_summary["severity_pct"], prefix="Média",
                )

        experiment = self.path_stack[0]
        section = self._side_section("Processamento")
        self._label(
            section,
            "Tipo de dano para leituras sem opção definida:",
            size=10, color=SECONDARY, anchor="w", wraplength=285,
        ).pack(fill="x", padx=14, pady=(0, 6))
        mode = self.store.get_reading_mode(self.path_stack[-1].id) if self.path_stack[-1].kind == "reading" else None
        selected = DAMAGE_MODES.get(mode or self.default_damage_mode)
        chooser = ttk.Combobox(section, values=list(DAMAGE_MODES.values()), state="readonly")
        chooser.set(selected)
        chooser.pack(fill="x", padx=14, pady=(0, 10))

        def selected_mode(value):
            if self.processing_active:
                chooser.set(selected)
                self._set_status("Altere o tipo de dano após concluir ou cancelar o processamento.")
                return
            key = next(key for key, label in DAMAGE_MODES.items() if label == value)
            self.default_damage_mode = key
            if self.path_stack[-1].kind == "reading":
                self.store.set_reading_mode(self.path_stack[-1].id, key)
                self._set_status("Tipo de dano desta leitura salvo localmente.")

        chooser.bind("<<ComboboxSelected>>", lambda _: selected_mode(chooser.get()))
        self._button(
            section, "Processar Imagens",
            lambda: self._process_experiment(experiment),
        ).pack(fill="x", padx=14, pady=(0, 14))

    def _reading_item(self):
        return next((item for item in self.path_stack if item.kind == "reading"), None)

    def _image_result(self, image):
        if self.store.is_image_ignored(image.id):
            return None
        row = self.store.get_result(image.id)
        if not row:
            return None
        reading = self._reading_item()
        damage_mode = (self.store.get_reading_mode(reading.id) if reading else None) or self.default_damage_mode
        if (row["processing_version"] != PROCESSING_VERSION
                or row["modified_time"] != image.modified_time
                or row["confidence"] != round(self.settings.confidence, 4)
                or row["model_revision"] != self.settings.model_revision
                or row["damage_mode"] != damage_mode):
            return None
        if not all(Path(row[key]).exists() for key in ("original_path", "overlay_path", "map_path")):
            return None
        return row

    def _render_parcel(self):
        current = self.path_stack[-1]
        self._breadcrumbs()
        self._heading(current.label, f"{len(self.items)} imagem(ns) nesta parcela")
        if self.items:
            strip = ttk.Frame(self.main_panel)
            strip.pack(fill="x", padx=16, pady=(0, 8))
            canvas = Canvas(strip, height=68, highlightthickness=0, background="white")
            scrollbar = ttk.Scrollbar(strip, orient="horizontal", command=canvas.xview)
            canvas.configure(xscrollcommand=scrollbar.set)
            canvas.pack(fill="x", expand=True)
            scrollbar.pack(fill="x")
            image_buttons = ttk.Frame(canvas)
            canvas.create_window((0, 0), window=image_buttons, anchor="nw")
            image_buttons.bind(
                "<Configure>",
                lambda _: canvas.configure(scrollregion=canvas.bbox("all")),
            )
            for index, image in enumerate(self.items):
                ignored = self.store.is_image_ignored(image.id)
                processed = not ignored and self._image_result(image) is not None
                state = "Desconsiderada" if ignored else "Processada" if processed else "Pendente"
                label = f"{index + 1:02d} · {image.label}\n{state}"
                image_card = ttk.Frame(image_buttons, padding=(3, 2))
                image_card.pack(side="left", padx=2, pady=2)
                self._button(
                    image_card, label, lambda item=image: self._select_image(item),
                    SECONDARY, width=165, height=60,
                ).pack(fill="x")
        viewer = ttk.Frame(self.main_panel, borderwidth=1, relief="solid")
        viewer.pack(fill="both", expand=True, padx=24, pady=(0, 20))
        self._create_preview_canvas(viewer)
        if self.current_image:
            self._update_preview()
        self._render_image_sidebar()

    def _select_image(self, item):
        if self.busy:
            self._set_status("Aguarde a tarefa atual terminar.")
            return
        self.current_image = item
        self.preview_path = None
        ignored = self.store.is_image_ignored(item.id)
        result = None if ignored else self._image_result(item)
        self.preview_mode = (
            "source" if ignored or result is None else "original"
        )
        self._reset_preview_view()
        self._render_image_sidebar()
        self._update_preview()

        # Processed previews are local, so selection should not wait on Drive.
        if result is not None:
            self._set_status(f"Imagem {item.label} carregada.")
            return

        def work():
            return self.drive.download_image(item.id, item.modified_time, item.name)

        def success(path):
            if self.current_image and self.current_image.id == item.id:
                self.preview_path = path
                self._update_preview()
                self._set_status(f"Imagem {item.label} carregada.")

        self._run_task("Baixando imagem do Drive…", work, success)

    def _update_preview(self):
        canvas = self.preview_canvas
        if not canvas or not canvas.winfo_exists():
            return
        if self.page_mode == "unit":
            item = self.unit_images[self.unit_index] if self.unit_images else None
            result = item.get("result") if item else None
            image_path = result.get(f"{self.preview_mode}_path") if result else item.get("path") if item else None
        else:
            if not self.current_image:
                return
            result = self._image_result(self.current_image)
            if result and self.preview_mode == "source":
                source_path = result.get("source_path")
                image_path = (
                    source_path
                    if source_path and Path(source_path).is_file()
                    else self.preview_path
                )
            elif result:
                image_path = result.get(f"{self.preview_mode}_path")
            else:
                image_path = self.preview_path
        if not image_path or not Path(image_path).exists():
            self._show_preview_message("Carregando imagem…" if image_path else "Selecione uma imagem para visualizar.")
            return
        try:
            if str(image_path) != self.preview_source_path:
                with Image.open(image_path) as image:
                    if self.preview_mode == "source":
                        self.preview_source_image = ImageOps.exif_transpose(image).convert("RGB")
                    else:
                        # Keep processed previews transparent until the visible crop is
                        # drawn; compositing the full-resolution image wastes time and RAM.
                        self.preview_source_image = image.convert("RGBA")
                self.preview_source_path = str(image_path)
            self._draw_preview_image()
        except (OSError, ValueError) as exc:
            self._show_preview_message(f"Não foi possível abrir a imagem: {exc}")

    def _resize_preview(self, _):
        if getattr(self, "_resize_job", None):
            self.after_cancel(self._resize_job)
        self._resize_job = self.after(120, self._draw_preview_image)

    def _create_preview_canvas(self, parent):
        self._label(
            parent, "Roda do mouse: zoom  •  Clique e arraste: mover a imagem",
            size=9, color=SECONDARY, anchor="w",
        ).pack(fill="x", padx=10, pady=(8, 0))
        self.preview_canvas = Canvas(
            parent, background="white", highlightthickness=0,
            cursor="hand2",
        )
        self.preview_canvas.pack(fill="both", expand=True, padx=10, pady=10)
        self.preview_canvas.bind("<Configure>", self._resize_preview)
        self.preview_canvas.bind("<MouseWheel>", self._zoom_preview)
        self.preview_canvas.bind("<Button-4>", lambda event: self._zoom_preview_linux(event, 1))
        self.preview_canvas.bind("<Button-5>", lambda event: self._zoom_preview_linux(event, -1))
        self.preview_canvas.bind("<ButtonPress-1>", self._start_preview_pan)
        self.preview_canvas.bind("<B1-Motion>", self._drag_preview)

    def _show_preview_message(self, message):
        if not self.preview_canvas or not self.preview_canvas.winfo_exists():
            return
        self.preview_canvas.delete("all")
        self.preview_canvas.create_text(
            max(self.preview_canvas.winfo_width(), 1) / 2,
            max(self.preview_canvas.winfo_height(), 1) / 2,
            text=message, fill="#59636e", width=560,
        )

    def _draw_preview_image(self):
        canvas = self.preview_canvas
        image = self.preview_source_image
        if not canvas or not canvas.winfo_exists() or image is None:
            return
        width, height = canvas.winfo_width(), canvas.winfo_height()
        if width < 10 or height < 10:
            return
        self.preview_fit_scale = min(
            (width - 28) / image.width,
            (height - 28) / image.height,
        )
        scale = max(0.01, self.preview_fit_scale * self.preview_zoom)
        center_x = width / 2 + self.preview_pan_x
        center_y = height / 2 + self.preview_pan_y
        rendered_width = image.width * scale
        rendered_height = image.height * scale
        min_x, max_x = (
            (rendered_width / 2 + 24, width - rendered_width / 2 - 24)
            if rendered_width <= width - 48
            else (24 - rendered_width / 2, width - 24 + rendered_width / 2)
        )
        min_y, max_y = (
            (rendered_height / 2 + 24, height - rendered_height / 2 - 24)
            if rendered_height <= height - 48
            else (24 - rendered_height / 2, height - 24 + rendered_height / 2)
        )
        center_x = min(max(center_x, min_x), max_x)
        center_y = min(max(center_y, min_y), max_y)
        self.preview_pan_x = center_x - width / 2
        self.preview_pan_y = center_y - height / 2
        left = max(0, int((0 - center_x) / scale + image.width / 2))
        top = max(0, int((0 - center_y) / scale + image.height / 2))
        right = min(image.width, int((width - center_x) / scale + image.width / 2) + 1)
        bottom = min(image.height, int((height - center_y) / scale + image.height / 2) + 1)
        if right <= left or bottom <= top:
            canvas.delete("all")
            return
        crop = image.crop((left, top, right, bottom))
        if crop.mode == "RGBA":
            visible = Image.new("RGB", crop.size, "white")
            visible.paste(crop, (0, 0), crop.getchannel("A"))
            crop = visible
        size = (max(1, round(crop.width * scale)), max(1, round(crop.height * scale)))
        preview = crop.resize(size, Image.Resampling.LANCZOS)
        self.preview_photo = ImageTk.PhotoImage(preview, master=self)
        canvas.delete("all")
        canvas.create_image(
            center_x + (left - image.width / 2) * scale,
            center_y + (top - image.height / 2) * scale,
            image=self.preview_photo, anchor="nw",
        )

    def _zoom_preview(self, event):
        if event.delta == 0:
            return "break"
        factor = 1.12 ** (event.delta / 120)
        self._apply_preview_zoom(event.x, event.y, factor)
        return "break"

    def _zoom_preview_linux(self, event, direction):
        self._apply_preview_zoom(event.x, event.y, 1.12 ** direction)
        return "break"

    def _apply_preview_zoom(self, x, y, factor):
        if self.preview_source_image is None:
            return
        canvas = self.preview_canvas
        if not canvas or not canvas.winfo_exists():
            return
        old_zoom = self.preview_zoom
        new_zoom = min(8.0, max(0.25, old_zoom * factor))
        factor = new_zoom / old_zoom
        self.preview_zoom = new_zoom
        center_x = canvas.winfo_width() / 2
        center_y = canvas.winfo_height() / 2
        self.preview_pan_x = (x - center_x) - (x - center_x - self.preview_pan_x) * factor
        self.preview_pan_y = (y - center_y) - (y - center_y - self.preview_pan_y) * factor
        self._draw_preview_image()

    def _start_preview_pan(self, event):
        self.preview_drag_origin = (event.x, event.y, self.preview_pan_x, self.preview_pan_y)

    def _drag_preview(self, event):
        if self.preview_drag_origin is None:
            return
        start_x, start_y, pan_x, pan_y = self.preview_drag_origin
        self.preview_pan_x = pan_x + event.x - start_x
        self.preview_pan_y = pan_y + event.y - start_y
        self._draw_preview_image()

    def _reset_preview_view(self):
        self.preview_zoom = 1.0
        self.preview_pan_x = 0
        self.preview_pan_y = 0
        self.preview_source_image = None
        self.preview_source_path = None

    def _render_result_metrics(self, parent, healthy, severity, prefix=""):
        section = (
            self._side_section("Resultados" if not prefix else "Resumo da leitura")
            if parent is self.sidebar else parent
        )
        cards = ttk.Frame(section)
        cards.pack(fill="x", padx=6, pady=(0, 8))
        value_labels = []
        for column, label, value, style in (
            (0, "Área sadia", healthy, "success"),
            (1, "Severidade", severity, "danger"),
        ):
            card = ttk.Frame(cards, padding=(8, 9), bootstyle="light")
            card.grid(row=0, column=column, sticky="nsew", padx=3)
            value_label = self._label(card, f"{value:.2f}%", size=16, weight="bold",
                                      anchor="center", bootstyle=style)
            value_label.pack(fill="x")
            value_labels.append(value_label)
            caption = f"{label} média" if prefix else label
            self._label(card, caption, size=9,
                        color=SECONDARY, anchor="center").pack(fill="x", pady=(3, 0))
        cards.grid_columnconfigure(0, weight=1)
        cards.grid_columnconfigure(1, weight=1)
        return value_labels

    def _render_image_sidebar(self):
        for child in self.sidebar.winfo_children():
            child.destroy()
        section = self._side_section("Imagem")
        image = self.current_image
        self._label(section, image.label if image else "Selecione uma imagem",
                    wraplength=260, anchor="w").pack(fill="x", padx=4, pady=(0, 10))
        if not image:
            return
        ignored = self.store.is_image_ignored(image.id)
        result = self._image_result(image)
        if ignored:
            self._label(
                section,
                "Processamento desconsiderado. A fotografia permanece no Drive e não entra nas médias.",
                color=SECONDARY, anchor="w", justify="left", wraplength=260,
            ).pack(fill="x", padx=14, pady=(0, 8))
        elif result:
            self._render_result_metrics(
                self.sidebar, result["healthy_pct"], result["severity_pct"],
            )
        else:
            self._label(section, "Aguardando processamento", color=SECONDARY,
                        anchor="w").pack(fill="x", padx=14, pady=(0, 8))
        modes = self._side_section("Visualização")
        self.preview_mode_buttons = {}
        for label, mode in (
            ("Foto enviada", "source"),
            ("Original", "original"),
            ("Sobreposição", "overlay"),
            ("Mapa", "map"),
        ):
            if result or mode == "source":
                button = self._button(
                    modes, label, lambda value=mode: self._set_preview_mode(value),
                    SECONDARY if mode != self.preview_mode else PRIMARY,
                )
                button.pack(fill="x", padx=14, pady=3)
                self.preview_mode_buttons[mode] = button
        self._label(modes, "", size=4).pack()
        actions = self._side_section("Ações")
        self._button(actions, "Substituir imagem no Drive", self._replace_image, SECONDARY).pack(
            fill="x", padx=14, pady=(0, 6)
        )
        self._button(
            actions,
            "Reconsiderar processamento" if ignored else "Desconsiderar processamento",
            self._toggle_image_ignored,
            SECONDARY if ignored else DANGER,
        ).pack(fill="x", padx=14, pady=(0, 6))
        self._button(
            actions, "Salvar imagens processadas", self._export_processed_image, SECONDARY,
            state="normal" if result else "disabled",
        ).pack(fill="x", padx=14, pady=(0, 6))
        self._button(actions, "Apagar imagem do Drive", self._delete_image, DANGER).pack(
            fill="x", padx=14, pady=(0, 14)
        )

    def _set_preview_mode(self, mode):
        self.preview_mode = mode
        for name, button in self.preview_mode_buttons.items():
            button.configure(bootstyle=PRIMARY if name == mode else f"{SECONDARY} outline")
        if mode == "source" and self.page_mode != "unit" and self.current_image:
            result = self._image_result(self.current_image)
            source_path = result.get("source_path") if result else None
            if (result and (not source_path or not Path(source_path).is_file())
                    and not self.preview_path):
                item = self.current_image
                self._show_preview_message("Carregando foto enviada…")

                def work():
                    return self.drive.download_image(item.id, item.modified_time, item.name)

                def success(path):
                    if self.current_image and self.current_image.id == item.id:
                        self.preview_path = path
                        self._update_preview()

                self._run_task("Baixando foto enviada…", work, success)
                return
        self._update_preview()

    def _replace_image(self):
        if self.processing_active:
            self._set_status("Conclua ou cancele o processamento antes de substituir imagens.")
            return
        if not self.current_image:
            return
        selected = filedialog.askopenfilename(
            parent=self,
            title="Substituir imagem",
            filetypes=[("Imagens JPEG", "*.jpg *.jpeg")],
        )
        if not selected:
            return
        image = self.current_image
        if not messagebox.askyesno(
            "Substituir imagem",
            f"Substituir {image.label} no Drive? O resultado anterior ficará pendente.",
            parent=self,
        ):
            return

        def work():
            self.drive.replace_image(image.id, selected)
            self.store.reconsider_image(image.id)
            self.store.delete_result(image.id)
            return self.drive.list_children(self.path_stack[-1].id)

        def success(files):
            self.items = [item for file in files if (item := parse_image(file)) is not None]
            self.items.sort(key=lambda item: item.label.casefold())
            self.current_image = next((item for item in self.items if item.id == image.id), None)
            self.preview_path = None
            self.preview_mode = "source"
            self._render()
            if self.current_image:
                self._select_image(self.current_image)
            self._set_status("Imagem substituída. Ela será processada novamente na próxima execução.")

        self._run_task("Substituindo imagem no Drive…", work, success)

    def _delete_image(self):
        if self.processing_active:
            self._set_status("Conclua ou cancele o processamento antes de apagar imagens.")
            return
        if not self.current_image:
            return
        image = self.current_image
        if not messagebox.askyesno(
            "Apagar imagem",
            f"Apagar definitivamente {image.label} do Drive?",
            parent=self,
        ):
            return

        def work():
            self.drive.delete_image(image.id)
            self.store.delete_result(image.id)
            self.store.reconsider_image(image.id)

        def success(_):
            self.items = [item for item in self.items if item.id != image.id]
            self.current_image = None
            self.preview_path = None
            self._render()
            self._set_status("Imagem apagada do Drive.")

        self._run_task("Apagando imagem do Drive…", work, success)

    def _toggle_image_ignored(self):
        if self.processing_active:
            self._set_status("Conclua ou cancele o processamento antes de alterar esta imagem.")
            return
        if self.busy:
            self._set_status("Aguarde a tarefa atual terminar.")
            return
        if not self.current_image:
            return
        image = self.current_image
        ignored = self.store.is_image_ignored(image.id)
        if ignored:
            confirmed = messagebox.askyesno(
                "Reconsiderar processamento",
                f"Recolocar {image.label} na fila de processamento?",
                parent=self,
            )
        else:
            confirmed = messagebox.askyesno(
                "Desconsiderar processamento",
                f"Desconsiderar o processamento de {image.label}?\n\n"
                "O resultado local será removido e a imagem deixará de entrar nas médias e "
                "nos próximos processamentos. A fotografia permanecerá no Drive.",
                parent=self,
            )
        if not confirmed:
            return
        experiment = self.path_stack[0]
        reading = self._reading_item()

        def work():
            if ignored:
                self.store.reconsider_image(image.id)
                return self.preview_path
            else:
                self.store.ignore_image(
                    image.id, experiment.id, reading.id if reading else "",
                )
                return self.drive.download_image(image.id, image.modified_time, image.name)

        def success(source_path):
            self.preview_path = source_path
            self.preview_mode = "source"
            self._reset_preview_view()
            self._render()
            self._set_status(
                f"{image.label} voltou à fila de processamento."
                if ignored else
                f"{image.label} foi desconsiderada e removida das médias."
            )

        self._run_task(
            "Reconsiderando imagem…" if ignored else "Desconsiderando processamento…",
            work, success,
        )

    def _export_processed_image(self):
        if self.busy:
            self._set_status("Aguarde a tarefa atual terminar.")
            return
        if not self.current_image:
            return
        image = self.current_image
        result = self._image_result(image)
        if not result:
            self._set_status("Esta imagem ainda não possui um processamento válido.", error=True)
            return
        destination = filedialog.askdirectory(
            parent=self, title=f"Salvar imagens processadas de {image.label}",
        )
        if not destination:
            return
        experiment = self.path_stack[0]
        reading = self._reading_item()
        source_path = self.preview_path or result.get("source_path")

        def work():
            source = Path(source_path) if source_path else None
            if not source or not source.exists():
                source = self.drive.download_image(image.id, image.modified_time, image.name)
            return self.exporter.export(
                destination=destination,
                image_name=image.name,
                experiment_name=experiment.label,
                reading_date=reading.date if reading else result.get("reading_date", ""),
                modified_time=image.modified_time,
                source_path=source,
                result=result,
            )

        def success(output_dir):
            self._set_status(f"Imagens A4 salvas em {output_dir}.")
            messagebox.showinfo(
                "Exportação concluída",
                f"As três imagens A4 e os dados foram salvos em:\n{output_dir}",
                parent=self,
            )

        self._run_task("Gerando imagens A4…", work, success)

    def _process_experiment(self, experiment):
        if self.processing_active:
            self._show_processing_window()
            return
        if self.busy:
            self._set_status("Aguarde a tarefa atual terminar.")
            return
        if self.drive.service is None:
            self._go_settings()
            self._set_status("Conecte o Drive antes de processar.", error=True)
            return
        if self.progress_window and self.progress_window.winfo_exists():
            self.progress_window.destroy()

        self.processing_cancel = Event()
        self.progress_window = ProcessingWindow(
            self, experiment.label, self.processing_cancel.set,
        )
        self.processing_active = True
        self.progress_button.grid()
        self._set_status(f"Verificando imagens de {experiment.label}…")
        confidence = self.settings.confidence
        model_revision = self.settings.model_revision
        default_mode = self.default_damage_mode

        def report(event, payload):
            self.ui_events.put(
                lambda kind=event, data=payload: self._update_processing_window(kind, data)
            )

        def work():
            drive = self.drive.fork()
            job = ProcessingJob(
                drive, self.store, self.processor, experiment, confidence,
                default_mode, model_revision, self.processing_cancel, report,
            )
            return job.run()

        future = self.processing_executor.submit(work)

        def finished(done):
            def apply():
                self.processing_active = False
                self.progress_button.grid_remove()
                try:
                    summary = done.result()
                except Exception as exc:
                    self._set_status(f"Erro no processamento: {exc}", error=True)
                    if self.progress_window and self.progress_window.winfo_exists():
                        self.progress_window.fail(exc)
                    return
                if self.progress_window and self.progress_window.winfo_exists():
                    self.progress_window.finish(summary)
                if summary.cancelled:
                    self._set_status(
                        f"Processamento cancelado: {summary.newly_processed} nova(s), "
                        f"{summary.pending} pendente(s)."
                    )
                else:
                    self._set_status(
                        f"Processamento concluído: {summary.newly_processed} nova(s), "
                        f"{summary.already_processed} já processada(s), "
                        f"{summary.removed} removida(s) do banco local."
                    )
                if self.page_mode == "home" and self.path_stack:
                    self._render()

            self.ui_events.put(apply)

        future.add_done_callback(finished)

    def _show_processing_window(self):
        if self.progress_window and self.progress_window.winfo_exists():
            self.progress_window.show()

    def _update_processing_window(self, event, payload):
        if not self.progress_window or not self.progress_window.winfo_exists():
            return
        if event in {"scan", "current"}:
            if not self.processing_cancel.is_set():
                self.progress_window.set_message(payload["message"])
        elif event == "inventory":
            self.progress_window.set_inventory(
                payload["readings"], payload["total"], payload["processed"],
            )
        elif event == "progress":
            self.progress_window.set_progress(
                payload["reading_id"], payload["reading_processed"],
                payload["reading_pending"], payload["processed"],
                payload["total"], payload["newly_processed"],
            )

    def _start_unit_test(self):
        if self.processing_active:
            self._set_status("Conclua ou cancele o processamento antes de iniciar um teste unitário.")
            return
        dialog = ttk.Toplevel(master=self)
        dialog.title("Teste unitário")
        dialog.geometry("460x250")
        dialog.resizable(False, False)
        dialog.transient(self)
        dialog.after(50, dialog.grab_set)
        self._label(dialog, "Tipo de dano", size=12, weight="bold",
                    anchor="w").pack(fill="x", padx=22, pady=(22, 10))
        chooser = ttk.Combobox(dialog, values=list(DAMAGE_MODES.values()), state="readonly")
        chooser.set(DAMAGE_MODES[DEFAULT_DAMAGE_MODE])
        chooser.pack(fill="x", padx=22)
        self._label(
            dialog, "Selecione uma ou mais imagens do computador. O teste não altera o Drive.",
            color=SECONDARY, wraplength=405, justify="left",
        ).pack(fill="x", padx=22, pady=14)

        def choose():
            files = filedialog.askopenfilenames(
                parent=dialog, title="Imagens do teste",
                filetypes=[("Imagens", "*.jpg *.jpeg *.png *.webp *.bmp")],
            )
            valid = [Path(path) for path in files if Path(path).suffix.lower() in IMAGE_SUFFIXES]
            if not valid:
                return
            mode = next(key for key, label in DAMAGE_MODES.items() if label == chooser.get())
            confidence = self.settings.confidence
            model_revision = self.settings.model_revision
            dialog.destroy()

            def work():
                results = []
                for index, path in enumerate(valid, start=1):
                    self.ui_events.put(lambda n=index, total=len(valid):
                                       self._set_status(f"Teste unitário: {n} de {total} imagens…"))
                    result = self.processor.process(
                        path, f"test_{uuid.uuid4().hex}", confidence, mode,
                        model_revision=model_revision,
                    )
                    results.append({"path": path, "result": result, "name": path.name})
                return results

            def success(results):
                self.unit_images = results
                self.unit_index = 0
                self.preview_mode = "map"
                self._reset_preview_view()
                self.page_mode = "unit"
                self._set_status(f"Teste unitário concluído: {len(results)} imagem(ns).")
                self._render()

            self._run_task("Processando teste unitário…", work, success)

        self._button(dialog, "Selecionar e processar imagens", choose).pack(
            fill="x", padx=22, pady=(4, 16)
        )

    def _render_unit(self):
        self._heading("Teste unitário", "Resultado temporário das imagens selecionadas")
        if not self.unit_images:
            return
        row = ttk.Frame(self.main_panel)
        row.pack(fill="x", padx=24, pady=(0, 8))
        self._button(row, "◀ Anterior", lambda: self._step_unit(-1), SECONDARY).pack(side="left")
        item = self.unit_images[self.unit_index]
        self.unit_image_label = self._label(
            row, f"{self.unit_index + 1} de {len(self.unit_images)} • {item['name']}",
            color=SECONDARY,
        )
        self.unit_image_label.pack(side="left", padx=16)
        self._button(row, "Próxima ▶", lambda: self._step_unit(1), SECONDARY).pack(side="right")
        viewer = ttk.Frame(self.main_panel, borderwidth=1, relief="solid")
        viewer.pack(fill="both", expand=True, padx=24, pady=(0, 20))
        self._create_preview_canvas(viewer)
        self._update_preview()
        result = item["result"]
        average_healthy = sum(entry["result"]["healthy_pct"] for entry in self.unit_images) / len(self.unit_images)
        average_severity = sum(entry["result"]["severity_pct"] for entry in self.unit_images) / len(self.unit_images)
        self.unit_metric_labels = self._render_result_metrics(
            self.sidebar, result["healthy_pct"], result["severity_pct"],
        )
        section = self._side_section("Médias do teste")
        healthy_average = self._label(section, f"Média sadia: {average_healthy:.2f}%",
                                      color=PRIMARY, anchor="w")
        healthy_average.pack(fill="x", padx=14)
        severity_average = self._label(section, f"Média severidade: {average_severity:.2f}%",
                                       anchor="w")
        severity_average.pack(fill="x", padx=14, pady=(0, 14))
        modes = self._side_section("Visualização")
        self.preview_mode_buttons = {}
        for label, mode in (("Original", "original"), ("Sobreposição", "overlay"), ("Mapa", "map")):
            button = self._button(
                modes, label, lambda value=mode: self._set_preview_mode(value),
                PRIMARY if mode == self.preview_mode else SECONDARY,
            )
            button.pack(fill="x", padx=14, pady=3)
            self.preview_mode_buttons[mode] = button
        self._label(modes, "", size=4).pack()
        self._button(self.sidebar, "Voltar aos experimentos", self._go_home,
                     SECONDARY).pack(fill="x", padx=16, pady=18)

    def _step_unit(self, step):
        self.unit_index = (self.unit_index + step) % len(self.unit_images)
        self._reset_preview_view()
        item = self.unit_images[self.unit_index]
        result = item["result"]
        self.unit_image_label.configure(
            text=f"{self.unit_index + 1} de {len(self.unit_images)} • {item['name']}"
        )
        for label, key in zip(self.unit_metric_labels, ("healthy_pct", "severity_pct")):
            label.configure(text=f"{result[key]:.2f}%")
        self._update_preview()

    def _render_settings(self):
        self._heading("Configurações", "Conexão com o Drive e sensibilidade da segmentação")
        body = ScrolledFrame(self.main_panel, autohide=False)
        body.pack(fill="both", expand=True, padx=24, pady=(0, 20))

        self._label(body, "Google Drive", size=19, weight="bold", anchor="w").pack(fill="x", pady=(8, 4))
        self._label(
            body, "Escolha o JSON de um cliente OAuth do tipo Aplicativo para computador, "
                  "criado no mesmo projeto Google do app de campo.",
            color=SECONDARY, anchor="w", wraplength=650, justify="left",
        ).pack(fill="x", pady=(0, 12))
        self._label(body, "Credenciais OAuth (JSON)", anchor="w").pack(fill="x")
        credentials_entry = ttk.Entry(body)
        credentials_entry.insert(0, self.settings.credentials_path)
        credentials_entry.pack(fill="x", pady=(4, 8))

        def browse():
            path = filedialog.askopenfilename(parent=self, title="Credenciais OAuth Desktop",
                                              filetypes=[("JSON", "*.json")])
            if path:
                credentials_entry.delete(0, "end")
                credentials_entry.insert(0, path)

        self._button(body, "Escolher arquivo JSON", browse, SECONDARY).pack(anchor="w", pady=(0, 16))
        self._label(body, "ID da pasta SevSearch no Drive", anchor="w").pack(fill="x")
        root_entry = ttk.Entry(body)
        root_entry.insert(0, self.settings.root_folder_id)
        root_entry.pack(fill="x", pady=(4, 12))
        self._label(
            body, "Use a pasta que recebe as fotos do celular. A conta conectada precisa ter permissão de edição.",
            color=SECONDARY, anchor="w", wraplength=650, justify="left",
        ).pack(fill="x", pady=(0, 16))

        self._label(body, "Segmentação da folha", size=19, weight="bold",
                    anchor="w").pack(fill="x", pady=(12, 4))
        self._label(body, "Modelo de segmentação", anchor="w").pack(fill="x", pady=(4, 0))
        model_labels = {
            "rev1": "Rev1 · ONNX (anterior)",
            "rev2": "Rev2 · YOLO (padrão)",
        }
        model_choice = ttk.Combobox(
            body, values=list(model_labels.values()), state="readonly",
        )
        selected_revision = self.settings.model_revision or DEFAULT_MODEL_REVISION
        model_choice.set(model_labels.get(selected_revision, model_labels[DEFAULT_MODEL_REVISION]))
        model_choice.pack(fill="x", pady=(4, 8))
        self._label(
            body, "A máscara da folha alimenta a mesma classificação de área sadia e severidade. "
                  "A sensibilidade continua configurável de 0,05 a 0,95.",
            color=SECONDARY, anchor="w", wraplength=650, justify="left",
        ).pack(fill="x", pady=(0, 8))
        confidence_value = StringVar(value=f"Sensibilidade atual: {self.settings.confidence:.2f}")
        slider = ttk.Scale(
            body, from_=0.05, to=0.95,
            command=lambda value: confidence_value.set(
                f"Sensibilidade atual: {round(float(value) * 20) / 20:.2f}"
            ),
        )
        slider.set(self.settings.confidence)
        slider.pack(fill="x", pady=8)
        self._label(body, "", size=1).pack()
        ttk.Label(body, textvariable=confidence_value).pack(anchor="w", pady=(0, 14))

        def save():
            if self.processing_active:
                self._set_status("Altere as configurações após concluir ou cancelar o processamento.")
                return False
            self.settings.confidence = max(0.05, min(0.95, round(slider.get() * 20) / 20))
            selected_label = model_choice.get()
            self.settings.model_revision = next(
                revision for revision, label in model_labels.items() if label == selected_label
            )
            self.settings.root_folder_id = normalize_folder_id(root_entry.get()) or ROOT_FOLDER_ID
            self.settings.credentials_path = credentials_entry.get().strip()
            self.settings.save()
            self._set_status("Configurações salvas em data/settings.json.")
            return True

        def connect():
            if save():
                self._connect_drive()

        controls = ttk.Frame(body)
        controls.pack(fill="x", pady=(0, 18))
        self._button(controls, "Salvar configurações", save).pack(side="left", padx=(0, 8))
        self._button(controls, "Restaurar sensibilidade", lambda: self._reset_confidence(slider, confidence_value),
                     SECONDARY).pack(side="left")

        section = self._side_section("Google Drive")
        self._label(section, f"Conectado: {self.drive.email}" if self.drive.email else "Desconectado",
                    color=PRIMARY if self.drive.email else SECONDARY,
                    anchor="w", wraplength=285).pack(fill="x", padx=14, pady=(0, 10))
        self._button(section, "Conectar Google Drive", connect).pack(fill="x", padx=14, pady=(0, 8))

        def disconnect():
            if self.processing_active:
                self._set_status("Conclua ou cancele o processamento antes de desconectar o Drive.")
                return
            self.drive.disconnect()
            self.experiments = []
            self._set_status("Google Drive desconectado.")
            self._render()

        self._button(section, "Desconectar", disconnect, SECONDARY).pack(fill="x", padx=14, pady=(0, 14))
        section = self._side_section("Sensibilidade")
        self._label(
            section,
            "Mesma regra do Attunet Mobile: 0,05 a 0,95 em passos de 0,05. Padrão 0,60. "
            "O tipo de dano é escolhido em cada leitura ou teste unitário.",
            color=SECONDARY, anchor="w", wraplength=285, justify="left",
        ).pack(fill="x", padx=14, pady=(0, 14))

    def _reset_confidence(self, slider, label):
        if self.processing_active:
            self._set_status("Altere a sensibilidade após concluir ou cancelar o processamento.")
            return
        slider.set(0.6)
        label.set("Sensibilidade atual: 0.60")
        self.settings.confidence = 0.6
        self.settings.save()
        self._set_status("Sensibilidade padrão restaurada e salva em JSON.")

    def _close(self):
        self.closing = True
        self.processing_cancel.set()
        self.executor.shutdown(wait=False, cancel_futures=True)
        self.processing_executor.shutdown(wait=False, cancel_futures=True)
        self.destroy()
