# 音綴り · MP3文字起こし

MP3の話し声を日本語・英語・言語自動判定で書き起こし、タイムスタンプ付きのTXTを保存できます。Windows版とWeb版は同じ faster-whisper の多言語 small モデル、CPU int8、音声区間検出を使います。入力は1ファイル200 MiB・30分までです。

## Windowsで使う

1. [最新版の Ototsuzuri.exe をダウンロード](https://github.com/soma33703/mp4-transcriber/releases/latest/download/Ototsuzuri.exe)してダブルクリックします。Windows 10/11 x64 用です。
2. ファイル選択欄でMP3を選び、言語を指定して「文字起こしを開始」を押します。
3. 結果を確認して「TXTで保存」を押します。

音声認識はPC上で行います。初回はアプリの実行環境を展開し、最初の文字起こし時にモデル（約500 MB）をダウンロードします。PythonやFFmpegの個別インストールは不要です。起動時にDLL不足と表示された場合は、[Microsoft Visual C++ 再頒布可能パッケージ（x64）](https://aka.ms/vs/17/release/vc_redist.x64.exe)をインストールしてください。起動エラーのログは `%LOCALAPPDATA%\Ototsuzuri\desktop.log` に保存します。

## Web版を手元で起動

Python 3.11〜3.12 で次を実行し、http://127.0.0.1:3000 を開いてください。

```sh
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python app.py
```

Windows PowerShellでは仮想環境を `.\.venv\Scripts\Activate.ps1` で有効化します。MP3を選んで「文字起こしを開始」を押し、完了までページを開いておいてください。アップロードした一時ファイルは処理後に削除し、結果はサーバーのメモリに1時間保持します。

## Windows版のビルド

Python 3.12（pipを含む）と Go 1.22 以降を用意し、リポジトリ直下で `python windows/build.py build` を実行します。Windows用CPythonと依存ライブラリを取得して、`build/Ototsuzuri.exe` を生成します。
