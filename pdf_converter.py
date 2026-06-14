import os
from pathlib import Path

from PIL import Image
from reportlab.pdfgen import canvas


IMAGE_EXTENSIONS = (".png", ".jpg", ".jpeg")


class PDFConversionError(RuntimeError):
    """Image-to-PDF conversion failed."""


def list_image_files(image_dir):
    image_dir = Path(image_dir)
    try:
        image_files = sorted(
            path
            for path in image_dir.iterdir()
            if path.is_file() and path.suffix.lower() in IMAGE_EXTENSIONS
        )
    except OSError as exc:
        raise PDFConversionError(
            f"画像フォルダを読み込めませんでした: {image_dir}"
        ) from exc

    if not image_files:
        raise PDFConversionError(
            f"PDF化する画像が見つかりませんでした: {image_dir}"
        )
    return image_files


def create_pdf_from_images(image_dir, output_pdf, progress_callback=None):
    """Create a PDF atomically from all images in image_dir."""
    image_files = list_image_files(image_dir)
    output_pdf = Path(output_pdf)
    output_pdf.parent.mkdir(parents=True, exist_ok=True)
    temporary_pdf = output_pdf.with_name(f".{output_pdf.name}.tmp")

    try:
        pdf = canvas.Canvas(str(temporary_pdf))
        for index, image_path in enumerate(image_files, 1):
            try:
                with Image.open(image_path) as image:
                    image.verify()
                with Image.open(image_path) as image:
                    width, height = image.size
            except Exception as exc:
                raise PDFConversionError(
                    f"画像を読み込めませんでした: {image_path}"
                ) from exc

            if width <= 0 or height <= 0:
                raise PDFConversionError(
                    f"画像サイズが不正です: {image_path} ({width}x{height})"
                )

            pdf.setPageSize((width, height))
            pdf.drawImage(str(image_path), 0, 0, width, height)
            pdf.showPage()
            if progress_callback is not None:
                progress_callback(index, len(image_files), image_path)

        pdf.save()
        if not temporary_pdf.is_file() or temporary_pdf.stat().st_size == 0:
            raise PDFConversionError("PDFファイルが生成されませんでした。")
        os.replace(temporary_pdf, output_pdf)
    except Exception:
        temporary_pdf.unlink(missing_ok=True)
        raise

    return output_pdf
