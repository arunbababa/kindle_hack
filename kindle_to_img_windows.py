
# 必要なライブラリのインポート
import pyautogui as pag
import os, os.path as osp
import datetime, time
from PIL import ImageGrab
from tkinter import messagebox, simpledialog, filedialog
import cv2
import numpy as np
from ctypes import *
from ctypes.wintypes import *
# グローバル変数の設定
kindle_window_title = 'Kindle for PC'  # Kindle for PCのウィンドウタイトル
page_change_key = 'right'      # 次のページへ移動するキー
kindle_fullscreen_wait = 5     # フルスクリーン後の待機時間(秒)
l_margin = 1                   # 左側マージン
r_margin = 1                   # 右側マージン
waitsec = 0.15                 # キー押下後の待機時間(秒)
def find_kindle_window():
    """
    Kindleウィンドウを検索してハンドルを返す関数
    Returns:
        ghwnd: Kindleウィンドウのハンドル。見つからない場合はNone
    """
    # Windows APIの関数を取得
    EnumWindows = windll.user32.EnumWindows
    GetWindowText = windll.user32.GetWindowTextW
    GetWindowTextLength = windll.user32.GetWindowTextLengthW
    WNDENUMPROC = WINFUNCTYPE(c_bool, POINTER(c_int), POINTER(c_int))
    ghwnd = None
    def EnumWindowsProc(hwnd, lParam):
        """ウィンドウ列挙のためのコールバック関数"""
        nonlocal ghwnd
        length = GetWindowTextLength(hwnd)
        buff = create_unicode_buffer(length + 1)
        GetWindowText(hwnd, buff, length + 1)
        if kindle_window_title in buff.value:
            ghwnd = hwnd
            return False
        return True
    EnumWindows(WNDENUMPROC(EnumWindowsProc), 0)
    return ghwnd
def setup_kindle_window(hwnd):
    """
    Kindleウィンドウを前面に表示しフォーカスを設定
    Args:
        hwnd: ウィンドウハンドル
    """
    SetForegroundWindow = windll.user32.SetForegroundWindow
    GetWindowRect = windll.user32.GetWindowRect
    # ウィンドウを前面に表示
    SetForegroundWindow(hwnd)
    rect = RECT()
    GetWindowRect(hwnd, pointer(rect))
    # クリックしてフォーカスを設定
    pag.moveTo(rect.left+60, rect.top + 10)
    pag.click()
    time.sleep(1)
def get_screen_size():
    """画面サイズを取得"""
    return pag.size()
def get_title():
    """
    保存用のタイトルを取得
    空の場合は現在時刻を使用
    """
    default_title = str(datetime.datetime.now().strftime("%Y%m%d%H%M%S"))
    tt = simpledialog.askstring('タイトルを入力','タイトルを入力して下さい(空白の場合現在の時刻)')
    return tt if tt != '' else default_title
def get_save_folder():
    """保存先フォルダを選択"""
    return filedialog.askdirectory(title='保存するフォルダを選択してください')
def find_content_boundaries(img):
    """
    画像内のコンテンツ境界を検出
    Args:
        img: 画像データ（NumPy配列）
    Returns:
        lft: 左端の位置
        rht: 右端の位置
    """
    def cmps(img, rng):
        """ピクセルの色を比較して境界を検出"""
        for i in rng:
            if np.all(img[20][i] != img[19][0]):
                return i
    lft = cmps(img, range(l_margin, img.shape[1]-r_margin))
    rht = cmps(img, reversed(range(l_margin, img.shape[1]-r_margin)))
    return lft, rht
def ensure_kindle_focus(hwnd):
    """
    Kindleウィンドウにフォーカスを戻す
    Args:
        hwnd: ウィンドウハンドル
    """
    SetForegroundWindow = windll.user32.SetForegroundWindow
    SetForegroundWindow(hwnd)
    time.sleep(0.2)  # フォーカスが確実に移るまで待機

def capture_window(hwnd):
    """
    Kindleウィンドウの領域だけをキャプチャ
    Args:
        hwnd: ウィンドウハンドル
    Returns:
        PIL Image: キャプチャした画像
    """
    GetWindowRect = windll.user32.GetWindowRect
    rect = RECT()
    GetWindowRect(hwnd, pointer(rect))
    # ウィンドウの領域を取得
    left = rect.left
    top = rect.top
    right = rect.right
    bottom = rect.bottom
    # ウィンドウの領域だけをキャプチャ
    bbox = (left, top, right, bottom)
    return ImageGrab.grab(bbox)

def capture_and_save_pages(lft, rht, title, hwnd):
    """
    ページをキャプチャして保存
    Args:
        lft: 左端の位置
        rht: 右端の位置
        title: 保存時のタイトル
        hwnd: Kindleウィンドウのハンドル
    Returns:
        page - 1: 保存したページ数
    """
    # 初期化
    old = None
    page = 1
    # 保存先フォルダの設定
    cd = os.getcwd()
    os.mkdir(osp.join(base_save_folder, title))
    os.chdir(osp.join(base_save_folder, title))
    
    # Kindleウィンドウにフォーカスを戻す
    ensure_kindle_focus(hwnd)
    
    # 最初のページを取得
    s = capture_window(hwnd)
    s = np.array(s)
    ss = cv2.cvtColor(s, cv2.COLOR_RGB2BGR)
    ss = ss[:, lft: rht]
    old = ss.copy()
    
    while True:
        # ファイル名設定と時間計測開始
        filename = f"{page:03d}.png"
        start = time.perf_counter()
        
        # 現在のページを保存
        cv2.imwrite(filename, ss)
        print(f'Page: {page}, {ss.shape}, {time.perf_counter() - start:.2f} sec')
        
        # Kindleウィンドウにフォーカスを戻す（キー入力前に確実にフォーカスがあるように）
        ensure_kindle_focus(hwnd)
        
        # 次のページへ進む
        pag.press(page_change_key)
        time.sleep(waitsec * 2)  # ページめくりの待機時間を少し長く
        
        # ページが変わったか確認
        retry_count = 0
        max_retries = 50  # 最大50回リトライ（約7.5秒）
        while retry_count < max_retries:
            time.sleep(waitsec)
            # Kindleウィンドウにフォーカスを戻す（スクリーンショット前に確実にフォーカスがあるように）
            ensure_kindle_focus(hwnd)
            # スクリーンショット取得と処理（ウィンドウ領域のみ）
            s = capture_window(hwnd)
            s = np.array(s)
            ss = cv2.cvtColor(s, cv2.COLOR_RGB2BGR)
            ss = ss[:, lft: rht]
            # ページめくり完了を確認
            if not np.array_equal(old, ss):
                break
            retry_count += 1
        
        # タイムアウト処理（ページが変わらなかった場合）
        if retry_count >= max_retries:
            os.chdir(cd)
            return page
        
        # 次のページの準備
        old = ss.copy()
        page += 1
def main():
    """メイン処理"""
    global base_save_folder
    # Kindleウィンドウを探索
    hwnd = find_kindle_window()
    if hwnd is None:
        messagebox.showerror("エラー", "Kindleが見つかりません")
        return
    # ウィンドウの設定
    setup_kindle_window(hwnd)
    # 画面サイズを取得してマウス移動
    sc_w, sc_h = get_screen_size()
    pag.moveTo(sc_w - 200, sc_h - 1)
    time.sleep(kindle_fullscreen_wait)
    # タイトルと保存先の取得
    title = get_title()
    base_save_folder = get_save_folder()
    if not base_save_folder:
        messagebox.showerror("エラー", "保存先フォルダが選択されていません")
        return
    # ダイアログ表示後、Kindleウィンドウにフォーカスを戻す
    ensure_kindle_focus(hwnd)
    time.sleep(0.5)  # フォーカスが確実に移るまで待機
    # 初期画像を取得して境界を検出（ウィンドウ領域のみ）
    img = capture_window(hwnd)
    img = np.array(img)
    imp = cv2.cvtColor(img, cv2.COLOR_RGB2BGR)
    lft, rht = find_content_boundaries(imp)
    # キャプチャを実行
    total_pages = capture_and_save_pages(lft, rht, title, hwnd)
    # 完了メッセージを表示
    messagebox.showinfo("完了", 
                       f"スクリーンショットの撮影が終了しました。\n"
                       f"合計 {total_pages} ページを保存しました。")
if __name__ == "__main__":
    main()