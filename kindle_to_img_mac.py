import argparse
import datetime
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import time
import tkinter as tk
from tkinter import filedialog, messagebox, simpledialog

import cv2
import numpy as np
import pyautogui as pag
from PIL import Image
from Quartz import (
    CGPreflightScreenCaptureAccess,
    CGRequestScreenCaptureAccess,
    CGWindowListCopyWindowInfo,
    kCGNullWindowID,
    kCGWindowListOptionOnScreenOnly,
)

from pdf_converter import PDFConversionError, create_pdf_from_images


KINDLE_BUNDLE_ID = "com.amazon.Lassen"
PAGE_CHANGE_KEY = "right"
KINDLE_FULLSCREEN_WAIT = 5
PAGE_CHANGE_WAIT = 0.15
PAGE_CHANGE_TIMEOUT = 5.0


class CaptureError(RuntimeError):
    """Kindle capture workflow failed."""


def parse_args():
    parser = argparse.ArgumentParser(
        description="Capture a Kindle book on macOS and create a PDF."
    )
    parser.add_argument("--title", help="PDF title. A dialog opens when omitted.")
    parser.add_argument(
        "--output",
        type=Path,
        help="Output directory. A folder dialog opens when omitted.",
    )
    parser.add_argument(
        "--max-pages",
        type=int,
        help="Stop after this many pages. Useful for a short smoke test.",
    )
    parser.add_argument(
        "--keep-images",
        action="store_true",
        help="Keep captured PNG files after successful PDF creation.",
    )
    args = parser.parse_args()
    if args.max_pages is not None and args.max_pages < 1:
        parser.error("--max-pages must be at least 1")
    return args


def find_kindle_window():
    """Return metadata for the visible Kindle window."""
    try:
        subprocess.run(
            [
                "osascript",
                "-e",
                f'tell application id "{KINDLE_BUNDLE_ID}" to activate',
            ],
            capture_output=True,
            text=True,
            check=True,
        )
        time.sleep(1)
    except subprocess.CalledProcessError as exc:
        detail = exc.stderr.strip() or str(exc)
        raise CaptureError(
            f"Amazon Kindleを起動できませんでした: {detail}"
        ) from exc

    windows = CGWindowListCopyWindowInfo(
        kCGWindowListOptionOnScreenOnly,
        kCGNullWindowID,
    )
    for window in windows:
        if window.get("kCGWindowOwnerName") != "Kindle":
            continue
        if window.get("kCGWindowLayer") != 0:
            continue

        window_id = window.get("kCGWindowNumber")
        bounds = window.get("kCGWindowBounds")
        if not window_id or not bounds:
            continue

        return {
            "app": "Kindle",
            "title": window.get("kCGWindowName") or "Kindle",
            "bundle_id": KINDLE_BUNDLE_ID,
            "window_id": int(window_id),
            "bounds": {
                "x": int(bounds["X"]),
                "y": int(bounds["Y"]),
                "width": int(bounds["Width"]),
                "height": int(bounds["Height"]),
            },
        }
    return None


def setup_kindle_window(window_info):
    """Activate Kindle and move keyboard focus to its window."""
    app_name = window_info["app"]
    bundle_id = window_info["bundle_id"]
    script = f'''
    tell application id "{bundle_id}" to activate
    tell application "System Events"
        tell process "{app_name}"
            set frontmost to true
        end tell
    end tell
    '''
    try:
        subprocess.run(["osascript", "-e", script], check=True)
        time.sleep(1)
        bounds = window_info["bounds"]
        focus_x = bounds["x"] + bounds["width"] // 2
        focus_y = bounds["y"] + bounds["height"] // 2
        pag.moveTo(focus_x, focus_y)
        pag.click()
        time.sleep(1)
    except (OSError, subprocess.CalledProcessError) as exc:
        raise CaptureError(
            "Kindleを前面にできませんでした。Terminalのアクセシビリティ権限を"
            "確認してください。"
        ) from exc


def ensure_screen_capture_permission():
    """Return whether macOS allows the current process to capture the screen."""
    if CGPreflightScreenCaptureAccess():
        return True
    CGRequestScreenCaptureAccess()
    return False


def sanitize_title(title):
    """Create a filesystem-safe title without changing normal Japanese text."""
    cleaned = re.sub(r'[\x00-\x1f/:\\]', "_", title.strip())
    cleaned = cleaned.strip(" .")
    return cleaned or datetime.datetime.now().strftime("%Y%m%d%H%M%S")


def grab_kindle_window(window_id):
    """Capture only the Kindle window, excluding the desktop and notifications."""
    with tempfile.NamedTemporaryFile(suffix=".png") as screenshot:
        try:
            subprocess.run(
                [
                    "screencapture",
                    "-x",
                    "-o",
                    "-l",
                    str(window_id),
                    screenshot.name,
                ],
                capture_output=True,
                text=True,
                check=True,
            )
            with Image.open(screenshot.name) as image:
                rgb_image = image.convert("RGB")
                return cv2.cvtColor(np.array(rgb_image), cv2.COLOR_RGB2BGR)
        except (OSError, subprocess.CalledProcessError) as exc:
            detail = getattr(exc, "stderr", "") or str(exc)
            raise CaptureError(
                "Kindleウィンドウを取得できませんでした。"
                f"Terminalの画面収録権限を確認してください。\n{detail}"
            ) from exc
        except Exception as exc:
            raise CaptureError(
                "Kindleウィンドウの画像を読み込めませんでした。"
            ) from exc


def capture_pages(image_dir, window_id, max_pages=None):
    """Capture pages until Kindle stops changing or max_pages is reached."""
    try:
        initial_page = grab_kindle_window(window_id)
    except CaptureError:
        raise
    except Exception as exc:
        raise CaptureError(
            "Kindleの最初のページを取得できませんでした。"
        ) from exc

    image_dir.mkdir(parents=True, exist_ok=False)
    previous_page = None
    page_number = 1
    current_page = initial_page

    while True:
        started_at = time.perf_counter()
        if previous_page is not None:
            while True:
                time.sleep(PAGE_CHANGE_WAIT)
                current_page = grab_kindle_window(window_id)
                if not np.array_equal(previous_page, current_page):
                    break
                if time.perf_counter() - started_at > PAGE_CHANGE_TIMEOUT:
                    return page_number - 1

        image_path = image_dir / f"{page_number:03d}.png"
        if not cv2.imwrite(str(image_path), current_page):
            raise CaptureError(f"画像を保存できませんでした: {image_path}")

        print(
            f"Page: {page_number}, {current_page.shape}, "
            f"{time.perf_counter() - started_at:.2f} sec"
        )
        previous_page = current_page.copy()

        if max_pages is not None and page_number >= max_pages:
            return page_number

        pag.press(PAGE_CHANGE_KEY)
        page_number += 1


def create_output_paths(output_dir, title):
    output_dir.mkdir(parents=True, exist_ok=True)
    pdf_path = output_dir / f"{title}.pdf"
    image_dir = Path(
        tempfile.mkdtemp(prefix=f".{title}.images-", dir=output_dir)
    )
    image_dir.rmdir()
    return pdf_path, image_dir


def cleanup_capture_directories(output_dir, title, preserve=None):
    """Remove staging directories from current and previous runs for a title."""
    prefix = f".{title}.images-"
    for path in output_dir.iterdir():
        if not path.name.startswith(prefix) or path == preserve:
            continue
        if path.is_dir() and not path.is_symlink():
            shutil.rmtree(path)


def capture_to_pdf(title, output_dir, max_pages=None, keep_images=False):
    """Run the complete workflow and delete source images only after success."""
    title = sanitize_title(title)
    output_dir = output_dir.expanduser().resolve()
    pdf_path, image_dir = create_output_paths(output_dir, title)

    try:
        window_info = find_kindle_window()
        if window_info is None:
            raise CaptureError(
                "開いているKindleの読書ウィンドウが見つかりません。"
                "Amazon Kindleで本を開いてから再実行してください。"
            )

        setup_kindle_window(window_info)
        time.sleep(KINDLE_FULLSCREEN_WAIT)

        page_count = capture_pages(
            image_dir,
            window_info["window_id"],
            max_pages=max_pages,
        )
        if page_count < 1:
            raise CaptureError("1ページもキャプチャできませんでした。")

        create_pdf_from_images(image_dir, pdf_path)
        if not pdf_path.is_file() or pdf_path.stat().st_size == 0:
            raise PDFConversionError("生成したPDFを検証できませんでした。")
    except Exception as exc:
        if image_dir.exists():
            has_captured_images = any(image_dir.iterdir())
            if has_captured_images:
                raise CaptureError(
                    f"{exc}\nキャプチャ済み画像は次の場所に保持しました:\n"
                    f"{image_dir}"
                ) from exc
            image_dir.rmdir()
        raise

    cleanup_capture_directories(
        output_dir,
        title,
        preserve=image_dir if keep_images else None,
    )

    return pdf_path, image_dir if keep_images else None, page_count


def prompt_title(root):
    default_title = datetime.datetime.now().strftime("%Y%m%d%H%M%S")
    title = simpledialog.askstring(
        "タイトルを入力",
        "PDFのタイトルを入力してください",
        initialvalue=default_title,
        parent=root,
    )
    return title


def prompt_output_dir(root):
    selected = filedialog.askdirectory(
        title="PDFの保存先フォルダを選択してください",
        parent=root,
    )
    return Path(selected) if selected else None


def main():
    args = parse_args()
    root = tk.Tk()
    root.withdraw()

    try:
        if not ensure_screen_capture_permission():
            messagebox.showerror(
                "画面収録の権限が必要です",
                "システム設定 > プライバシーとセキュリティ > 画面収録 で"
                "Terminalを許可してください。\n\n"
                "設定後はTerminalを完全に終了して開き直し、再実行してください。",
                parent=root,
            )
            return 1

        title = args.title if args.title is not None else prompt_title(root)
        if title is None:
            return 0

        output_dir = args.output if args.output is not None else prompt_output_dir(root)
        if output_dir is None:
            return 0

        safe_title = sanitize_title(title)
        pdf_path = output_dir.expanduser() / f"{safe_title}.pdf"
        if pdf_path.exists() and not messagebox.askyesno(
            "上書き確認",
            f"次のPDFを上書きしますか？\n{pdf_path}",
            parent=root,
        ):
            return 0

        created_pdf, image_dir, page_count = capture_to_pdf(
            title,
            output_dir,
            max_pages=args.max_pages,
            keep_images=args.keep_images,
        )
        detail = f"{page_count}ページを保存しました。\n\n{created_pdf}"
        if image_dir is not None:
            detail += f"\n\n元画像:\n{image_dir}"
        messagebox.showinfo("完了", detail, parent=root)
        return 0
    except (CaptureError, PDFConversionError, OSError) as exc:
        messagebox.showerror("処理に失敗しました", str(exc), parent=root)
        return 1
    finally:
        root.destroy()


if __name__ == "__main__":
    raise SystemExit(main())
