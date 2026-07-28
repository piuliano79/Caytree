import sys
import subprocess
import os
import json
from PyQt6.QtWidgets import (QApplication, QMainWindow, QWidget, QVBoxLayout,
                             QHBoxLayout, QToolBar, QListWidget, QTableWidget,
                             QTableWidgetItem, QSplitter, QLabel, QFrame, QSizePolicy, QDialog,
                             QLineEdit, QPushButton, QFileDialog, QMessageBox,
                             QHeaderView, QRadioButton, QButtonGroup, QStackedWidget,
                             QStyledItemDelegate, QProgressDialog, QMenu, QToolButton,
                             QAbstractItemView)
from PyQt6.QtGui import QAction, QPainter, QColor, QPen, QBrush
from PyQt6.QtCore import Qt, QSize, QRectF

CONFIG_DIR = os.path.expanduser("~/.config/caytree")
CONFIG_FILE = os.path.join(CONFIG_DIR, "config.json")

def load_config():
    if os.path.exists(CONFIG_FILE):
        try:
            with open(CONFIG_FILE, "r") as f:
                return json.load(f)
        except Exception:
            return {"repos": []}
    return {"repos": []}

def save_config(data):
    os.makedirs(CONFIG_DIR, exist_ok=True)
    try:
        with open(CONFIG_FILE, "w") as f:
            json.dump(data, f, indent=4)
    except Exception as e:
        print(f"Errore nel salvataggio della configurazione: {e}")


class NumericTableWidgetItem(QTableWidgetItem):
    """Permette l'ordinamento numerico basato sul timestamp per la colonna Date."""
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
        painter.drawLine(int(rect.left() + col_idx * col_width + col_width / 2), int(rect.top()),
                         int(rect.left() + col_idx * col_width + col_width / 2), int(rect.bottom()))

        if has_node:
            radius = 4
            cx = rect.left() + col_idx * col_width + col_width / 2
            painter.setBrush(QBrush(color))
            painter.setPen(QPen(Qt.GlobalColor.white, 1.5))
            painter.drawEllipse(QRectF(cx - radius, center_y - radius, radius * 2, radius * 2))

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

        # HTTPS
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

        # SSH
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

        self.current_repo_path = None
        self.config = load_config()

        self.init_toolbar()
        self.init_main_body()
        self.statusBar().showMessage("Pronto")

    def init_toolbar(self):
        toolbar = QToolBar("Main Toolbar")
        toolbar.setIconSize(QSize(24, 24))
        self.addToolBar(toolbar)

        self.btn_clone_tool = QToolButton(self)
        self.btn_clone_tool.setText("Clone / Open")
        self.btn_clone_tool.setPopupMode(QToolButton.ToolButtonPopupMode.MenuButtonPopup)
        self.btn_clone_tool.clicked.connect(self.open_clone_dialog)
        
        self.menu_recent_repos = QMenu(self)
        self.btn_clone_tool.setMenu(self.menu_recent_repos)
        self.update_recent_repos_menu()

        toolbar.addWidget(self.btn_clone_tool)
        toolbar.addSeparator()

        action_pull = QAction("Pull", self)
        action_pull.triggered.connect(self.execute_git_pull)
        toolbar.addAction(action_pull)

        toolbar.addAction(QAction("Commit", self))
        toolbar.addAction(QAction("Push", self))
        toolbar.addSeparator()

        toolbar.addAction(QAction("Branch", self))
        toolbar.addAction(QAction("Merge", self))
        toolbar.addAction(QAction("Stash", self))

        spacer = QWidget()
        spacer.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        toolbar.addWidget(spacer)

        toolbar.addAction(QAction("Trova in File Manager", self))
        toolbar.addAction(QAction("Terminale", self))
        toolbar.addAction(QAction("Impostazioni", self))

    def update_recent_repos_menu(self):
        self.menu_recent_repos.clear()
        
        action_new_clone = QAction("+ Nuovo Clone...", self)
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

    def init_main_body(self):
        splitter_main = QSplitter(Qt.Orientation.Horizontal)
        self.setCentralWidget(splitter_main)

        panel_left = QFrame()
        panel_left.setFrameShape(QFrame.Shape.StyledPanel)
        layout_left = QVBoxLayout()
        panel_left.setLayout(layout_left)

        self.list_workspace = QListWidget()
        self.list_workspace.addItems(["File status", "History", "Search"])
        
        self.list_branches = QListWidget()
        self.list_branches.itemClicked.connect(self.on_branch_selected)

        self.list_remotes = QListWidget()

        layout_left.addWidget(QLabel("WORKSPACE"))
        layout_left.addWidget(self.list_workspace)

        layout_left.addWidget(QLabel("BRANCHES"))
        layout_left.addWidget(self.list_branches)

        layout_left.addWidget(QLabel("REMOTES"))
        layout_left.addWidget(self.list_remotes)

        layout_left.addStretch()
        splitter_main.addWidget(panel_left)

        splitter_main.addWidget(self.init_central_area())
        splitter_main.setSizes([240, 960])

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
        self.search_input.textChanged.connect(self.filter_commits)
        
        layout_filters.addWidget(QLabel("Cerca:"))
        layout_filters.addWidget(self.search_input)
        layout_filters.addSpacing(20)
        layout_filters.addWidget(QLabel("Tutti i Branch"))
        layout_filters.addStretch()

        layout_center.addWidget(widget_filters)

        self.table_commits = QTableWidget()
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

        self.table_commits.setColumnWidth(0, 100)
        self.table_commits.setColumnWidth(1, 90)
        self.table_commits.setColumnWidth(2, 160)
        self.table_commits.setColumnWidth(3, 450)
        self.table_commits.setColumnWidth(4, 150)

        layout_center.addWidget(self.table_commits)
        return container_center

    def filter_commits(self, text):
        query = text.lower().strip()
        for row in range(self.table_commits.rowCount()):
            commit_item = self.table_commits.item(row, 1)
            author_item = self.table_commits.item(row, 2)
            desc_item = self.table_commits.item(row, 3)

            commit_text = commit_item.text().lower() if commit_item else ""
            author_text = author_item.text().lower() if author_item else ""
            desc_text = desc_item.text().lower() if desc_item else ""

            if query in commit_text or query in author_text or query in desc_text:
                self.table_commits.setRowHidden(row, False)
            else:
                self.table_commits.setRowHidden(row, True)

    def on_branch_selected(self, item):
        if not self.current_repo_path:
            return

        branch_name = item.text().replace("*", "").strip()
        
        try:
            subprocess.run(
                ["git", "checkout", branch_name],
                cwd=self.current_repo_path,
                capture_output=True,
                text=True,
                check=True
            )
            self.statusBar().showMessage(f"Cambiato al branch: {branch_name}")
            self.load_repository_data()
        except subprocess.CalledProcessError as e:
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

    def get_git_env(self):
        env = os.environ.copy()
        auth_type = self.config.get("last_auth_type", "https")

        if auth_type == "ssh":
            ssh_key = self.config.get("ssh_key", "")
            if ssh_key and os.path.exists(ssh_key):
                try:
                    os.chmod(ssh_key, 0o600)
                except Exception:
                    pass
                env["GIT_SSH_COMMAND"] = f"ssh -i \"{ssh_key}\" -o StrictHostKeyChecking=accept-new"
        return env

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
            subprocess.run(
                ["git", "clone", url, path],
                capture_output=True,
                text=True,
                check=True,
                env=env
            )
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

    def open_local_repository(self, path):
        if not os.path.exists(path) or not os.path.exists(os.path.join(path, ".git")):
            QMessageBox.critical(self, "Errore", f"Il percorso non è una repository Git valida:\n{path}")
            return

        self.current_repo_path = path
        self.setWindowTitle(f"CayTree: {os.path.basename(path)} (Git)")
        self.statusBar().showMessage(f"Repository caricata: {path}")
        self.load_repository_data()

    def execute_git_pull(self):
        if not self.current_repo_path:
            QMessageBox.warning(self, "Avviso", "Nessuna repository caricata.")
            return

        env = self.get_git_env()
        self.statusBar().showMessage("Pulling da remoto...")
        QApplication.processEvents()

        try:
            subprocess.run(
                ["git", "pull"],
                cwd=self.current_repo_path,
                capture_output=True,
                text=True,
                check=True,
                env=env
            )
            self.statusBar().showMessage("Pull completato con successo.")
            self.load_repository_data()
        except subprocess.CalledProcessError as e:
            QMessageBox.critical(self, "Errore Git Pull", f"Impossibile eseguire il pull:\n{e.stderr}")
            self.statusBar().showMessage("Errore durante il pull.")

    def load_repository_data(self):
        if not self.current_repo_path:
            return

        self.load_branches()
        self.load_commits()

    def load_branches(self):
        self.list_branches.clear()
        self.list_remotes.clear()

        try:
            res = subprocess.run(
                ["git", "branch", "-a", "--no-color"],
                cwd=self.current_repo_path, capture_output=True, text=True, check=True
            )
            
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

                if clean_line and clean_line not in seen_branches:
                    seen_branches.add(clean_line)
                    self.list_branches.addItem(clean_line)

            res_remote = subprocess.run(
                ["git", "remote", "-v"],
                cwd=self.current_repo_path, capture_output=True, text=True, check=True
            )
            remotes = set(line.split()[0] for line in res_remote.stdout.splitlines() if line)
            for r in remotes:
                self.list_remotes.addItem(r)

        except subprocess.CalledProcessError as e:
            print(f"Errore caricamento branch: {e}")

    def load_commits(self):
        self.table_commits.setSortingEnabled(False)
        self.table_commits.setRowCount(0)
        
        # %at legge il timestamp UNIX (numerico) per l'ordinamento preciso
        # %cr legge la data relativa per la visualizzazione
        git_log_cmd = [
            "git", "log", "--graph", "--all",
            "--pretty=format:SPLIT_FLAG%h|%an|%cr|%at|%s"
        ]

        try:
            res = subprocess.run(
                git_log_cmd, cwd=self.current_repo_path,
                capture_output=True, text=True, check=True
            )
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
                subject = data_fields[4].strip() # Applicato .strip() sulla descrizione

                self.table_commits.insertRow(row)

                item_graph = QTableWidgetItem()
                item_graph.setData(Qt.ItemDataRole.UserRole, {"graph_str": graph_part})
                self.table_commits.setItem(row, 0, item_graph)

                self.table_commits.setItem(row, 1, QTableWidgetItem(commit_hash))
                self.table_commits.setItem(row, 2, QTableWidgetItem(author))
                self.table_commits.setItem(row, 3, QTableWidgetItem(subject))

                # Utilizzo della classe NumericTableWidgetItem con timestamp salvato per l'ordinamento
                item_date = NumericTableWidgetItem(date_rel)
                item_date.setData(Qt.ItemDataRole.UserRole, timestamp)
                self.table_commits.setItem(row, 4, item_date)

                row += 1

        except subprocess.CalledProcessError as e:
            print(f"Errore durante la lettura del git log: {e}")
        
        self.table_commits.setSortingEnabled(True)
        if self.search_input.text():
            self.filter_commits(self.search_input.text())


if __name__ == "__main__":
    app = QApplication(sys.argv)
    window = CayTree()
    window.show()
    sys.exit(app.exec())