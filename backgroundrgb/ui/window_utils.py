def center_on_screen(window, width=None, height=None):
    fixed_size = width is not None and height is not None
    if not fixed_size:
        window.update_idletasks()
        width = window.winfo_reqwidth()
        height = window.winfo_reqheight()
    screen_w = window.winfo_screenwidth()
    screen_h = window.winfo_screenheight()
    width = min(width, screen_w - 40)
    height = min(height, screen_h - 80)
    x = max(0, (screen_w - width) // 2)
    y = max(0, (screen_h - height) // 2)
    if fixed_size:
        window.geometry(f"{width}x{height}+{x}+{y}")
    else:
        window.geometry(f"+{x}+{y}")
