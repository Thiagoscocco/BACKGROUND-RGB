from tkinter import messagebox

from backgroundrgb.core.rendering import create_color_map, create_overlay

VIEW_MODES = ("Overlay", "Original", "Mapa", "Comparar")


class ViewMixin:
    def _on_invert_toggle(self):
        if self.invert_class_var.get() and not messagebox.askyesno(
            "Inverter classificação solo/palha",
            "Este modo inverte as porcentagens e as cores de solo e palha na exibição dos resultados.\n\n"
            "Recomendado apenas em situações em que o solo está mais claro/brilhante que a palha,\n"
            "o que pode confundir a leitura visual.\n\n"
            "A inversão NÃO altera o processamento interno dos pixels, apenas os valores e cores mostrados.\n\n"
            "Deseja ativar mesmo assim?"
        ):
            self.invert_class_var.set(False)
            return
        self.update_metrics_display()
        self._update_batch_mean_display()
        self.change_view_mode()

    def set_view_mode(self, mode):
        if mode in VIEW_MODES:
            self.view_mode.set(mode)
            self.change_view_mode()

    def _overlay_image(self, seg_for_display, invert):
        alpha = self.overlay_opacity_var.get() / 100
        return create_overlay(self.img_original, seg_for_display, invert=invert, alpha=alpha)

    def change_view_mode(self, _event=None):
        self._sync_view_bar()
        self._show_compare_view(self.view_mode.get() == "Comparar")
        if self.img_original is None or self.seg_map is None:
            return
        mode = self.view_mode.get()
        seg_for_display = self._get_display_seg_map()
        invert = self.invert_class_var.get()
        if mode == "Original":
            self.canvas_view.display_image(self.img_original)
        elif mode == "Overlay":
            self.canvas_view.display_array(self._overlay_image(seg_for_display, invert))
        elif mode == "Mapa":
            self.canvas_view.display_array(create_color_map(seg_for_display, invert=invert))
        elif mode == "Comparar":
            if self.compare_with_var.get() == "Sobreposição":
                self.compare_view.set_image(self._overlay_image(seg_for_display, invert))
            else:
                self.compare_view.set_image(create_color_map(seg_for_display, invert=invert))
            self.canvas_view.display_array(self.img_original)

    def _show_compare_view(self, show):
        view = self.compare_view
        if show == bool(view.winfo_manager()):
            return
        area = view.master
        if show:
            area.columnconfigure(0, weight=1, uniform="compare")
            area.columnconfigure(1, weight=1, uniform="compare")
            # o espaço entre as duas imagens é dividido igualmente para manterem o mesmo tamanho
            self.canvas_view.grid_configure(padx=(0, 3))
            view.grid(row=0, column=1, sticky="nsew", padx=(3, 0))
            for label in self.compare_labels:
                label.place(x=10, y=8)
        else:
            view.grid_remove()
            view.set_image(None)
            self.canvas_view.grid_configure(padx=0)
            area.columnconfigure(0, weight=1, uniform="")
            area.columnconfigure(1, weight=0, uniform="")
            for label in self.compare_labels:
                label.place_forget()

    def _export_view_mode(self):
        # no modo Comparar os arquivos usam a imagem mostrada à direita
        mode = self.view_mode.get()
        if mode == "Comparar":
            return "Overlay" if self.compare_with_var.get() == "Sobreposição" else "Mapa"
        return mode
