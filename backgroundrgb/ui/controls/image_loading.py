import os
from tkinter import filedialog, messagebox

from backgroundrgb.config import SUPPORTED_IMAGE_EXTENSIONS, SUPPORTED_IMAGE_FILETYPES
from backgroundrgb.storage.images import ensure_horizontal_orientation, read_image, reduce_to_reference


class ImageLoadingMixin:
    def _prepare_image(self, img):
        if self.reduce_quality_var.get():
            img = reduce_to_reference(img)
        return ensure_horizontal_orientation(img)

    def _reset_image_state(self, img, cropped):
        self.img_original = img
        self._image_is_cropped = cropped
        self._directed_committed = {"straw": 0, "soil": 0}
        self.indices = None
        self.seg_map = None
        self.base_seg_map = None

    def upload_image(self):
        if self.batch_mode_var.get():
            self._deactivate_batch_mode()
        self._clear_drive_parcel_queue()
        file_path = filedialog.askopenfilename(filetypes=SUPPORTED_IMAGE_FILETYPES)
        if file_path:
            self._load_image_from_path(file_path)

    def _load_image_from_path(self, file_path):
        context_title = "Processamento em Lote" if self.batch_mode_var.get() else "Carregamento de Imagem"
        if not os.path.exists(file_path):
            messagebox.showwarning(context_title, f"Arquivo não encontrado:\n{file_path}")
            return False
        if os.path.splitext(file_path)[1].lower() not in SUPPORTED_IMAGE_EXTENSIONS:
            messagebox.showwarning(context_title, "Formato de imagem não suportado. Use arquivos JPG, JPEG ou PNG.")
            return False
        img = read_image(file_path)
        if img is None:
            messagebox.showwarning(context_title, f"Não foi possível abrir a imagem:\n{os.path.basename(file_path)}")
            return False
        img = self._prepare_image(img)

        self._reset_image_state(img, cropped=False)
        self.current_image_path = file_path

        self.canvas_view.display_image(img)
        self._toggle_finish_button("straw", False)
        self._toggle_finish_button("soil", False)
        self._reset_metric_vars()
        self.profile_status_var.set("")

        self.canvas_view.clear_discard_areas()
        self.select_tool("move")

        self.invert_class_var.set(False)
        self._update_image_status()
        self._update_directed_status()
        self._sync_directed_controls()
        self._notify_calibration_status()
        self._notify_batch_progress()
        return True

    def _on_canvas_crop(self, cropped_img):
        self._reset_image_state(cropped_img.copy(), cropped=True)
        self._reset_metric_vars()
        self.canvas_view.clear_directed_selections()
        self._toggle_finish_button("straw", False)
        self._toggle_finish_button("soil", False)
        self._update_directed_status()
        self._sync_directed_controls()
        self._notify_calibration_status()
        self._update_image_status()
