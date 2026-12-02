from backgroundrgb.core.indices import compute_all_indices
from backgroundrgb.core.segmentation import adjust_segmentation


class ProcessingMixin:
    def process(self):
        # com um lote carregado processa todas as imagens; sem lote, só a imagem aberta
        if self.batch_mode_var.get() and self.batch_images:
            self.process_all_batch_images()
        else:
            self.generate_indices()

    def generate_indices(self):
        if self.img_original is None:
            return
        if not self.directed_engine.is_ready():
            self._update_directed_status()
            return
        if self.indices is None:
            self.indices = compute_all_indices(self.img_original)
        self.update_realtime()

    def update_realtime(self, *_):
        if self.img_original is None or self.indices is None or not self.directed_engine.is_ready():
            return
        sens_planta, bias_palha = self._current_slider_values()
        self.base_seg_map = adjust_segmentation(
            self.img_original,
            self.indices,
            sens_planta=sens_planta,
            bias_palha=bias_palha,
            limpeza=self.slider_limpeza.get()
        )
        self._recompute_active_segmentation()
        self.change_view_mode()
        self.update_metrics_display()

    def _clear_classification(self):
        self.indices = None
        self.base_seg_map = None
        self.seg_map = None
        self._reset_metric_vars()
        if self.img_original is not None:
            self.canvas_view.display_array(self.img_original)

    def _recompute_active_segmentation(self):
        if self.base_seg_map is None or not self.directed_engine.is_ready():
            self.seg_map = None
            return
        _, bias_palha = self._current_slider_values()
        self.seg_map = self.directed_engine.apply(self.img_original, self.base_seg_map, bias_palha=bias_palha)
