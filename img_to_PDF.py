import os
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
from PIL import Image
from reportlab.pdfgen import canvas
import threading

IMAGE_EXTENSIONS = ('.png', '.jpg', '.jpeg')
selected_folders = []
folder_summary_var = None
folder_listbox = None

def select_folder():
    """フォルダ選択ダイアログを表示する関数"""
    return filedialog.askdirectory()

def image_to_pdf(folder_path, output_folder, output_filename,
                 progress_var, status_var, progress_tracker=None, image_files=None):
    """
    指定フォルダ内の画像をPDFに変換する関数

    Parameters:
        folder_path (str): 入力画像のフォルダパス
        output_folder (str): 出力先フォルダパス
        output_filename (str): 出力PDFのファイル名
        progress_var (tk.DoubleVar): 進捗バー用の変数
        status_var (tk.StringVar): ステータス表示用の変数

    Returns:
        bool: 変換が成功した場合はTrue、失敗した場合はFalse
    """
    # 画像ファイルの取得とソート
    if image_files is None:
        image_files = [f for f in os.listdir(folder_path)
                       if f.lower().endswith(IMAGE_EXTENSIONS)]
        image_files.sort()

    if not image_files:
        messagebox.showerror("エラー", "指定されたフォルダに画像ファイルが見つかりません。")
        return False

    # PDFの作成
    output_pdf = os.path.join(output_folder, output_filename)
    c = canvas.Canvas(output_pdf)
    total_files = len(image_files)

    for i, image_file in enumerate(image_files, 1):
        # 画像の読み込みとPDFページの作成
        full_path = os.path.join(folder_path, image_file)
        try:
            with Image.open(full_path) as img:
                width, height = img.size
        except Exception as exc:
            messagebox.showwarning(
                "警告",
                f"画像を読み込めませんでした: {image_file}\n{exc}"
            )
            if progress_tracker:
                progress_tracker["processed"] += 1
                ratio = (progress_tracker["processed"] /
                         progress_tracker["total"]) * 100
                progress_var.set(ratio)
                status_var.set(
                    f"処理中... "
                    f"{progress_tracker['processed']}/{progress_tracker['total']} ファイル "
                    f"（{progress_tracker['current_folder_index']}/"
                    f"{progress_tracker['total_folders']} フォルダ: "
                    f"{progress_tracker['current_folder_name']}）"
                )
            else:
                progress = (i / total_files) * 100
                progress_var.set(progress)
                status_var.set(f"処理中... {i}/{total_files} ファイル")
            root.update_idletasks()
            continue

        c.setPageSize((width, height))
        c.drawImage(full_path, 0, 0, width, height)
        c.showPage()

        # 進捗状況の更新
        if progress_tracker:
            progress_tracker["processed"] += 1
            ratio = (progress_tracker["processed"] /
                     progress_tracker["total"]) * 100
            progress_var.set(ratio)
            status_var.set(
                f"処理中... "
                f"{progress_tracker['processed']}/{progress_tracker['total']} ファイル "
                f"（{progress_tracker['current_folder_index']}/"
                f"{progress_tracker['total_folders']} フォルダ: "
                f"{progress_tracker['current_folder_name']}）"
            )
        else:
            progress = (i / total_files) * 100
            progress_var.set(progress)
            status_var.set(f"処理中... {i}/{total_files} ファイル")
        root.update_idletasks()

    c.save()
    if progress_tracker is None:
        progress_var.set(100)
        status_var.set("完了")
    return True


def resolve_output_filename(template, folder_name, index, total):
    """
    出力ファイル名を決定するヘルパー関数
    """
    if not template:
        filename = folder_name
    else:
        needs_format = any(placeholder in template for placeholder in ("{name}", "{index}", "{total}"))
        if needs_format:
            try:
                filename = template.format(name=folder_name, index=index, total=total)
            except Exception:
                filename = f"{folder_name}_{index}"
        elif total > 1:
            filename = f"{template}_{index:02d}"
        else:
            filename = template

    if not filename.lower().endswith('.pdf'):
        filename += '.pdf'
    return filename


def update_folder_list():
    """選択フォルダ一覧を更新"""
    if folder_listbox is None:
        return

    folder_listbox.delete(0, tk.END)
    for folder in selected_folders:
        folder_listbox.insert(tk.END, folder)

    if folder_summary_var is not None:
        folder_summary_var.set(f"{len(selected_folders)} フォルダ選択済み")


def add_folder():
    """フォルダを追加"""
    folder = select_folder()
    if folder:
        if folder not in selected_folders:
            selected_folders.append(folder)
            update_folder_list()
        else:
            messagebox.showinfo("情報", "既に選択済みのフォルダです。")


def remove_selected_folders():
    """リスト上で選択されたフォルダを削除"""
    if folder_listbox is None:
        return

    selection = list(folder_listbox.curselection())
    if not selection:
        messagebox.showinfo("情報", "削除するフォルダを選択してください。")
        return

    for index in reversed(selection):
        selected_folders.pop(index)
    update_folder_list()


def clear_folders():
    """選択フォルダをすべてクリア"""
    if not selected_folders:
        return
    selected_folders.clear()
    update_folder_list()

def run_conversion():
    """変換処理を実行する関数"""
    folders = list(selected_folders)
    output_folder = output_folder_var.get().strip()
    filename_template = output_filename_var.get().strip()

    if not folders:
        messagebox.showerror("エラー", "変換するフォルダを少なくとも1つ追加してください。")
        return

    if not output_folder:
        messagebox.showerror("エラー", "出力先フォルダを指定してください。")
        return

    try:
        os.makedirs(output_folder, exist_ok=True)
    except OSError as exc:
        messagebox.showerror("エラー", f"出力フォルダを作成できません: {exc}")
        return

    # UI状態の初期化
    progress_var.set(0)
    status_var.set("開始中...")
    if convert_button["text"] != "変換":
        convert_button.config(text="変換", command=run_conversion)
    convert_button.config(state=tk.DISABLED)

    def conversion_thread():
        """変換処理を実行するスレッド"""
        valid_folders = []
        folder_images = {}
        skipped_empty = []
        errors = []

        for folder in folders:
            try:
                image_files = [f for f in os.listdir(folder)
                               if f.lower().endswith(IMAGE_EXTENSIONS)]
            except OSError as exc:
                errors.append(f"{folder}: {exc}")
                continue

            image_files.sort()
            if image_files:
                folder_images[folder] = image_files
                valid_folders.append(folder)
            else:
                skipped_empty.append(folder)

        if not valid_folders:
            messagebox.showerror("エラー", "選択されたフォルダに画像ファイルが見つかりません。")
            status_var.set("画像が見つかりませんでした")
            convert_button.config(state=tk.NORMAL)
            return

        total_images = sum(len(files) for files in folder_images.values())
        progress_tracker = {
            "processed": 0,
            "total": total_images,
            "total_folders": len(valid_folders),
            "current_folder_index": 0,
            "current_folder_name": "",
        }

        created_files = []

        for index, folder in enumerate(valid_folders, 1):
            folder_name = os.path.basename(folder) or folder
            progress_tracker["current_folder_index"] = index
            progress_tracker["current_folder_name"] = folder_name

            output_filename = resolve_output_filename(
                filename_template,
                folder_name,
                index,
                len(valid_folders)
            )

            try:
                success = image_to_pdf(
                    folder,
                    output_folder,
                    output_filename,
                    progress_var,
                    status_var,
                    progress_tracker,
                    folder_images[folder]
                )
            except Exception as exc:
                success = False
                errors.append(f"{folder_name}: {exc}")

            if success:
                created_files.append(os.path.join(output_folder, output_filename))

        if progress_tracker["processed"] >= progress_tracker["total"]:
            progress_var.set(100)
        status_var.set("完了")

        if created_files:
            messagebox.showinfo(
                "完了",
                "以下のPDFが作成されました:\n" + "\n".join(created_files)
            )
            convert_button.config(text="終了", command=root.quit)

        if skipped_empty:
            messagebox.showwarning(
                "警告",
                "画像が見つからなかったフォルダ:\n" + "\n".join(skipped_empty)
            )

        if errors:
            messagebox.showerror(
                "エラー",
                "一部のフォルダで処理に失敗しました:\n" + "\n".join(errors)
            )

        convert_button.config(state=tk.NORMAL)

    # 別スレッドで変換処理を実行
    thread = threading.Thread(target=conversion_thread)
    thread.start()

# GUIの設定
root = tk.Tk()
root.title("Image to PDF Converter")
root.grid_columnconfigure(1, weight=1)

# 変数の初期化
output_folder_var = tk.StringVar()
output_filename_var = tk.StringVar()
progress_var = tk.DoubleVar()
status_var = tk.StringVar()
folder_summary_var = tk.StringVar(value="0 フォルダ選択済み")

# フォルダ選択部分のUI
folder_frame = tk.LabelFrame(root, text="画像フォルダ（複数選択可）", padx=5, pady=5)
folder_frame.grid(row=0, column=0, columnspan=3, padx=5, pady=5, sticky="ew")
folder_frame.grid_columnconfigure(0, weight=1)
folder_frame.grid_rowconfigure(0, weight=1)

folder_listbox = tk.Listbox(folder_frame, height=6)
folder_listbox.grid(row=0, column=0, columnspan=3, sticky="nsew", padx=(0, 5))

folder_scrollbar = tk.Scrollbar(folder_frame, orient="vertical", command=folder_listbox.yview)
folder_scrollbar.grid(row=0, column=3, sticky="ns")
folder_listbox.config(yscrollcommand=folder_scrollbar.set)

folder_summary_label = tk.Label(folder_frame, textvariable=folder_summary_var)
folder_summary_label.grid(row=1, column=0, columnspan=3, sticky="w", pady=(5, 0))

tk.Button(folder_frame, text="フォルダ追加", command=add_folder).grid(row=2, column=0, pady=5, sticky="ew")
tk.Button(folder_frame, text="選択削除", command=remove_selected_folders).grid(row=2, column=1, pady=5, sticky="ew")
tk.Button(folder_frame, text="リストをクリア", command=clear_folders).grid(row=2, column=2, pady=5, sticky="ew")

tk.Label(root, text="PDFファイルの出力先フォルダを選択:").grid(row=1, column=0, sticky="e", padx=5, pady=5)
tk.Entry(root, textvariable=output_folder_var, width=50).grid(row=1, column=1, padx=5, pady=5, sticky="ew")
tk.Button(root, text="参照", 
         command=lambda: output_folder_var.set(select_folder())).grid(row=1, column=2, padx=5, pady=5)

# ファイル名入力部分のUI
tk.Label(root, text="出力ファイル名 / テンプレート:").grid(row=2, column=0, sticky="e", padx=5, pady=5)
tk.Entry(root, textvariable=output_filename_var, width=50).grid(row=2, column=1, padx=5, pady=5, sticky="ew")
template_hint_label = tk.Label(
    root,
    text="例: book_{index}.pdf や {name}.pdf （複数フォルダ時に利用）",
    fg="gray"
)
template_hint_label.grid(row=3, column=0, columnspan=3, sticky="w", padx=5)

# 変換ボタン
convert_button = tk.Button(root, text="変換", command=run_conversion)
convert_button.grid(row=4, column=0, columnspan=3, pady=10)

# プログレスバーとステータス表示
progress_bar = ttk.Progressbar(root, variable=progress_var, maximum=100)
progress_bar.grid(row=5, column=0, columnspan=3, sticky="ew", padx=5, pady=5)
status_label = tk.Label(root, textvariable=status_var)
status_label.grid(row=6, column=0, columnspan=3, pady=5)

update_folder_list()

root.mainloop()