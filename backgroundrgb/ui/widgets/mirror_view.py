import tkinter as tk

import cv2
from PIL import Image, ImageTk


class MirrorView(tk.Canvas):
    # segunda imagem do modo Comparar: segue o zoom e a posição da imagem principal
    def __init__(self, parent, source):
        super().__init__(parent, highlightthickness=0, background=source.cget("background"))
        self.source = source
        self.img_bgr = None
        self.image_tk = None
        self.image_id = None
        self.bind("<Configure>", lambda _e: self.refresh())
        self.bind("<MouseWheel>", self._on_mousewheel)
        self.bind("<ButtonPress-1>", lambda e: source.start_pan(e.x, e.y))
        self.bind("<B1-Motion>", lambda e: source.drag_pan(e.x, e.y))
        self.bind("<ButtonRelease-1>", lambda _e: source.end_pan())
        self.bind("<Motion>", lambda e: source.report_pointer(e.x, e.y))
        self.bind("<Leave>", lambda _e: source.report_pointer(None, None))

    def set_image(self, img_bgr):
        self.img_bgr = img_bgr
        self.refresh()

    def _on_mousewheel(self, event):
        self.source.zoom_at(1.1 if event.delta > 0 else 0.9, event.x, event.y)

    def refresh(self):
        if self.img_bgr is None or not self.winfo_ismapped():
            return
        ox, oy, disp_w, disp_h = self.source.display_rect()
        if disp_w <= 1 or disp_h <= 1:
            return
        img = Image.fromarray(cv2.cvtColor(self.img_bgr, cv2.COLOR_BGR2RGB))
        self.image_tk = ImageTk.PhotoImage(img.resize((disp_w, disp_h), Image.LANCZOS))
        if self.image_id is None:
            self.image_id = self.create_image(ox, oy, anchor="nw", image=self.image_tk)
        else:
            self.coords(self.image_id, ox, oy)
            self.itemconfig(self.image_id, image=self.image_tk)
