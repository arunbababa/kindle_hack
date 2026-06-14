import tempfile
import unittest
from pathlib import Path
from unittest import mock

from PIL import Image

import kindle_to_img_mac
from pdf_converter import PDFConversionError, create_pdf_from_images


class PDFConverterTest(unittest.TestCase):
    def test_creates_pdf_from_sorted_images(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            images = root / "images"
            images.mkdir()
            Image.new("RGB", (120, 180), "white").save(images / "002.png")
            Image.new("RGB", (120, 180), "black").save(images / "001.png")

            output = create_pdf_from_images(images, root / "book.pdf")

            self.assertTrue(output.is_file())
            self.assertGreater(output.stat().st_size, 0)
            self.assertFalse((root / ".book.pdf.tmp").exists())

    def test_invalid_image_does_not_replace_existing_pdf(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            images = root / "images"
            images.mkdir()
            (images / "001.png").write_text("not an image")
            output = root / "book.pdf"
            output.write_bytes(b"existing")

            with self.assertRaises(PDFConversionError):
                create_pdf_from_images(images, output)

            self.assertEqual(output.read_bytes(), b"existing")
            self.assertFalse((root / ".book.pdf.tmp").exists())


class CaptureWorkflowTest(unittest.TestCase):
    @mock.patch.object(kindle_to_img_mac, "find_kindle_window", return_value=None)
    def test_removes_empty_staging_directory_when_capture_cannot_start(
        self,
        _find_window,
    ):
        with tempfile.TemporaryDirectory() as tmp:
            output_dir = Path(tmp)

            with self.assertRaises(kindle_to_img_mac.CaptureError):
                kindle_to_img_mac.capture_to_pdf("Test Book", output_dir)

            self.assertFalse(any(output_dir.glob(".Test Book.images-*")))

    @mock.patch.object(kindle_to_img_mac.time, "sleep")
    @mock.patch.object(kindle_to_img_mac, "setup_kindle_window")
    @mock.patch.object(
        kindle_to_img_mac,
        "find_kindle_window",
        return_value={
            "app": "Kindle",
            "title": "Kindle",
            "bundle_id": kindle_to_img_mac.KINDLE_BUNDLE_ID,
            "window_id": 123,
            "bounds": {"x": 0, "y": 0, "width": 100, "height": 100},
        },
    )
    def test_deletes_images_only_after_pdf_success(
        self,
        _find_window,
        _setup_window,
        _sleep,
    ):
        with tempfile.TemporaryDirectory() as tmp:
            output_dir = Path(tmp)
            with mock.patch.object(
                kindle_to_img_mac,
                "capture_pages",
                side_effect=self._write_one_image,
            ):
                pdf_path, image_dir, page_count = kindle_to_img_mac.capture_to_pdf(
                    "Test Book",
                    output_dir,
                    max_pages=1,
                )

            self.assertTrue(pdf_path.is_file())
            self.assertIsNone(image_dir)
            self.assertEqual(page_count, 1)
            self.assertFalse(any(output_dir.glob(".Test Book.images-*")))

    @mock.patch.object(kindle_to_img_mac.time, "sleep")
    @mock.patch.object(kindle_to_img_mac, "setup_kindle_window")
    @mock.patch.object(
        kindle_to_img_mac,
        "find_kindle_window",
        return_value={
            "app": "Kindle",
            "title": "Kindle",
            "bundle_id": kindle_to_img_mac.KINDLE_BUNDLE_ID,
            "window_id": 123,
            "bounds": {"x": 0, "y": 0, "width": 100, "height": 100},
        },
    )
    def test_success_removes_images_from_previous_failed_run(
        self,
        _find_window,
        _setup_window,
        _sleep,
    ):
        with tempfile.TemporaryDirectory() as tmp:
            output_dir = Path(tmp)
            previous_failure = output_dir / ".Test Book.images-previous"
            previous_failure.mkdir()
            Image.new("RGB", (120, 180), "black").save(
                previous_failure / "001.png"
            )
            other_title = output_dir / ".Other Book.images-previous"
            other_title.mkdir()

            with mock.patch.object(
                kindle_to_img_mac,
                "capture_pages",
                side_effect=self._write_one_image,
            ):
                kindle_to_img_mac.capture_to_pdf("Test Book", output_dir)

            self.assertFalse(previous_failure.exists())
            self.assertTrue(other_title.exists())

    @mock.patch.object(kindle_to_img_mac.time, "sleep")
    @mock.patch.object(kindle_to_img_mac, "setup_kindle_window")
    @mock.patch.object(
        kindle_to_img_mac,
        "find_kindle_window",
        return_value={
            "app": "Kindle",
            "title": "Kindle",
            "bundle_id": kindle_to_img_mac.KINDLE_BUNDLE_ID,
            "window_id": 123,
            "bounds": {"x": 0, "y": 0, "width": 100, "height": 100},
        },
    )
    def test_keep_images_preserves_current_run_but_removes_previous_runs(
        self,
        _find_window,
        _setup_window,
        _sleep,
    ):
        with tempfile.TemporaryDirectory() as tmp:
            output_dir = Path(tmp)
            previous_failure = output_dir / ".Test Book.images-previous"
            previous_failure.mkdir()

            with mock.patch.object(
                kindle_to_img_mac,
                "capture_pages",
                side_effect=self._write_one_image,
            ):
                _pdf_path, image_dir, _page_count = (
                    kindle_to_img_mac.capture_to_pdf(
                        "Test Book",
                        output_dir,
                        keep_images=True,
                    )
                )

            self.assertFalse(previous_failure.exists())
            self.assertIsNotNone(image_dir)
            self.assertTrue(image_dir.exists())

    @mock.patch.object(kindle_to_img_mac.time, "sleep")
    @mock.patch.object(kindle_to_img_mac, "setup_kindle_window")
    @mock.patch.object(
        kindle_to_img_mac,
        "find_kindle_window",
        return_value={
            "app": "Kindle",
            "title": "Kindle",
            "bundle_id": kindle_to_img_mac.KINDLE_BUNDLE_ID,
            "window_id": 123,
            "bounds": {"x": 0, "y": 0, "width": 100, "height": 100},
        },
    )
    def test_keeps_images_when_pdf_conversion_fails(
        self,
        _find_window,
        _setup_window,
        _sleep,
    ):
        with tempfile.TemporaryDirectory() as tmp:
            output_dir = Path(tmp)
            with (
                mock.patch.object(
                    kindle_to_img_mac,
                    "capture_pages",
                    side_effect=self._write_one_image,
                ),
                mock.patch.object(
                    kindle_to_img_mac,
                    "create_pdf_from_images",
                    side_effect=PDFConversionError("conversion failed"),
                ),
            ):
                with self.assertRaises(kindle_to_img_mac.CaptureError):
                    kindle_to_img_mac.capture_to_pdf("Test Book", output_dir)

            image_dirs = list(output_dir.glob(".Test Book.images-*"))
            self.assertEqual(len(image_dirs), 1)
            self.assertTrue((image_dirs[0] / "001.png").is_file())

    @staticmethod
    def _write_one_image(image_dir, _window_id, max_pages=None):
        image_dir.mkdir()
        Image.new("RGB", (120, 180), "white").save(image_dir / "001.png")
        return 1


if __name__ == "__main__":
    unittest.main()
