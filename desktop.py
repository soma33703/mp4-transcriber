"""Windows desktop entry point. All recognition runs on this computer."""
import logging
import os
import sys
import threading
from pathlib import Path

# pythonw starts without a console. Libraries may still write progress to stderr.
LOG = Path(os.environ.get("LOCALAPPDATA", ".")) / "Ototsuzuri" / "desktop.log"
LOG.parent.mkdir(parents=True, exist_ok=True)
if sys.stderr is None:
    sys.stderr = open(LOG, "a", encoding="utf-8")
if sys.stdout is None:
    sys.stdout = sys.stderr

import wx


class Window(wx.Frame):
    def __init__(self):
        super().__init__(None, title="音綴り — MP3文字起こし", size=(680, 530))
        panel = wx.Panel(self)
        layout = wx.BoxSizer(wx.VERTICAL)
        self.picker = wx.FilePickerCtrl(panel, message="MP3を選択", wildcard="MP3 (*.mp3)|*.mp3",
                                        style=wx.FLP_OPEN | wx.FLP_FILE_MUST_EXIST | wx.FLP_USE_TEXTCTRL)
        self.language = wx.Choice(panel, choices=["日本語", "自動判定", "英語"])
        self.language.SetSelection(0)
        self.start = wx.Button(panel, label="文字起こしを開始")
        self.status = wx.StaticText(panel, label="200 MiB・30分以内のMP3を選んでください。")
        self.text = wx.TextCtrl(panel, style=wx.TE_MULTILINE | wx.TE_READONLY)
        self.save = wx.Button(panel, label="TXTで保存")
        self.save.Disable()
        for widget in (wx.StaticText(panel, label="音声ファイル"), self.picker,
                       wx.StaticText(panel, label="音声の言語"), self.language, self.start,
                       self.status, self.text, self.save):
            layout.Add(widget, int(widget is self.text), wx.EXPAND | wx.ALL, 6)
        panel.SetSizer(layout)
        self.SetMinSize((440, 390))
        self.start.Bind(wx.EVT_BUTTON, self.begin)
        self.save.Bind(wx.EVT_BUTTON, self.export)
        self.Centre()

    def begin(self, _event):
        path = Path(self.picker.GetPath())
        if not path.is_file() or path.suffix.lower() != ".mp3":
            wx.MessageBox("MP3ファイルを選んでください。", "音綴り", parent=self)
            return
        self.current_file = path
        for control in (self.start, self.save, self.picker, self.language):
            control.Disable()
        self.text.Clear()
        self.status.SetLabel("音声認識を起動しています…")
        language = ["ja", None, "en"][self.language.GetSelection()]
        threading.Thread(target=self.run_job, args=(path, language), daemon=True).start()

    def run_job(self, path, language):
        try:
            from recognition import recognize
            def notify(message, progress):
                wx.CallAfter(self.status.SetLabel, f"{message} {progress}%" if progress else message)
            rows, _ = recognize(path, language, notify)
            lines = []
            for row in rows:
                minutes, seconds = divmod(int(row["start"]), 60)
                lines.append(f"[{minutes:02}:{seconds:02}] {row['text']}")
            wx.CallAfter(self.finish, "\n".join(lines), "完了しました。" if lines else "話し声を検出できませんでした。")
        except Exception as exc:
            logging.exception("Recognition failed")
            wx.CallAfter(self.finish, "", f"処理に失敗しました。{exc}")

    def finish(self, result, message):
        self.text.SetValue(result)
        self.status.SetLabel(message)
        self.status.Wrap(self.GetClientSize().width - 30)
        self.GetChildren()[0].Layout()
        for control in (self.start, self.picker, self.language):
            control.Enable()
        self.save.Enable(bool(result))

    def export(self, _event):
        with wx.FileDialog(self, "文字起こしを保存", defaultFile=self.current_file.stem + ".txt",
                           wildcard="テキスト (*.txt)|*.txt",
                           style=wx.FD_SAVE | wx.FD_OVERWRITE_PROMPT) as dialog:
            if dialog.ShowModal() == wx.ID_OK:
                try:
                    Path(dialog.GetPath()).write_text(self.text.GetValue(), encoding="utf-8-sig")
                except OSError as exc:
                    wx.MessageBox(str(exc), "保存できませんでした", parent=self)


if __name__ == "__main__":
    app = wx.App(False)
    Window().Show()
    app.MainLoop()
