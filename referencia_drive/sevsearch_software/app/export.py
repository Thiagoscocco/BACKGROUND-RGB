import re
from datetime import datetime
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont, ImageOps


A4_SIZE = (2480, 3508)


class ProcessedImageExporter:
    def export(self, destination, image_name, experiment_name, reading_date,
               modified_time, source_path, result):
        output_dir = self._new_output_dir(Path(destination), image_name)
        photo_date = self._photo_date(source_path, modified_time, reading_date)
        details = {
            "Imagem": image_name,
            "Experimento": experiment_name,
            "Data da fotografia": photo_date,
            "Área sadia": f"{result['healthy_pct']:.2f}%",
            "Severidade": f"{result['severity_pct']:.2f}%",
        }
        views = (
            ("original_path", "Original", "01_original_A4.png"),
            ("overlay_path", "Sobreposição", "02_sobreposicao_A4.png"),
            ("map_path", "Mapa", "03_mapa_A4.png"),
        )
        for path_key, title, filename in views:
            self._save_a4_page(Path(result[path_key]), output_dir / filename, title, details)
        (output_dir / "dados.txt").write_text(
            "\n".join(f"{label}: {value}" for label, value in details.items()) + "\n",
            encoding="utf-8",
        )
        return output_dir

    def _new_output_dir(self, destination, image_name):
        destination.mkdir(parents=True, exist_ok=True)
        stem = re.sub(r"[^\w.-]+", "_", Path(image_name).stem, flags=re.UNICODE).strip("._")
        stem = stem or "imagem"
        base_name = f"{stem}_processada_{datetime.now():%Y%m%d_%H%M%S}"
        output_dir = destination / base_name
        sequence = 2
        while output_dir.exists():
            output_dir = destination / f"{base_name}_{sequence}"
            sequence += 1
        output_dir.mkdir()
        return output_dir

    def _save_a4_page(self, image_path, target_path, view_title, details):
        page = Image.new("RGB", A4_SIZE, "white")
        draw = ImageDraw.Draw(page)
        title_font = self._font(58, bold=True)
        subtitle_font = self._font(38, bold=True)
        text_font = self._font(32)
        metric_font = self._font(36, bold=True)

        draw.text((150, 125), "SevSearch", fill="#17212b", font=title_font)
        draw.text((150, 225), view_title, fill="#30455a", font=subtitle_font)
        draw.line((150, 300, 2330, 300), fill="#b8c2cc", width=3)
        self._draw_fitted_text(
            draw, (150, 350), f"Experimento: {details['Experimento']}",
            text_font, 2180, "#303942",
        )
        self._draw_fitted_text(
            draw, (150, 410),
            f"Imagem: {details['Imagem']}   •   Data da fotografia: {details['Data da fotografia']}",
            text_font, 2180, "#303942",
        )
        draw.text(
            (150, 480),
            f"Área sadia: {details['Área sadia']}",
            fill="#238636", font=metric_font,
        )
        draw.text(
            (940, 480),
            f"Severidade: {details['Severidade']}",
            fill="#b42318", font=metric_font,
        )

        with Image.open(image_path) as opened:
            rgba = opened.convert("RGBA")
            white = Image.new("RGBA", rgba.size, "white")
            white.alpha_composite(rgba)
            visual = white.convert("RGB")
        visual = ImageOps.contain(visual, (2180, 2730), Image.Resampling.LANCZOS)
        image_x = (A4_SIZE[0] - visual.width) // 2
        image_y = 620 + (2730 - visual.height) // 2
        page.paste(visual, (image_x, image_y))
        draw.rectangle(
            (image_x - 2, image_y - 2, image_x + visual.width + 1, image_y + visual.height + 1),
            outline="#c9d1d9", width=3,
        )
        page.save(target_path, format="PNG", dpi=(300, 300), optimize=True)

    def _draw_fitted_text(self, draw, position, text, font, max_width, color):
        current_font = font
        size = getattr(font, "size", 32)
        while draw.textlength(text, font=current_font) > max_width and size > 20:
            size -= 2
            current_font = self._font(size)
        draw.text(position, text, fill=color, font=current_font)

    def _font(self, size, bold=False):
        name = "DejaVuSans-Bold.ttf" if bold else "DejaVuSans.ttf"
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            return ImageFont.load_default()

    def _photo_date(self, source_path, modified_time, reading_date):
        path = Path(source_path) if source_path else None
        if path and path.exists():
            try:
                with Image.open(path) as image:
                    exif = image.getexif()
                for tag in (36867, 36868, 306):
                    value = exif.get(tag)
                    if isinstance(value, bytes):
                        value = value.decode(errors="ignore")
                    if value:
                        captured = datetime.strptime(str(value), "%Y:%m:%d %H:%M:%S")
                        return captured.strftime("%d/%m/%Y %H:%M:%S")
            except (OSError, TypeError, ValueError):
                pass
        if reading_date:
            try:
                return datetime.strptime(reading_date, "%Y-%m-%d").strftime("%d/%m/%Y")
            except ValueError:
                pass
        if modified_time:
            try:
                changed = datetime.fromisoformat(modified_time.replace("Z", "+00:00"))
                return changed.strftime("%d/%m/%Y %H:%M:%S")
            except ValueError:
                pass
        return "Não disponível"
