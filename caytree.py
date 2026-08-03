import sys
import subprocess
import os
import json
import platform
from datetime import datetime
from PyQt6.QtWidgets import (QApplication, QMainWindow, QWidget, QVBoxLayout,
                             QHBoxLayout, QToolBar, QListWidget, QListWidgetItem,
                             QTableWidget, QTableWidgetItem, QSplitter, QLabel,
                             QFrame, QSizePolicy, QDialog, QLineEdit, QPushButton,
                             QFileDialog, QMessageBox, QHeaderView, QRadioButton,
                             QButtonGroup, QStackedWidget, QStyledItemDelegate,
                             QProgressDialog, QMenu, QToolButton, QAbstractItemView,
                             QTextEdit)
from PyQt6.QtGui import QAction, QPainter, QColor, QPen, QBrush, QFont, QIcon, QPixmap
from PyQt6.QtCore import Qt, QSize, QRectF

CONFIG_DIR = os.path.expanduser("~/.config/caytree")
CONFIG_FILE = os.path.join(CONFIG_DIR, "config.json")

# Stili predefiniti in palette scura
STYLE_BASE_LIST = "background-color: #141414; color: #FFFFFF;"
STYLE_ACTIVE_LIST = "background-color: #212121; color: #FFFFFF; border: 1px solid #333333;"

STYLE_BASE_TABLE = "background-color: #141414; color: #FFFFFF; gridline-color: #2a2a2a;"
STYLE_ACTIVE_TABLE = "background-color: #212121; color: #FFFFFF; gridline-color: #333333; border: 1px solid #333333;"

def load_config():
    if os.path.exists(CONFIG_FILE):
        try:
            with open(CONFIG_FILE, "r") as f:
                return json.load(f)
        except Exception:
            return {"repos": [], "last_repo": "", "toolbar_area": Qt.ToolBarArea.TopToolBarArea.value}
    return {"repos": [], "last_repo": "", "toolbar_area": Qt.ToolBarArea.TopToolBarArea.value}

def save_config(data):
    os.makedirs(CONFIG_DIR, exist_ok=True)
    try:
        with open(CONFIG_FILE, "w") as f:
            json.dump(data, f, indent=4)
    except Exception as e:
        print(f"Errore nel salvataggio della configurazione: {e}")

def generate_app_icon():
    pixmap = QPixmap(64, 64)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)

    # Sfondo cerchio scuro
    painter.setBrush(QBrush(QColor("#1e1e1e")))
    painter.setPen(QPen(QColor("#333333"), 2))
    painter.drawEllipse(2, 2, 60, 60)

    # Tronco
    painter.setPen(QPen(QColor("#4caf50"), 3))
    painter.drawLine(32, 50, 32, 18)

    # Rami
    painter.drawLine(32, 40, 20, 28)
    painter.drawLine(32, 32, 44, 20)

    # Nodi/Commit
    painter.setBrush(QBrush(QColor("#007ACC")))
    painter.setPen(QPen(Qt.GlobalColor.white, 1.5))
    painter.drawEllipse(16, 24, 8, 8)
    painter.drawEllipse(40, 16, 8, 8)

    painter.setBrush(QBrush(QColor("#4caf50")))
    painter.drawEllipse(28, 14, 8, 8)

    painter.end()
    return QIcon(pixmap)


class NumericTableWidgetItem(QTableWidgetItem):
    def __lt__(self, other):
        val_self = self.data(Qt.ItemDataRole.UserRole)
        val_other = other.data(Qt.ItemDataRole.UserRole)
        if val_self is not None and val_other is not None:
            return val_self < val_other
        return super().__lt__(other)


class CommitGraphDelegate(QStyledItemDelegate):
    COLORS = [
        QColor("#007ACC"), QColor("#D16969"), QColor("#6A9955"),
        QColor("#D7BA7D"), QColor("#C586C0"), QColor("#4EC9B0")
    ]

    def paint(self, painter: QPainter, option, index):
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setClipRect(option.rect)

        raw_graph_data = index.data(Qt.ItemDataRole.UserRole)
        if not raw_graph_data:
            painter.restore()
            super().paint(painter, option, index)
            return

        rect = option.rect
        col_width = 16
        center_y = rect.top() + rect.height() / 2

        lines = raw_graph_data.get("graph_str", "")
        has_node = "*" in lines
        col_idx = max(0, lines.find("*")) if has_node else 0

        color = self.COLORS[col_idx % len(self.COLORS)]
        painter.setPen(QPen(color, 2))
        
        line_x = rect.left() + col_idx * col_width + col_width / 2
        if line_x < rect.right():
            painter.drawLine(int(line_x), int(rect.top()),
                             int(line_x), int(rect.bottom()))

        if has_node and line_x < rect.right():
            radius = 4
            painter.setBrush(QBrush(color))
            painter.setPen(QPen(Qt.GlobalColor.white, 1.5))
            painter.drawEllipse(QRectF(line_x - radius, center_y - radius, radius * 2, radius * 2))

        painter.restore()


class CloneDialog(QDialog):
    def __init__(self, parent=None, config=None):
        super().__init__(parent)
        self.setWindowTitle("Clone Repository")
        self.setMinimumWidth(500)
        self.config = config or {}

        layout = QVBoxLayout()

        layout.addWidget(QLabel("Repository URL (HTTPS o SSH):"))
        self.url_input = QLineEdit()
        self.url_input.setPlaceholderText("https://github.com/user/repo.git oppure git@github.com:user/repo.git")
        self.url_input.textChanged.connect(self.detect_protocol)
        layout.addWidget(self.url_input)

        layout.addWidget(QLabel("Destination Path:"))
        path_layout = QHBoxLayout()
        self.path_input = QLineEdit()
        btn_browse = QPushButton("Browse...")
        btn_browse.clicked.connect(self.browse_folder)
        path_layout.addWidget(self.path_input)
        path_layout.addWidget(btn_browse)
        layout.addLayout(path_layout)

        layout.addWidget(QLabel("Metodo di Autenticazione:"))
        auth_type_layout = QHBoxLayout()
        self.radio_https = QRadioButton("HTTPS (User/Token)")
        self.radio_ssh = QRadioButton("Chiave SSH")
        self.radio_https.setChecked(True)
        
        self.auth_group = QButtonGroup(self)
        self.auth_group.addButton(self.radio_https)
        self.auth_group.addButton(self.radio_ssh)
        
        auth_type_layout.addWidget(self.radio_https)
        auth_type_layout.addWidget(self.radio_ssh)
        auth_type_layout.addStretch()
        layout.addLayout(auth_type_layout)

        self.auth_stack = QStackedWidget()

        page_https = QWidget()
        layout_https = QVBoxLayout()
        layout_https.setContentsMargins(0, 0, 0, 0)
        self.user_input = QLineEdit()
        self.user_input.setText(self.config.get("https_user", ""))
        self.pass_input = QLineEdit()
        self.pass_input.setText(self.config.get("https_pass", ""))
        self.pass_input.setEchoMode(QLineEdit.EchoMode.Password)
        
        layout_https.addWidget(QLabel("Username / PAT:"))
        layout_https.addWidget(self.user_input)
        layout_https.addWidget(QLabel("Password / Token:"))
        layout_https.addWidget(self.pass_input)
        page_https.setLayout(layout_https)

        page_ssh = QWidget()
        layout_ssh = QVBoxLayout()
        layout_ssh.setContentsMargins(0, 0, 0, 0)
        
        ssh_key_layout = QHBoxLayout()
        self.ssh_key_input = QLineEdit()
        saved_ssh = self.config.get("ssh_key", "")
        if saved_ssh and os.path.exists(saved_ssh):
            self.ssh_key_input.setText(saved_ssh)
        else:
            default_ssh = os.path.expanduser("~/.ssh/id_ed25519")
            if not os.path.exists(default_ssh):
                default_ssh = os.path.expanduser("~/.ssh/id_rsa")
            self.ssh_key_input.setText(default_ssh if os.path.exists(default_ssh) else "")

        btn_browse_ssh = QPushButton("Sfoglia...")
        btn_browse_ssh.clicked.connect(self.browse_ssh_key)
        ssh_key_layout.addWidget(self.ssh_key_input)
        ssh_key_layout.addWidget(btn_browse_ssh)

        layout_ssh.addWidget(QLabel("Percorso Chiave Privata SSH:"))
        layout_ssh.addLayout(ssh_key_layout)
        page_ssh.setLayout(layout_ssh)

        self.auth_stack.addWidget(page_https)
        self.auth_stack.addWidget(page_ssh)
        layout.addWidget(self.auth_stack)

        self.radio_https.toggled.connect(lambda: self.auth_stack.setCurrentIndex(0))
        self.radio_ssh.toggled.connect(lambda: self.auth_stack.setCurrentIndex(1))

        btn_layout = QHBoxLayout()
        btn_clone = QPushButton("Clone")
        btn_clone.clicked.connect(self.accept)
        btn_cancel = QPushButton("Annulla")
        btn_cancel.clicked.connect(self.reject)
        btn_layout.addStretch()
        btn_layout.addWidget(btn_clone)
        btn_layout.addWidget(btn_cancel)
        layout.addLayout(btn_layout)

        self.setLayout(layout)

    def detect_protocol(self, text):
        if text.startswith("git@") or "ssh://" in text:
            self.radio_ssh.setChecked(True)
        elif text.startswith("https://") or text.startswith("http://"):
            self.radio_https.setChecked(True)

    def browse_folder(self):
        folder = QFileDialog.getExistingDirectory(self, "Seleziona Cartella Destinazione")
        if folder:
            self.path_input.setText(folder)

    def browse_ssh_key(self):
        key_file, _ = QFileDialog.getOpenFileName(
            self, "Seleziona Chiave Privata SSH", os.path.expanduser("~/.ssh"), "All Files (*)"
        )
        if key_file:
            self.ssh_key_input.setText(key_file)

    def get_data(self):
        return {
            "url": self.url_input.text().strip(),
            "path": self.path_input.text().strip(),
            "auth_type": "ssh" if self.radio_ssh.isChecked() else "https",
            "user": self.user_input.text().strip(),
            "pass": self.pass_input.text().strip(),
            "ssh_key": self.ssh_key_input.text().strip()
        }


class CayTree(QMainWindow):
    def __init__(self):
        super().__init__()

        self.setWindowTitle("CayTree (Git)")
        self.setGeometry(100, 100, 1200, 800)
        self.setAcceptDrops(True)

        app_icon = generate_app_icon()
        self.setWindowIcon(app_icon)

        self.current_repo_path = None
        self.config = load_config()

        self.init_toolbar()
        self.init_main_body()
        self.statusBar().showMessage("Pronto")

        saved_area = self.config.get("toolbar_area", Qt.ToolBarArea.TopToolBarArea.value)
        self.addToolBar(Qt.ToolBarArea(saved_area), self.toolbar)

        last_repo = self.config.get("last_repo", "")
        if last_repo and os.path.exists(last_repo):
            self.open_local_repository(last_repo, silent_init=True)

    def init_toolbar(self):
        self.toolbar = QToolBar("Main Toolbar")
        self.toolbar.setObjectName("MainToolBar")
        self.toolbar.setIconSize(QSize(24, 24))
        self.toolbar.setMovable(True)
        self.toolbar.setAllowedAreas(
            Qt.ToolBarArea.LeftToolBarArea | Qt.ToolBarArea.TopToolBarArea |
            Qt.ToolBarArea.RightToolBarArea | Qt.ToolBarArea.BottomToolBarArea
        )

        self.btn_clone_tool = QToolButton(self)
        self.btn_clone_tool.setText("Clone / Open")
        self.btn_clone_tool.setPopupMode(QToolButton.ToolButtonPopupMode.MenuButtonPopup)
        self.btn_clone_tool.clicked.connect(self.open_local_folder_dialog)
        
        self.menu_recent_repos = QMenu(self)
        self.btn_clone_tool.setMenu(self.menu_recent_repos)
        self.update_recent_repos_menu()

        self.toolbar.addWidget(self.btn_clone_tool)
        self.toolbar.addSeparator()

        action_pull = QAction("Pull", self)
        action_pull.triggered.connect(self.execute_git_pull)
        self.toolbar.addAction(action_pull)

        action_push = QAction("Push", self)
        action_push.triggered.connect(self.execute_git_push)
        self.toolbar.addAction(action_push)

        action_fetch = QAction("Fetch", self)
        action_fetch.triggered.connect(self.execute_git_fetch)
        self.toolbar.addAction(action_fetch)

        action_branch = QAction("Branch", self)
        self.toolbar.addAction(action_branch)

        action_merge = QAction("Merge", self)
        self.toolbar.addAction(action_merge)

        action_stash = QAction("Stash", self)
        self.toolbar.addAction(action_stash)

        self.toolbar.addSeparator()

        action_filemanager = QAction("Trova in File Manager", self)
        action_filemanager.triggered.connect(self.open_file_manager)
        self.toolbar.addAction(action_filemanager)

        self.addToolBar(Qt.ToolBarArea.TopToolBarArea, self.toolbar)

    def log_message(self, text, is_error=False):
        now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        prefix = "[ERR]" if is_error else "[INFO]"
        self.log_console.append(f"[{now_str}] {prefix} {text}")
        self.log_console.verticalScrollBar().setValue(self.log_console.verticalScrollBar().maximum())

    def log_git_command(self, cmd, stdout="", stderr=""):
        now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        cmd_str = " ".join(cmd) if isinstance(cmd, list) else cmd
        self.log_console.append(f"[{now_str}] $ {cmd_str}")
        if stdout and stdout.strip():
            self.log_console.append(stdout.strip())
        if stderr and stderr.strip():
            self.log_console.append(f"[ERR] {stderr.strip()}")
        self.log_console.append("")
        self.log_console.verticalScrollBar().setValue(self.log_console.verticalScrollBar().maximum())

    def run_git_process(self, cmd, cwd=None, env=None, check=True, log_output=True):
        if cwd is None:
            cwd = self.current_repo_path
        if env is None:
            env = self.get_git_env()
        res = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, check=check, env=env)
        if log_output:
            self.log_git_command(cmd, res.stdout, res.stderr)
        return res

    def get_git_env(self):
        env = os.environ.copy()
        
        ssh_key = self.config.get("ssh_key", "")
        if not ssh_key or not os.path.exists(ssh_key):
            for candidate in ["~/.ssh/id_ed25519", "~/.ssh/id_rsa"]:
                expanded = os.path.expanduser(candidate)
                if os.path.exists(expanded):
                    ssh_key = expanded
                    break

        ssh_opts = "-o StrictHostKeyChecking=accept-new"
        if ssh_key and os.path.exists(ssh_key):
            try:
                os.chmod(ssh_key, 0o600)
            except Exception:
                pass
            env["GIT_SSH_COMMAND"] = f'ssh -i "{ssh_key}" {ssh_opts}'
        else:
            env["GIT_SSH_COMMAND"] = f'ssh {ssh_opts}'

        return env

    def update_recent_repos_menu(self):
        self.menu_recent_repos.clear()
        
        action_open_folder = QAction("📁 Apri Cartella Locale...", self)
        action_open_folder.triggered.connect(self.open_local_folder_dialog)
        self.menu_recent_repos.addAction(action_open_folder)

        action_new_clone = QAction("🌐 Clone Repository Remota...", self)
        action_new_clone.triggered.connect(self.open_clone_dialog)
        self.menu_recent_repos.addAction(action_new_clone)
        
        self.menu_recent_repos.addSeparator()

        repos = self.config.get("repos", [])
        if repos:
            for repo_path in repos:
                if os.path.exists(repo_path):
                    repo_name = os.path.basename(repo_path)
                    action = QAction(f"Apri: {repo_name} ({repo_path})", self)
                    action.triggered.connect(lambda checked, p=repo_path: self.open_local_repository(p))
                    self.menu_recent_repos.addAction(action)

    def open_local_folder_dialog(self):
        folder = QFileDialog.getExistingDirectory(self, "Seleziona Cartella Repository Locale")
        if folder:
            git_folder = os.path.join(folder, ".git")
            if os.path.exists(git_folder):
                self.open_local_repository(folder)
            else:
                QMessageBox.critical(
                    self, 
                    "Repository Non Valida", 
                    f"La cartella selezionata non è gestita da Git:\n{folder}\n\nAssicurati che sia presente la cartella '.git'."
                )

    def init_main_body(self):
        splitter_v = QSplitter(Qt.Orientation.Vertical)
        self.setCentralWidget(splitter_v)

        splitter_h = QSplitter(Qt.Orientation.Horizontal)

        panel_left = QFrame()
        panel_left.setFrameShape(QFrame.Shape.StyledPanel)
        layout_left = QVBoxLayout()
        panel_left.setLayout(layout_left)

        self.list_workspace = QListWidget()
        self.list_workspace.addItems(["File status", "History"])

        self.search_remotes_input = QLineEdit()
        self.search_remotes_input.setPlaceholderText("Cerca remote...")
        self.search_remotes_input.setClearButtonEnabled(True)
        self.search_remotes_input.textChanged.connect(self.on_search_remotes_changed)

        self.list_remotes = QListWidget()
        self.list_remotes.setStyleSheet(STYLE_BASE_LIST)
        self.list_remotes.itemDoubleClicked.connect(self.on_branch_double_clicked)

        layout_left.addWidget(QLabel("WORKSPACE"))
        layout_left.addWidget(self.list_workspace)

        layout_left.addWidget(QLabel("REMOTES"))
        layout_left.addWidget(self.search_remotes_input)
        layout_left.addWidget(self.list_remotes)

        splitter_h.addWidget(panel_left)
        splitter_h.addWidget(self.init_central_area())
        splitter_h.setSizes([280, 920])

        panel_bottom = QFrame()
        layout_bottom = QVBoxLayout()
        layout_bottom.setContentsMargins(4, 4, 4, 4)
        panel_bottom.setLayout(layout_bottom)

        lbl_log = QLabel("LOG GIT")
        lbl_log.setStyleSheet("font-weight: bold;")
        layout_bottom.addWidget(lbl_log)

        self.log_console = QTextEdit()
        self.log_console.setReadOnly(True)
        self.log_console.setStyleSheet("background-color: black; color: #00FF00; font-family: monospace; font-size: 11px;")
        layout_bottom.addWidget(self.log_console)

        splitter_v.addWidget(splitter_h)
        splitter_v.addWidget(panel_bottom)
        
        splitter_v.setSizes([650, 150])

    def init_central_area(self):
        container_center = QWidget()
        layout_center = QVBoxLayout()
        container_center.setLayout(layout_center)

        widget_filters = QWidget()
        layout_filters = QHBoxLayout()
        layout_filters.setContentsMargins(0, 0, 0, 0)
        widget_filters.setLayout(layout_filters)

        self.search_input = QLineEdit()
        self.search_input.setPlaceholderText("Cerca per commit, autore o descrizione...")
        self.search_input.setClearButtonEnabled(True)
        self.search_input.textChanged.connect(self.on_search_commits_changed)

        layout_filters.addWidget(QLabel("Cerca:"))
        layout_filters.addWidget(self.search_input)
        layout_filters.addSpacing(20)
        layout_filters.addWidget(QLabel("Tutti i Branch"))
        layout_filters.addStretch()

        layout_center.addWidget(widget_filters)

        self.table_commits = QTableWidget()
        self.table_commits.setStyleSheet(STYLE_BASE_TABLE)
        self.table_commits.setColumnCount(5)
        self.table_commits.setHorizontalHeaderLabels(["Graph", "Commit", "Author", "Description", "Date"])
        self.table_commits.setRowCount(0)

        self.table_commits.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table_commits.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table_commits.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table_commits.setSortingEnabled(True)

        self.table_commits.setItemDelegateForColumn(0, CommitGraphDelegate(self.table_commits))

        header = self.table_commits.horizontalHeader()
        for i in range(5):
            header.setSectionResizeMode(i, QHeaderView.ResizeMode.Interactive)

        self.table_commits.setColumnWidth(0, 110)
        self.table_commits.setColumnWidth(1, 90)
        self.table_commits.setColumnWidth(2, 160)
        self.table_commits.setColumnWidth(3, 450)
        self.table_commits.setColumnWidth(4, 150)

        layout_center.addWidget(self.table_commits)
        return container_center

    def on_search_remotes_changed(self, text):
        active = bool(text.strip())
        self.list_remotes.setStyleSheet(STYLE_ACTIVE_LIST if active else STYLE_BASE_LIST)
        self.filter_remotes(text)

    def on_search_commits_changed(self, text):
        active = bool(text.strip())
        self.table_commits.setStyleSheet(STYLE_ACTIVE_TABLE if active else STYLE_BASE_TABLE)
        self.filter_commits(text)

    def clear_search_inputs(self):
        self.search_remotes_input.clear()
        self.search_input.clear()

    def open_file_manager(self):
        if not self.current_repo_path or not os.path.exists(self.current_repo_path):
            QMessageBox.warning(self, "Avviso", "Nessuna repository caricata.")
            return

        path = os.path.abspath(self.current_repo_path)
        sys_platform = platform.system()

        try:
            if sys_platform == "Linux":
                subprocess.Popen(["xdg-open", path])
            elif sys_platform == "Windows":
                os.startfile(path)
            elif sys_platform == "Darwin":
                subprocess.Popen(["open", path])
            self.statusBar().showMessage(f"Aperto file manager in: {path}")
        except Exception as e:
            QMessageBox.critical(self, "Errore", f"Impossibile aprire il file manager:\n{e}")

    def filter_remotes(self, text):
        query = text.lower().strip()
        for i in range(self.list_remotes.count()):
            item = self.list_remotes.item(i)
            item.setHidden(query not in item.text().lower())

    def filter_commits(self, text):
        query = text.lower().strip()
        self.table_commits.setUpdatesEnabled(False)
        try:
            for row in range(self.table_commits.rowCount()):
                if not query:
                    self.table_commits.setRowHidden(row, False)
                    continue

                commit_item = self.table_commits.item(row, 1)
                author_item = self.table_commits.item(row, 2)
                desc_item = self.table_commits.item(row, 3)

                commit_text = commit_item.text().lower() if commit_item is not None else ""
                author_text = author_item.text().lower() if author_item is not None else ""
                desc_text = desc_item.text().lower() if desc_item is not None else ""

                match = (query in commit_text) or (query in author_text) or (query in desc_text)
                self.table_commits.setRowHidden(row, not match)
        finally:
            self.table_commits.setUpdatesEnabled(True)

    def on_branch_double_clicked(self, item):
        if not self.current_repo_path:
            return

        raw_text = item.text()
        branch_name = raw_text.replace("(current)", "").strip()

        reply = QMessageBox.question(
            self,
            "Conferma Cambio Branch (Checkout)",
            f"Stai per passare al branch '{branch_name}'.\n\n"
            f"Operazione eseguita: 'git checkout {branch_name}'\n"
            f"Questo aggiornerà la tua working directory allo stato di questo branch.\n\n"
            f"Vuoi procedere?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No
        )

        if reply == QMessageBox.StandardButton.Yes:
            self.log_message(f"Cambiamento branch in corso: checkout su '{branch_name}'...")
            try:
                self.run_git_process(["git", "checkout", branch_name], log_output=True)
                self.log_message(f"Checkout completato con successo sul branch: '{branch_name}'")
                self.statusBar().showMessage(f"Cambiato al branch: {branch_name}")
                self.load_repository_data(log_actions=True)
            except subprocess.CalledProcessError as e:
                self.log_message(f"Errore durante il checkout sul branch '{branch_name}'", is_error=True)
                QMessageBox.critical(self, "Errore Checkout", f"Impossibile passare al branch {branch_name}:\n{e.stderr}")

    def open_clone_dialog(self):
        dialog = CloneDialog(self, config=self.config)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            data = dialog.get_data()
            if not data["url"] or not data["path"]:
                QMessageBox.critical(self, "Errore", "URL e Percorso sono obbligatori.")
                return
            
            self.config["https_user"] = data["user"]
            self.config["https_pass"] = data["pass"]
            self.config["ssh_key"] = data["ssh_key"]
            self.config["last_auth_type"] = data["auth_type"]
            save_config(self.config)

            self.execute_git_clone(data)

    def execute_git_clone(self, data):
        url = data["url"]
        path = data["path"]
        env = self.get_git_env()

        if data["auth_type"] == "https":
            if data["user"] and data["pass"] and url.startswith("https://"):
                url = url.replace("https://", f"https://{data['user']}:{data['pass']}@")

        progress = QProgressDialog("Download repository in corso...", None, 0, 0, self)
        progress.setWindowTitle("Clonazione Git")
        progress.setWindowModality(Qt.WindowModality.WindowModal)
        progress.setCancelButton(None)
        progress.show()

        QApplication.processEvents()

        try:
            self.run_git_process(["git", "clone", url, path], cwd=os.getcwd(), env=env, log_output=True)
            progress.close()
            
            repos = self.config.get("repos", [])
            if path not in repos:
                repos.append(path)
                self.config["repos"] = repos
                save_config(self.config)
                self.update_recent_repos_menu()

            QMessageBox.information(self, "Successo", "Repository clonata con successo!")
            self.open_local_repository(path)

        except subprocess.CalledProcessError as e:
            progress.close()
            QMessageBox.critical(self, "Errore Git Clone", f"Impossibile clonare:\n{e.stderr}")
            self.statusBar().showMessage("Errore durante il clone.")

    def open_local_repository(self, path, silent_init=False):
        if not os.path.exists(path) or not os.path.exists(os.path.join(path, ".git")):
            QMessageBox.critical(self, "Errore", f"Il percorso non è una repository Git valida:\n{path}")
            return

        self.current_repo_path = path
        repo_name = os.path.basename(path)
        
        repos = self.config.get("repos", [])
        if path not in repos:
            repos.append(path)
            self.config["repos"] = repos
        
        self.config["last_repo"] = path
        save_config(self.config)
        self.update_recent_repos_menu()

        self.clear_search_inputs()

        self.setWindowTitle(f"CayTree: {repo_name} (Git)")
        self.statusBar().showMessage(f"Repository caricata: {path}")

        self.load_repository_data(log_actions=not silent_init)

        if silent_init:
            self.log_message(f"Repository '{repo_name}' caricata con successo.")

    def execute_git_pull(self):
        if not self.current_repo_path:
            QMessageBox.warning(self, "Avviso", "Nessuna repository caricata.")
            return

        env = self.get_git_env()
        self.statusBar().showMessage("Pulling da remoto...")
        QApplication.processEvents()

        try:
            self.run_git_process(["git", "pull"], env=env, log_output=True)
            self.statusBar().showMessage("Pull completato con successo.")
            self.load_repository_data(log_actions=True)
        except subprocess.CalledProcessError as e:
            QMessageBox.critical(self, "Errore Git Pull", f"Impossibile eseguire il pull:\n{e.stderr}")
            self.statusBar().showMessage("Errore durante il pull.")

    def execute_git_push(self):
        if not self.current_repo_path:
            QMessageBox.warning(self, "Avviso", "Nessuna repository caricata.")
            return

        env = self.get_git_env()
        self.statusBar().showMessage("Pushing su remoto...")
        QApplication.processEvents()

        try:
            self.run_git_process(["git", "push"], env=env, log_output=True)
            self.statusBar().showMessage("Push completato con successo.")
            self.load_repository_data(log_actions=True)
        except subprocess.CalledProcessError as e:
            QMessageBox.critical(self, "Errore Git Push", f"Impossibile eseguire il push:\n{e.stderr}")
            self.statusBar().showMessage("Errore durante il push.")

    def execute_git_fetch(self):
        if not self.current_repo_path:
            QMessageBox.warning(self, "Avviso", "Nessuna repository caricata.")
            return

        env = self.get_git_env()
        self.statusBar().showMessage("Fetching da remoto...")
        QApplication.processEvents()

        try:
            self.run_git_process(["git", "fetch", "--all"], env=env, log_output=True)
            self.statusBar().showMessage("Fetch completato con successo.")
            self.load_repository_data(log_actions=True)
        except subprocess.CalledProcessError as e:
            QMessageBox.critical(self, "Errore Git Fetch", f"Impossibile eseguire il fetch:\n{e.stderr}")
            self.statusBar().showMessage("Errore durante il fetch.")

    def load_repository_data(self, log_actions=True):
        if not self.current_repo_path:
            return

        self.load_remotes()
        self.load_commits(log_actions=log_actions)

    def get_current_branch(self):
        try:
            res = self.run_git_process(["git", "rev-parse", "--abbrev-ref", "HEAD"], check=False, log_output=False)
            if res.returncode == 0:
                return res.stdout.strip()
        except Exception:
            pass
        return ""

    def load_remotes(self):
        self.list_remotes.clear()
        current_branch = self.get_current_branch()

        try:
            res = self.run_git_process(["git", "branch", "-a", "--no-color"], log_output=False)
            
            seen_branches = set()
            for line in res.stdout.splitlines():
                clean_line = line.strip()
                if not clean_line or "->" in clean_line:
                    continue
                
                clean_line = clean_line.replace("*", "").strip()
                if clean_line.startswith("remotes/origin/"):
                    clean_line = clean_line.replace("remotes/origin/", "")
                elif clean_line.startswith("remotes/"):
                    clean_line = clean_line.split("/", 2)[-1]

                if clean_line:
                    seen_branches.add(clean_line)

            sorted_branches = sorted(list(seen_branches))

            for branch in sorted_branches:
                is_current = (branch == current_branch)
                label = f"{branch} (current)" if is_current else branch
                
                item = QListWidgetItem(label)
                if is_current:
                    font = item.font()
                    font.setBold(True)
                    item.setFont(font)
                    item.setForeground(QColor("#4caf50"))
                
                self.list_remotes.addItem(item)

        except subprocess.CalledProcessError as e:
            print(f"Errore caricamento remotes: {e}")

    def load_commits(self, log_actions=True):
        self.table_commits.setSortingEnabled(False)
        self.table_commits.setRowCount(0)
        
        git_log_cmd = [
            "git", "log", "--graph", "--all",
            "--pretty=format:SPLIT_FLAG%h|%an|%cr|%at|%s"
        ]

        try:
            res = self.run_git_process(git_log_cmd, log_output=log_actions)
            lines = res.stdout.splitlines()

            row = 0
            for line in lines:
                if "SPLIT_FLAG" not in line:
                    continue

                parts = line.split("SPLIT_FLAG")
                graph_part = parts[0]
                data_part = parts[1] if len(parts) > 1 else ""

                data_fields = data_part.split("|")
                if len(data_fields) < 5:
                    continue

                commit_hash = data_fields[0]
                author = data_fields[1]
                date_rel = data_fields[2]
                timestamp = int(data_fields[3]) if data_fields[3].isdigit() else 0
                subject = data_fields[4].strip()

                self.table_commits.insertRow(row)

                item_graph = QTableWidgetItem()
                item_graph.setData(Qt.ItemDataRole.UserRole, {"graph_str": graph_part})
                self.table_commits.setItem(row, 0, item_graph)

                self.table_commits.setItem(row, 1, QTableWidgetItem(commit_hash))
                self.table_commits.setItem(row, 2, QTableWidgetItem(author))
                self.table_commits.setItem(row, 3, QTableWidgetItem(subject))

                item_date = NumericTableWidgetItem(date_rel)
                item_date.setData(Qt.ItemDataRole.UserRole, timestamp)
                self.table_commits.setItem(row, 4, item_date)

                row += 1

        except subprocess.CalledProcessError as e:
            print(f"Errore durante la lettura del git log: {e}")
        
        self.table_commits.setSortingEnabled(True)
        if self.search_input.text():
            self.filter_commits(self.search_input.text())

    def closeEvent(self, event):
        self.config["toolbar_area"] = self.toolBarArea(self.toolbar).value
        save_config(self.config)
        super().closeEvent(event)


if __name__ == "__main__":
    app = QApplication(sys.argv)
    window = CayTree()
    window.show()
    sys.exit(app.exec())