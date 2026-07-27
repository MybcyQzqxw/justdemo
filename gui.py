# -*- coding: utf-8 -*-
"""
翻唱歌曲批量学习工具 —— 图形界面。

在不改动 main.py 核心逻辑的前提下，包装为一个 GUI 窗口：
    1. 顶部：较大的文件选择区域，支持输入完整路径、打开资源管理器选择文件、拖放文件，支持多选。
    2. 中部：上传 / 学习 / 保存 三个按钮。
        - 上传：把选择区域中的文件复制到 origin 文件夹。
        - 学习：运行核心学习逻辑（等价于运行 main.py），把学习好的音频输出到 output 文件夹。
        - 保存：仅在“刚刚上传”的这批歌曲全部学习完成后才可点击；点击后选择目标文件夹，
          把这批歌曲对应的翻唱结果平铺复制过去（不包含 output 中其他历史结果）。
    3. 较大的终端输出区域：实时显示学习过程日志，并持续检查 output 目录中是否已包含
       本批次待学习歌曲对应的结果，学习完成时给出醒目提示。
    4. 底部：origin / convert / output 三个按钮，分别在系统文件资源管理器中打开对应目录。

打包为 exe 时使用项目根目录下的 favicon.ico 作为图标（打包命令见 README.md）。
"""

import os
import sys

# 某些情况下（尤其是 PyInstaller 打包的 --windowed/--noconsole 程序）sys.stdout /
# sys.stderr 可能为 None，而 main.py 在被 import 时就会执行 print，必须先兜底，
# 否则程序启动时会直接崩溃。
if sys.stdout is None:
    sys.stdout = open(os.devnull, "w")
if sys.stderr is None:
    sys.stderr = open(os.devnull, "w")

import html  # noqa: E402
import shutil  # noqa: E402
from PySide6 import QtCore, QtGui, QtWidgets  # noqa: E402

import main as core  # noqa: E402  (复用 main.py 中的核心学习逻辑)

# ========== 路径处理（兼容源码运行与 PyInstaller 打包后运行） ==========


def resource_path(relative_path):
    """获取打包后（PyInstaller）或源码运行时的资源文件绝对路径。"""
    base_path = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base_path, relative_path)


if getattr(sys, "frozen", False):
    # 打包为 exe 后，__file__ 指向的是临时解压目录，而不是 exe 所在目录，
    # 因此 origin/convert/output 必须显式指向 exe 所在目录，而不是使用 main.py 里的默认值。
    APP_DIR = os.path.dirname(sys.executable)
else:
    APP_DIR = os.path.dirname(os.path.abspath(__file__))

core.ORIGIN_DIR = os.path.join(APP_DIR, "origin")
core.CONVERT_DIR = os.path.join(APP_DIR, "convert")
core.OUTPUT_DIR = os.path.join(APP_DIR, "output")
core.CONFIG_FILE = os.path.join(APP_DIR, "server_config.json")
core.load_server_host()


class QtLogStream:
    """把 print 输出按行转发到 Qt 信号，用于在终端控件中实时显示。"""

    def __init__(self, signal):
        self._signal = signal
        self._buf = ""

    def write(self, text):
        self._buf += text
        while "\n" in self._buf:
            line, self._buf = self._buf.split("\n", 1)
            self._signal.emit(line)
        return len(text)

    def flush(self):
        pass


class LearnWorker(QtCore.QObject):
    """在后台线程中运行核心学习逻辑，避免阻塞界面。"""

    log = QtCore.Signal(str)
    finished = QtCore.Signal(bool)

    def run(self):
        old_stdout, old_stderr = sys.stdout, sys.stderr
        stream = QtLogStream(self.log)
        sys.stdout = stream
        sys.stderr = stream
        try:
            os.makedirs(core.ORIGIN_DIR, exist_ok=True)
            os.makedirs(core.CONVERT_DIR, exist_ok=True)
            os.makedirs(core.OUTPUT_DIR, exist_ok=True)

            if not core.check_services_available():
                print("\n请先启动上述未就绪的服务后再运行学习。")
                self.finished.emit(False)
                return

            songs = core.collect_songs()
            if not songs:
                print(f"\n未在 {core.ORIGIN_DIR} 中找到待学习的音频文件（支持：{', '.join(core.SUPPORTED_EXTENSIONS)}）。")
                self.finished.emit(True)
                return

            print(f"\n共发现 {len(songs)} 首待处理歌曲：{', '.join(name for name, _, _ in songs)}\n")

            success_count = skip_count = fail_count = 0
            for name, file_path, ext in songs:
                output_path = os.path.join(core.OUTPUT_DIR, f"{name}{core.OUTPUT_NAME_SUFFIX}.mp3")
                if os.path.exists(output_path):
                    print(f"[跳过] {name} -> 输出文件已存在")
                    skip_count += 1
                    continue
                try:
                    mp3_path = core.convert_to_mp3(name, file_path, ext)
                except RuntimeError as e:
                    print(f"[失败] {name} -> {e}")
                    fail_count += 1
                    continue

                if core.learn_song(name, mp3_path):
                    success_count += 1
                else:
                    fail_count += 1

            print(f"\n处理完成：成功 {success_count}，跳过 {skip_count}，失败 {fail_count}")
            self.finished.emit(True)
        except Exception as e:  # noqa: BLE001  (兜底，避免后台线程异常导致界面卡死)
            print(f"\n[异常] 学习过程出错：{e}")
            self.finished.emit(False)
        finally:
            sys.stdout, sys.stderr = old_stdout, old_stderr


class DropListWidget(QtWidgets.QListWidget):
    """支持拖放文件、多选的文件列表控件。"""

    filesDropped = QtCore.Signal(list)
    PLACEHOLDER_TEXT = "将文件拖放到此处"

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAcceptDrops(True)
        self.setSelectionMode(QtWidgets.QAbstractItemView.ExtendedSelection)
        self.setAlternatingRowColors(True)

    def dragEnterEvent(self, event):
        if event.mimeData().hasUrls():
            event.acceptProposedAction()
        else:
            super().dragEnterEvent(event)

    def dragMoveEvent(self, event):
        if event.mimeData().hasUrls():
            event.acceptProposedAction()
        else:
            super().dragMoveEvent(event)

    def dropEvent(self, event):
        if event.mimeData().hasUrls():
            paths = [url.toLocalFile() for url in event.mimeData().urls() if url.isLocalFile()]
            if paths:
                self.filesDropped.emit(paths)
            event.acceptProposedAction()
        else:
            super().dropEvent(event)

    def paintEvent(self, event):
        super().paintEvent(event)
        if self.count() > 0:
            return
        painter = QtGui.QPainter(self.viewport())
        painter.save()
        font = painter.font()
        font.setPointSize(18)
        painter.setFont(font)
        painter.setPen(QtGui.QColor("#a0a0a0"))
        painter.drawText(self.viewport().rect(), QtCore.Qt.AlignCenter, self.PLACEHOLDER_TEXT)
        painter.restore()


class MainWindow(QtWidgets.QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("JustDemo · 翻唱歌曲批量学习工具")
        self.resize(960, 780)
        self.setMinimumSize(760, 600)

        self.current_batch_names = []  # 最近一次“上传”的歌曲名（不含扩展名）
        self.batch_ready = False
        self.learn_thread = None
        self.learn_worker = None

        self._build_ui()

        os.makedirs(core.ORIGIN_DIR, exist_ok=True)
        os.makedirs(core.CONVERT_DIR, exist_ok=True)
        os.makedirs(core.OUTPUT_DIR, exist_ok=True)

        self.monitor_timer = QtCore.QTimer(self)
        self.monitor_timer.setInterval(1500)
        self.monitor_timer.timeout.connect(self.check_batch_status)
        self.monitor_timer.start()

        self.log("欢迎使用「翻唱歌曲批量学习工具」。请先选择文件并点击「上传」。")
        self.log(f"[配置] 当前服务地址：{core.SERVICE_HOST}（如需连接其他电脑上的服务，请在上方修改并保存）")

    # ---------- 界面搭建 ----------

    def _build_ui(self):
        central = QtWidgets.QWidget(self)
        self.setCentralWidget(central)
        root = QtWidgets.QVBoxLayout(central)

        # 0. 服务器地址设置：默认连接本机（127.0.0.1），如需使用另一台电脑上运行的
        # 1145/1160 服务，只需把该电脑的 IP 地址填在这里并保存即可。
        server_group = QtWidgets.QGroupBox("服务地址（1145 / 1160 所在电脑）")
        server_layout = QtWidgets.QHBoxLayout(server_group)
        server_layout.addWidget(QtWidgets.QLabel("IP 地址："))
        self.server_host_edit = QtWidgets.QLineEdit(core.SERVICE_HOST)
        self.server_host_edit.setPlaceholderText("默认 127.0.0.1（本机）；连接他人电脑请填对方局域网/公网 IP")
        self.server_host_edit.returnPressed.connect(self.on_save_server_host)
        save_host_btn = QtWidgets.QPushButton("保存并使用")
        save_host_btn.clicked.connect(self.on_save_server_host)
        server_layout.addWidget(self.server_host_edit, 1)
        server_layout.addWidget(save_host_btn)
        root.addWidget(server_group)

        # 1. 文件选择区域
        file_group = QtWidgets.QGroupBox("文件选择（支持输入完整路径 / 浏览选择 / 拖放，可多选）")
        file_layout = QtWidgets.QVBoxLayout(file_group)

        path_row = QtWidgets.QHBoxLayout()
        self.path_edit = QtWidgets.QLineEdit()
        self.path_edit.setPlaceholderText("在此输入文件完整路径，多个路径用分号 ; 分隔，回车或点击“添加路径”")
        self.path_edit.returnPressed.connect(self.on_add_path_clicked)
        add_path_btn = QtWidgets.QPushButton("添加路径")
        add_path_btn.clicked.connect(self.on_add_path_clicked)
        browse_btn = QtWidgets.QPushButton("浏览...")
        browse_btn.clicked.connect(self.on_browse_clicked)
        path_row.addWidget(self.path_edit, 1)
        path_row.addWidget(add_path_btn)
        path_row.addWidget(browse_btn)
        file_layout.addLayout(path_row)

        self.file_list = DropListWidget()
        self.file_list.filesDropped.connect(self.add_paths)
        self.file_list.setMinimumHeight(220)
        file_layout.addWidget(self.file_list, 1)

        list_btn_row = QtWidgets.QHBoxLayout()
        remove_btn = QtWidgets.QPushButton("移除选中")
        remove_btn.clicked.connect(self.on_remove_selected)
        clear_btn = QtWidgets.QPushButton("清空列表")
        clear_btn.clicked.connect(self.on_clear_list)
        list_btn_row.addStretch(1)
        list_btn_row.addWidget(remove_btn)
        list_btn_row.addWidget(clear_btn)
        file_layout.addLayout(list_btn_row)

        root.addWidget(file_group, 3)

        # 2. 上传 / 学习 / 保存
        action_row = QtWidgets.QHBoxLayout()
        action_font = QtGui.QFont()
        action_font.setPointSize(11)
        action_font.setBold(True)

        self.upload_btn = QtWidgets.QPushButton("上传")
        self.learn_btn = QtWidgets.QPushButton("学习")
        self.save_btn = QtWidgets.QPushButton("保存")
        for btn in (self.upload_btn, self.learn_btn, self.save_btn):
            btn.setMinimumHeight(44)
            btn.setFont(action_font)
            action_row.addWidget(btn)

        # 三个主按钮使用较浅的颜色区分，避免整体界面过于单调
        button_style_template = (
            "QPushButton {{ background-color: {normal}; border: 1px solid {border}; border-radius: 4px; }}"
            "QPushButton:hover:!disabled {{ background-color: {hover}; }}"
            "QPushButton:disabled {{ background-color: #e0e0e0; color: #a0a0a0; border-color: #cccccc; }}"
        )
        self.upload_btn.setStyleSheet(
            button_style_template.format(normal="#cde8ff", hover="#b7dcff", border="#8fc4f2")
        )
        self.learn_btn.setStyleSheet(
            button_style_template.format(normal="#d4f5d4", hover="#bdedbd", border="#96d696")
        )
        self.save_btn.setStyleSheet(
            button_style_template.format(normal="#fff6c2", hover="#ffef9e", border="#e6d27a")
        )

        self.save_btn.setEnabled(False)
        self.upload_btn.clicked.connect(self.on_upload)
        self.learn_btn.clicked.connect(self.on_learn)
        self.save_btn.clicked.connect(self.on_save)

        root.addLayout(action_row)

        # 3. 终端输出
        terminal_group = QtWidgets.QGroupBox("运行日志")
        terminal_layout = QtWidgets.QVBoxLayout(terminal_group)
        self.terminal = QtWidgets.QTextEdit()
        self.terminal.setReadOnly(True)
        self.terminal.setMinimumHeight(260)
        mono_font = QtGui.QFont("Consolas")
        mono_font.setStyleHint(QtGui.QFont.Monospace)
        mono_font.setPointSize(10)
        self.terminal.setFont(mono_font)
        self.terminal.setStyleSheet("background-color: #1e1e1e; color: #d4d4d4;")
        terminal_layout.addWidget(self.terminal)
        root.addWidget(terminal_group, 4)

        # 4. origin / convert / output
        folder_row = QtWidgets.QHBoxLayout()
        origin_btn = QtWidgets.QPushButton("origin")
        convert_btn = QtWidgets.QPushButton("convert")
        output_btn = QtWidgets.QPushButton("output")
        origin_btn.clicked.connect(lambda: self.open_folder(core.ORIGIN_DIR))
        convert_btn.clicked.connect(lambda: self.open_folder(core.CONVERT_DIR))
        output_btn.clicked.connect(lambda: self.open_folder(core.OUTPUT_DIR))
        for btn in (origin_btn, convert_btn, output_btn):
            btn.setMinimumHeight(34)
            folder_row.addWidget(btn)
        root.addLayout(folder_row)

    # ---------- 日志 ----------

    def log(self, text):
        self.terminal.append(text)
        bar = self.terminal.verticalScrollBar()
        bar.setValue(bar.maximum())

    def log_banner(self, text, level="success"):
        # 成功提示用绿色；只有出错时才使用黄色/红色，避免让人误以为出错了
        colors = {
            "success": ("#c8f7c5", "#0b6b0b"),
            "warning": ("#ffd600", "#000000"),
            "error": ("#ff8a80", "#4a0000"),
        }
        background, foreground = colors.get(level, colors["success"])
        safe_text = html.escape(text)
        banner_html = (
            '<div style="background-color:{bg}; color:{fg}; font-weight:bold; '
            'padding:4px;">{text}</div>'
        ).format(bg=background, fg=foreground, text=safe_text)
        self.terminal.append(banner_html)
        bar = self.terminal.verticalScrollBar()
        bar.setValue(bar.maximum())

    # ---------- 文件选择区域 ----------

    def add_paths(self, paths):
        existing = {self.file_list.item(i).text() for i in range(self.file_list.count())}
        added = 0
        for p in paths:
            p = p.strip().strip('"')
            if not p:
                continue
            if not os.path.isfile(p):
                self.log(f"[提示] 路径不存在或不是文件，已忽略：{p}")
                continue
            if p in existing:
                continue
            self.file_list.addItem(p)
            existing.add(p)
            added += 1
        if added:
            self.log(f"[文件选择] 已添加 {added} 个文件，当前共 {self.file_list.count()} 个待上传文件")

    def on_add_path_clicked(self):
        text = self.path_edit.text()
        if not text.strip():
            return
        parts = text.replace("\n", ";").split(";")
        self.add_paths(parts)
        self.path_edit.clear()

    def on_browse_clicked(self):
        files, _ = QtWidgets.QFileDialog.getOpenFileNames(
            self,
            "选择要上传的文件（可多选）",
            "",
            "音频/视频文件 (*.mp3 *.wav *.flac *.ogg *.mp4);;所有文件 (*.*)",
        )
        if files:
            self.add_paths(files)

    def on_remove_selected(self):
        for item in self.file_list.selectedItems():
            self.file_list.takeItem(self.file_list.row(item))

    def on_clear_list(self):
        self.file_list.clear()

    # ---------- 服务地址 ----------

    def on_save_server_host(self):
        host = self.server_host_edit.text().strip()
        core.save_server_host(host)
        self.server_host_edit.setText(core.SERVICE_HOST)
        self.log(f"[配置] 已保存服务地址：{core.SERVICE_HOST}，后续「学习」将连接该地址的 1145/1160 服务")

    # ---------- 上传 ----------

    def on_upload(self):
        total = self.file_list.count()
        if total == 0:
            QtWidgets.QMessageBox.warning(self, "提示", "请先选择要上传的文件")
            return

        os.makedirs(core.ORIGIN_DIR, exist_ok=True)
        batch_names = []
        copied = 0
        for i in range(total):
            src = self.file_list.item(i).text()
            if not os.path.isfile(src):
                self.log(f"[上传] 跳过不存在的文件：{src}")
                continue
            filename = os.path.basename(src)
            name, ext = os.path.splitext(filename)
            if ext.lower() not in core.SUPPORTED_EXTENSIONS:
                self.log(f"[上传] 跳过不支持的格式：{filename}")
                continue
            try:
                dest = os.path.join(core.ORIGIN_DIR, filename)
                shutil.copy2(src, dest)
                batch_names.append(name)
                copied += 1
                self.log(f"[上传] 已复制到 origin：{filename}")
            except OSError as e:
                self.log(f"[上传] 复制失败：{filename} -> {e}")

        if copied == 0:
            self.log("[上传] 没有成功上传任何文件")
            return

        self.current_batch_names = batch_names
        self.batch_ready = False
        self.save_btn.setEnabled(False)
        self.log(f"[上传] 完成，共 {copied} 个文件，可以点击「学习」开始处理")

    # ---------- 学习 ----------

    def on_learn(self):
        if self.learn_thread is not None:
            QtWidgets.QMessageBox.information(self, "提示", "正在学习中，请稍候")
            return

        self.learn_btn.setEnabled(False)
        self.upload_btn.setEnabled(False)

        self.learn_thread = QtCore.QThread(self)
        self.learn_worker = LearnWorker()
        self.learn_worker.moveToThread(self.learn_thread)
        self.learn_thread.started.connect(self.learn_worker.run)
        self.learn_worker.log.connect(self.log)
        self.learn_worker.finished.connect(self.on_learn_finished)
        self.learn_worker.finished.connect(self.learn_thread.quit)
        self.learn_thread.finished.connect(self._cleanup_learn_thread)
        self.learn_thread.start()

    def on_learn_finished(self, ok):
        self.learn_btn.setEnabled(True)
        self.upload_btn.setEnabled(True)
        if ok:
            self.log("[学习] 本轮处理已结束")
        else:
            self.log("[学习] 本轮处理未能正常完成，请检查上方日志")
        # 学习结束后立即检查一次批次状态，尽快给出提示
        self.check_batch_status()

    def _cleanup_learn_thread(self):
        self.learn_worker = None
        self.learn_thread = None

    # ---------- 学习完成状态监控 ----------

    def check_batch_status(self):
        if not self.current_batch_names:
            return

        missing = [
            name
            for name in self.current_batch_names
            if not os.path.isfile(os.path.join(core.OUTPUT_DIR, f"{name}{core.OUTPUT_NAME_SUFFIX}.mp3"))
        ]
        ready = len(missing) == 0

        if ready and not self.batch_ready:
            self.batch_ready = True
            self.save_btn.setEnabled(True)
            self.log_banner("★★★ 本批次歌曲已全部学习完成，可以点击「保存」了！★★★")
        elif not ready and self.batch_ready:
            self.batch_ready = False
            self.save_btn.setEnabled(False)

    # ---------- 保存 ----------

    def on_save(self):
        if not self.current_batch_names or not self.batch_ready:
            return

        folder = QtWidgets.QFileDialog.getExistingDirectory(self, "选择保存目录")
        if not folder:
            return

        copied = 0
        for name in self.current_batch_names:
            src = os.path.join(core.OUTPUT_DIR, f"{name}{core.OUTPUT_NAME_SUFFIX}.mp3")
            if os.path.isfile(src):
                try:
                    dest = os.path.join(folder, os.path.basename(src))
                    shutil.copy2(src, dest)
                    copied += 1
                    self.log(f"[保存] {os.path.basename(src)} -> {folder}")
                except OSError as e:
                    self.log(f"[保存] 复制失败：{os.path.basename(src)} -> {e}")

        self.log(f"[保存] 完成，共 {copied} 个文件已保存到：{folder}")

    # ---------- 打开文件夹 ----------

    def open_folder(self, path):
        os.makedirs(path, exist_ok=True)
        os.startfile(path)  # noqa: S606  (仅在 Windows 上运行)

    # ---------- 关闭窗口 ----------

    def closeEvent(self, event):
        if self.learn_thread is not None:
            reply = QtWidgets.QMessageBox.question(
                self,
                "确认退出",
                "学习任务仍在进行中，确定要退出吗？",
                QtWidgets.QMessageBox.Yes | QtWidgets.QMessageBox.No,
                QtWidgets.QMessageBox.No,
            )
            if reply != QtWidgets.QMessageBox.Yes:
                event.ignore()
                return
        event.accept()


def main():
    app = QtWidgets.QApplication(sys.argv)
    icon_path = resource_path("favicon.ico")
    if os.path.isfile(icon_path):
        app.setWindowIcon(QtGui.QIcon(icon_path))

    window = MainWindow()
    if os.path.isfile(icon_path):
        window.setWindowIcon(QtGui.QIcon(icon_path))
    window.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
