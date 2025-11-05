import os
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
from PIL import Image
from reportlab.pdfgen import canvas
import threading

def select_folder():
    """フォルダ選択ダイアログを表示する関数"""
    return filedialog.askdirectory()

def image_to_pdf(folder_path, output_folder, output_filename, progress_var, status_var):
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
    image_files = [f for f in os.listdir(folder_path) 
                   if f.lower().endswith(('.png', '.jpg', '.jpeg'))]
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
        img = Image.open(full_path)
        width, height = img.size
        c.setPageSize((width, height))
        c.drawImage(full_path, 0, 0, width, height)
        c.showPage()

        # 進捗状況の更新
        progress = (i / total_files) * 100
        progress_var.set(progress)
        status_var.set(f"処理中... {i}/{total_files} ファイル")
        root.update_idletasks()

    c.save()
    progress_var.set(100)
    status_var.set("完了")
    return True

def run_conversion():
    """変換処理を実行する関数"""
    # 入力値の取得と検証
    folder_path = folder_var.get()
    output_folder = output_folder_var.get()
    output_filename = output_filename_var.get()

    if not folder_path or not output_folder or not output_filename:
        messagebox.showerror("エラー", 
                           "入力フォルダ、出力フォルダ、ファイル名をすべて指定してください。")
        return

    # 拡張子の確認と追加
    if not output_filename.lower().endswith('.pdf'):
        output_filename += '.pdf'

    # UI状態の初期化
    progress_var.set(0)
    status_var.set("開始中...")
    convert_button.config(state=tk.DISABLED)

    def conversion_thread():
        """変換処理を実行するスレッド"""
        success = image_to_pdf(folder_path, output_folder, output_filename, 
                             progress_var, status_var)
        if success:
            messagebox.showinfo("完了", 
                              f"PDFファイルが作成されました: {os.path.join(output_folder, output_filename)}")
            convert_button.config(text="終了", command=root.quit)
        convert_button.config(state=tk.NORMAL)

    # 別スレッドで変換処理を実行
    thread = threading.Thread(target=conversion_thread)
    thread.start()

# GUIの設定
root = tk.Tk()
root.title("Image to PDF Converter")

# 変数の初期化
folder_var = tk.StringVar()
output_folder_var = tk.StringVar()
output_filename_var = tk.StringVar()
progress_var = tk.DoubleVar()
status_var = tk.StringVar()

# フォルダ選択部分のUI
tk.Label(root, text="画像があるフォルダを選択:").grid(row=0, column=0, sticky="e", padx=5, pady=5)
tk.Entry(root, textvariable=folder_var, width=50).grid(row=0, column=1, padx=5, pady=5)
tk.Button(root, text="参照", 
         command=lambda: folder_var.set(select_folder())).grid(row=0, column=2, padx=5, pady=5)

tk.Label(root, text="PDFファイルの出力先フォルダを選択:").grid(row=1, column=0, sticky="e", padx=5, pady=5)
tk.Entry(root, textvariable=output_folder_var, width=50).grid(row=1, column=1, padx=5, pady=5)
tk.Button(root, text="参照", 
         command=lambda: output_folder_var.set(select_folder())).grid(row=1, column=2, padx=5, pady=5)

# ファイル名入力部分のUI
tk.Label(root, text="出力ファイル名:").grid(row=2, column=0, sticky="e", padx=5, pady=5)
tk.Entry(root, textvariable=output_filename_var, width=50).grid(row=2, column=1, padx=5, pady=5)

# 変換ボタン
convert_button = tk.Button(root, text="変換", command=run_conversion)
convert_button.grid(row=3, column=0, columnspan=3, pady=10)

# プログレスバーとステータス表示
progress_bar = ttk.Progressbar(root, variable=progress_var, maximum=100)
progress_bar.grid(row=4, column=0, columnspan=3, sticky="ew", padx=5, pady=5)
status_label = tk.Label(root, textvariable=status_var)
status_label.grid(row=5, column=0, columnspan=3, pady=5)

root.mainloop()