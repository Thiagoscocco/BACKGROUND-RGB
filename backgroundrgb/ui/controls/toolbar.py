import tkinter as tk
from tkinter import ttk

from backgroundrgb.core.rendering import OVERLAY_ALPHA
from backgroundrgb.ui.controls.tools import TOOLS
from backgroundrgb.ui.widgets.tooltip import Tooltip

VIEW_LABELS = (("Original", "Original"), ("Overlay", "Sobreposição"), ("Mapa", "Mapa"), ("Comparar", "Comparar"))


class ToolbarMixin:
    def _tool_button(self, parent, icon, text=None, tooltip=None, style="Toolbutton", variant="normal", **kw):
        button = ttk.Button(parent, text=text or "", compound="left", style=style, takefocus=False, **kw)
        self.icons.attach(button, icon, variant=variant, fallback=tooltip)
        if tooltip:
            Tooltip(button, tooltip)
        return button

    @staticmethod
    def _toolbar_separator(parent):
        ttk.Separator(parent, orient="vertical").pack(side="left", fill="y", padx=8, pady=4)

    def _build_toolbar(self, bar):
        self.btn_load_image = self._tool_button(bar, "image", "Imagem", "Abrir imagem (Ctrl+O)", command=self.upload_image)
        self.btn_load_batch = self._tool_button(
            bar, "folder", "Lote", "Abrir pasta de imagens (Ctrl+L)", command=self._on_load_batch_button
        )
        self.btn_load_drive_batch = self._tool_button(
            bar, "cloud", "Drive", "Carregar parcela do Google Drive (Ctrl+D)",
            command=self._on_load_drive_batch_button
        )
        for button in (self.btn_load_image, self.btn_load_batch, self.btn_load_drive_batch):
            button.pack(side="left", padx=1)
        self._toolbar_separator(bar)
        self.btn_process = self._tool_button(
            bar, "play", "Processar", "Processar a imagem ou o lote inteiro (Ctrl+Enter)",
            style="Accent.TButton", variant="accent", command=self.process, state="disabled"
        )
        self.btn_process.pack(side="left", padx=1)
        self.btn_save_processing = self._tool_button(
            bar, "save", "Salvar", "Salvar com as opções da aba Exportar (Ctrl+S)", command=self.open_export_options
        )
        self.btn_save_processing.pack(side="left", padx=1)
        self._toolbar_separator(bar)
        self.btn_undo = self._tool_button(bar, "undo", tooltip="Desfazer descarte (Ctrl+Z)", command=self.undo_discard)
        self.btn_redo = self._tool_button(bar, "redo", tooltip="Refazer descarte (Ctrl+Y)", command=self.redo_discard)
        self.btn_undo.pack(side="left")
        self.btn_redo.pack(side="left")

        # troca rápida de parcela (só aparece com parcelas do Drive carregadas)
        self.drive_parcel_frame = ttk.Frame(bar)
        self._toolbar_separator(self.drive_parcel_frame)
        self._tool_button(
            self.drive_parcel_frame, "prev", tooltip="Parcela anterior", command=lambda: self._step_drive_parcel(-1)
        ).pack(side="left")
        self.drive_parcel_var = tk.StringVar(value="")
        self.drive_parcel_combo = ttk.Combobox(
            self.drive_parcel_frame, textvariable=self.drive_parcel_var, state="readonly", width=22
        )
        self.drive_parcel_combo.pack(side="left", padx=2)
        self.drive_parcel_combo.bind("<<ComboboxSelected>>", self._on_drive_parcel_selected)
        self._tool_button(
            self.drive_parcel_frame, "next", tooltip="Próxima parcela", command=lambda: self._step_drive_parcel(1)
        ).pack(side="left")

    def _build_tool_rail(self, rail):
        for index, (tool, (icon, tooltip)) in enumerate(TOOLS.items()):
            if index == 1:
                ttk.Separator(rail).pack(fill="x", pady=6)
            button = ttk.Radiobutton(
                rail, value=tool, variable=self.tool_var, command=self._on_tool_change,
                style="Toggle.TButton", takefocus=False
            )
            self.icons.attach(button, icon, fallback=tooltip.split(" (")[0][:3])
            Tooltip(button, tooltip)
            button.pack(pady=2)

    def _build_view_bar(self, bar):
        modes = self.view_modes_frame = ttk.Frame(bar)
        modes.pack(side="left")
        for value, text in VIEW_LABELS:
            ttk.Radiobutton(
                modes, text=text, value=value, variable=self.view_mode, command=self.change_view_mode,
                style="Toggle.TButton", takefocus=False
            ).pack(side="left", padx=(0, 2))

        self.compare_options = ttk.Frame(bar)
        ttk.Label(self.compare_options, text="Comparar com", style="Hint.TLabel").pack(side="left", padx=(12, 6))
        compare_combo = ttk.Combobox(
            self.compare_options, textvariable=self.compare_with_var, values=("Mapa", "Sobreposição"),
            state="readonly", width=13
        )
        compare_combo.pack(side="left")
        compare_combo.bind("<<ComboboxSelected>>", lambda _e: self.change_view_mode())

        # opacidade da sobreposição: afeta só a visualização, não os arquivos salvos
        self.opacity_options = ttk.Frame(bar)
        ttk.Label(self.opacity_options, text="Opacidade", style="Hint.TLabel").pack(side="left", padx=(12, 6))
        self.opacity_label_var = tk.StringVar()
        ttk.Scale(
            self.opacity_options, from_=5, to=100, length=120, variable=self.overlay_opacity_var,
            command=lambda _v: self._on_opacity_change()
        ).pack(side="left")
        ttk.Label(self.opacity_options, textvariable=self.opacity_label_var, width=5, anchor="e").pack(side="left")
        self._tool_button(
            self.opacity_options, "reset", tooltip="Voltar ao padrão (35%)",
            command=lambda: self._on_opacity_change(OVERLAY_ALPHA * 100)
        ).pack(side="left", padx=(2, 0))

        self._tool_button(bar, "fit", tooltip="Ajustar à janela (Ctrl+0)", command=self.canvas_view.fit_to_window).pack(
            side="right"
        )
        self._tool_button(bar, "zoom_in", tooltip="Aumentar zoom (Ctrl++)", command=lambda: self.canvas_view.zoom_by(1.25)).pack(
            side="right"
        )
        self.zoom_label_var = tk.StringVar(value="")
        ttk.Label(bar, textvariable=self.zoom_label_var, width=6, anchor="center").pack(side="right")
        self._tool_button(bar, "zoom_out", tooltip="Diminuir zoom (Ctrl+-)", command=lambda: self.canvas_view.zoom_by(0.8)).pack(
            side="right"
        )
        self._on_opacity_change(self.overlay_opacity_var.get(), refresh=False)

    def _on_opacity_change(self, value=None, refresh=True):
        if value is not None:
            self.overlay_opacity_var.set(value)
        self.opacity_label_var.set(f"{round(self.overlay_opacity_var.get())}%")
        if refresh:
            self.change_view_mode()

    def _sync_view_bar(self):
        mode = self.view_mode.get()
        comparing = mode == "Comparar"
        if comparing:
            self.compare_options.pack(side="left", after=self.view_modes_frame)
        else:
            self.compare_options.pack_forget()
        overlay_visible = mode == "Overlay" or (comparing and self.compare_with_var.get() == "Sobreposição")
        if overlay_visible:
            self.opacity_options.pack(side="left")
        else:
            self.opacity_options.pack_forget()
