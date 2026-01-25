
# 必要なライブラリのインポート
import pyautogui as pag
import os, os.path as osp
import datetime, time
from PIL import ImageGrab
from tkinter import messagebox, simpledialog, filedialog
import cv2
import numpy as np
import subprocess

# グローバル変数の設定
kindle_window_title = 'Kindle'  # Kindle for Macのウィンドウタイトル
page_change_key = 'right'      # 次のページへ移動するキー
kindle_fullscreen_wait = 5     # フルスクリーン後の待機時間(秒)
l_margin = 1                   # 左側マージン
r_margin = 1                   # 右側マージン
waitsec = 0.15                 # キー押下後の待機時間(秒)

def find_kindle_window():
    """
    Kindleウィンドウを検索してウィンドウ情報を返す関数（macOS用）
    Returns:
        window_info: ウィンドウ情報の辞書。見つからない場合はNone
    """
    try:
        # AppleScriptでウィンドウを検索
        script = f'''
        tell application "System Events"
            set appList to every application process whose name contains "Kindle"
            repeat with appProc in appList
                set windowList to every window of appProc
                repeat with win in windowList
                    set winTitle to name of win
                    if winTitle contains "{kindle_window_title}" then
                        return {{winTitle, name of appProc}}
                    end if
                end repeat
            end repeat
        end tell
        return {{"", ""}}
        '''
        result = subprocess.run(
            ['osascript', '-e', script],
            capture_output=True,
            text=True,
            check=True
        )
        output = result.stdout.strip()
        if output and output != '{"", ""}':
            # ウィンドウが見つかった場合
            return {'title': output.split(',')[0].strip(), 'app': output.split(',')[1].strip()}
    except subprocess.CalledProcessError:
        pass
    except Exception as e:
        print(f"ウィンドウ検索エラー: {e}")
    return None

def setup_kindle_window(window_info):
    """
    Kindleウィンドウを前面に表示しフォーカスを設定（macOS用）
    Args:
        window_info: ウィンドウ情報の辞書
    """
    try:
        app_name = window_info.get('app', 'Kindle')
        # AppleScriptでウィンドウをアクティベート
        script = f'''
        tell application "{app_name}"
            activate
        end tell
        tell application "System Events"
            tell process "{app_name}"
                set frontmost to true
            end tell
        end tell
        '''
        subprocess.run(['osascript', '-e', script], check=True)
        time.sleep(1)
        
        # ウィンドウをクリックしてフォーカスを確実に設定
        # macOSでは左上の位置をクリック
        pag.moveTo(60, 10)
        pag.click()
        time.sleep(1)
    except Exception as e:
        print(f"ウィンドウ設定エラー: {e}")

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

def capture_and_save_pages(lft, rht, title):
    """
    ページをキャプチャして保存
    Args:
        lft: 左端の位置
        rht: 右端の位置
        title: 保存時のタイトル
    Returns:
        page - 1: 保存したページ数
    """
    # 画面サイズ取得と初期化
    sc_h, _ = get_screen_size()
    old = np.zeros((sc_h, rht-lft, 3), np.uint8)
    page = 1
    # 保存先フォルダの設定
    cd = os.getcwd()
    os.mkdir(osp.join(base_save_folder, title))
    os.chdir(osp.join(base_save_folder, title))
    while True:
        # ファイル名設定と時間計測開始
        filename = f"{page:03d}.png"
        start = time.perf_counter()
        while True:
            # ページめくり後の待機
            time.sleep(waitsec)
            # スクリーンショット取得と処理
            s = ImageGrab.grab()
            s = np.array(s)
            ss = cv2.cvtColor(s, cv2.COLOR_RGB2BGR)
            ss = ss[:, lft: rht]
            # ページめくり完了を確認
            if not np.array_equal(old, ss):
                break
            # タイムアウト処理
            if time.perf_counter() - start > 5.0:
                os.chdir(cd)
                return page - 1
        # 画像保存と次ページへ
        cv2.imwrite(filename, ss)
        old = ss
        print(f'Page: {page}, {ss.shape}, {time.perf_counter() - start:.2f} sec')
        page += 1
        pag.keyDown(page_change_key)

def main():
    """メイン処理"""
    global base_save_folder
    # Kindleウィンドウを探索
    window_info = find_kindle_window()
    if window_info is None:
        messagebox.showerror("エラー", "Kindleが見つかりません")
        return
    # ウィンドウの設定
    setup_kindle_window(window_info)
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
    # 初期画像を取得して境界を検出
    img = ImageGrab.grab()
    img = np.array(img)
    imp = cv2.cvtColor(img, cv2.COLOR_RGB2BGR)
    lft, rht = find_content_boundaries(imp)
    # キャプチャを実行
    total_pages = capture_and_save_pages(lft, rht, title)
    # 完了メッセージを表示
    messagebox.showinfo("完了", 
                       f"スクリーンショットの撮影が終了しました。\n"
                       f"合計 {total_pages} ページを保存しました。")

if __name__ == "__main__":
    main()

