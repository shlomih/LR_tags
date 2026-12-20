"""Stock Tagger: adds titles, descriptions and keywords to exported photos."""
import html
import logging
import re
import sys
import tempfile
import threading
import traceback
from collections import Counter
from dataclasses import replace
from pathlib import Path

from PIL import Image
from PySide6.QtCore import QObject, QRunnable, QSize, Qt, QThread, QThreadPool, QUrl, Signal
from PySide6.QtGui import (QColor, QDesktopServices, QIcon, QImage, QImageReader, QKeySequence, QPixmap, QShortcut,
                           QSyntaxHighlighter, QTextCharFormat)
from PySide6.QtWidgets import (QAbstractItemView, QApplication, QCheckBox, QComboBox, QDialog,
                               QDialogButtonBox, QFileDialog,
                               QFormLayout, QGroupBox, QHBoxLayout, QHeaderView, QInputDialog, QLabel, QLineEdit,
                               QListWidget, QListWidgetItem, QMainWindow, QMessageBox,
                               QPlainTextEdit, QProgressBar, QPushButton, QSpinBox, QSplitter,
                               QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget)

import engine
import keystore
import metadata
import providers
import spelling
from engine import ADD, EXISTING, MINE, POPULAR, REPLACE, SKIP, THEME, Settings, TagEdit
from presets import Store
from providers import FatalError, GeminiProvider
from version import VERSION

THEMES = ["Leadership", "Strength", "Courage", "Family", "Teamwork", "Freedom", "Solitude",
          "Patience", "Conservation", "Adventure", "Tranquility", "Success"]
PHOTO, STATUS, COUNT, NOTES = range(4)
THUMB = QSize(96, 64)

WAITING, WORKING, SAVED, SKIPPED, FAILED, TAGGED, REVIEWED = (
    "Waiting", "Working...", "Saved", "Skipped", "Failed", "Has tags", "Reviewed")
COLORS = {SAVED: "#2e9e5b", FAILED: "#d64545", WORKING: "#3b82d6", SKIPPED: "#8a8a8a", REVIEWED: "#c27c0e"}
HERE = Path(__file__).resolve().parent  # in the installed app: its _internal folder
THEME_COLOR, MINE_COLOR, POPULAR_COLOR = "#b45cd6", "#2e9e5b", "#d9822b"


# ---------------------------------------------------------------- background work

class LoaderSignals(QObject):
    loaded = Signal(str, QImage, object)  # path, thumbnail, Metadata or error text


class Loader(QRunnable):
    """Reads a photo's thumbnail and existing tags."""

    def __init__(self, path, signals):
        super().__init__()
        self.path, self.signals = path, signals

    def run(self):
        reader = QImageReader(self.path)
        reader.setAutoTransform(True)
        size = reader.size()
        if size.isValid():
            reader.setScaledSize(size.scaled(THUMB * 2, Qt.AspectRatioMode.KeepAspectRatio))
        image = reader.read()
        try:
            found = metadata.read(self.path)
        except Exception as e:
            found = f"Cannot read this photo: {e}"
        try:
            self.signals.loaded.emit(self.path, image, found)
        except RuntimeError:
            pass  # the window was closed


class Tagger(QThread):
    """Works through the photos. prepare() runs first and returns the work for one photo:
    a function that takes (path, stop) and returns a Result."""

    started_photo = Signal(str)
    finished_photo = Signal(str, object)  # path, Result or error text
    fatal = Signal(str)

    def __init__(self, paths, prepare):
        super().__init__()
        self.paths, self.prepare = paths, prepare
        self.stop = threading.Event()

    def run(self):
        try:
            work = self.prepare()
            for path in self.paths:
                if self.stop.is_set():
                    return
                self.started_photo.emit(path)
                try:
                    outcome = work(path, self.stop)
                except FatalError:
                    self.finished_photo.emit(path, "Not tagged")
                    raise
                except Exception as e:
                    logging.warning("%s: %s", path, e)
                    outcome = str(e) or type(e).__name__
                self.finished_photo.emit(path, outcome)
        except Exception as e:
            self.fatal.emit(str(e))


# ---------------------------------------------------------------- window parts

class KeywordColors(QSyntaxHighlighter):
    """Colours theme tags and your own tags inside the keyword box."""

    def __init__(self, document):
        super().__init__(document)
        self.sources = {}

    def set_sources(self, sources):
        self.sources = {k.lower(): s for k, s in sources.items()}
        self.rehighlight()

    def highlightBlock(self, text):
        for match in re.finditer(r"[^,;]+", text):
            color = {THEME: THEME_COLOR, MINE: MINE_COLOR, POPULAR: POPULAR_COLOR}.get(
                self.sources.get(match.group().strip().lower()))
            if color:
                fmt = QTextCharFormat()
                fmt.setForeground(QColor(color))
                fmt.setFontWeight(700)
                self.setFormat(match.start(), len(match.group()), fmt)


class SettingsPanel(QGroupBox):
    """The left side: presets, your tags, themes and options."""

    def __init__(self, store):
        super().__init__("Settings")
        self.store = store

        self.preset = QComboBox()
        self.preset.setPlaceholderText("Choose a preset")
        save, delete = QPushButton("Save as..."), QPushButton("Delete")
        save.clicked.connect(self.save_preset)
        delete.clicked.connect(self.delete_preset)
        preset_row = QHBoxLayout()
        preset_row.addWidget(self.preset, 1)
        preset_row.addWidget(save)
        preset_row.addWidget(delete)

        self.location = QLineEdit(placeholderText="Masai Mara, Kenya")
        self.location.setToolTip("Used for every photo in the list, so tag one place at a time.\n"
                                 "Added as tags, and helps the AI to name the right species.")
        self.my_tags = QPlainTextEdit(placeholderText="safari, wildlife photography")
        self.my_tags.setToolTip("Separate tags with commas. They are added to every photo.")
        self.my_tags.setFixedHeight(64)

        self.themes = QListWidget()
        self.themes.setToolTip("Theme tags are added only to photos that fit the theme")
        self.new_theme = QLineEdit(placeholderText="Add your own theme")
        self.new_theme.returnPressed.connect(self.add_theme)
        add = QPushButton("Add")
        add.clicked.connect(self.add_theme)
        theme_row = QHBoxLayout()
        theme_row.addWidget(self.new_theme, 1)
        theme_row.addWidget(add)

        self.popular = QPlainTextEdit(placeholderText="cheetah cubs, king penguin, walrus")
        self.popular.setToolTip("Words that sell for you, or that buyers search for often.\n"
                                "The AI adds only the ones that fit each photo.")
        self.popular.setFixedHeight(64)

        self.per_theme = QSpinBox(minimum=1, maximum=15)
        self.phrases = QSpinBox(minimum=0, maximum=10)
        self.phrases.setToolTip("Short phrases a buyer could type, such as \"cheetah cubs hunting\".\n"
                                "0 turns them off.")
        self.limit = QSpinBox(minimum=engine.MIN_KEYWORDS, maximum=engine.MAX_KEYWORDS)

        form = QFormLayout(self)
        form.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapAllRows)
        form.addRow("Preset", preset_row)
        form.addRow("Location", self.location)
        form.addRow("My tags", self.my_tags)
        form.addRow("Popular search words", self.popular)
        form.addRow("Themes", self.themes)
        form.addRow(theme_row)
        form.addRow("Tags per theme (at most)", self.per_theme)
        form.addRow("Buyer phrases per photo (at most)", self.phrases)
        form.addRow("Keywords per photo (at most)", self.limit)

        for theme in THEMES + store.custom_themes:
            self._theme_item(theme)
        self._list_presets()
        self.set(store.last)
        self.preset.activated.connect(lambda: self.set(store.presets[self.preset.currentText()]))

    def get(self):
        checked = [self.themes.item(i).text() for i in range(self.themes.count())
                   if self.themes.item(i).checkState() == Qt.CheckState.Checked]
        return Settings(self.location.text().strip(), self.my_tags.toPlainText().strip(), checked,
                        self.per_theme.value(), self.limit.value(), phrases=self.phrases.value(),
                        popular=self.popular.toPlainText().strip())

    def set(self, settings):
        self.location.setText(settings.location)
        self.my_tags.setPlainText(settings.my_tags)
        for theme in settings.themes:
            self._theme_item(theme)
        for i in range(self.themes.count()):
            item = self.themes.item(i)
            item.setCheckState(Qt.CheckState.Checked if item.text() in settings.themes
                               else Qt.CheckState.Unchecked)
        self.per_theme.setValue(settings.tags_per_theme)
        self.limit.setValue(settings.max_keywords)
        self.phrases.setValue(settings.phrases)
        self.popular.setPlainText(settings.popular)

    def add_theme(self):
        name = " ".join(self.new_theme.text().split())
        if name:
            self._theme_item(name).setCheckState(Qt.CheckState.Checked)
            self.new_theme.clear()

    def remember(self):
        self.store.last = self.get()
        names = [self.themes.item(i).text() for i in range(self.themes.count())]
        self.store.custom_themes = [n for n in names if n not in THEMES]
        self.store.save()

    def save_preset(self):
        name, ok = QInputDialog.getText(self, "Save preset", "Name:", text=self.preset.currentText())
        name = name.strip()
        if not ok or not name:
            return
        if name in self.store.presets and QMessageBox.question(
                self, "Save preset", f"Replace the preset \"{name}\"?") != QMessageBox.StandardButton.Yes:
            return
        self.store.presets[name] = self.get()
        self.remember()
        self._list_presets(name)

    def delete_preset(self):
        name = self.preset.currentText()
        if name and QMessageBox.question(
                self, "Delete preset", f"Delete the preset \"{name}\"?") == QMessageBox.StandardButton.Yes:
            del self.store.presets[name]
            self.store.save()
            self._list_presets()

    def _theme_item(self, name):
        found = self.themes.findItems(name, Qt.MatchFlag.MatchFixedString)
        if found:
            return found[0]
        item = QListWidgetItem(name, self.themes)
        item.setCheckState(Qt.CheckState.Unchecked)
        return item

    def _list_presets(self, current=""):
        self.preset.clear()
        self.preset.addItems(sorted(self.store.presets, key=str.lower))
        self.preset.setCurrentIndex(self.preset.findText(current) if current else -1)


class ResultPanel(QGroupBox):
    """The right side: the selected photo's title, description and keywords."""
    save_clicked = Signal()

    def __init__(self):
        super().__init__("Selected photo")
        self.dirty, self._loading = False, False
        self.picture = QLabel(alignment=Qt.AlignmentFlag.AlignCenter)
        self.picture.setMinimumHeight(140)
        self.title = QLineEdit()
        self.description = QPlainTextEdit()
        self.description.setMaximumHeight(110)
        self.keywords = QPlainTextEdit()
        self.colors = KeywordColors(self.keywords.document())
        self.count = QLabel()
        legend = QLabel(f'<span style="color:{MINE_COLOR}"><b>my tags</b></span> &nbsp; '
                        f'<span style="color:{POPULAR_COLOR}"><b>popular</b></span> &nbsp; '
                        f'<span style="color:{THEME_COLOR}"><b>theme tags</b></span> &nbsp; AI tags')
        self.save = QPushButton("Save changes")
        self.save.clicked.connect(self.save_clicked)
        self.copy = QPushButton("Copy keywords")
        self.copy.setToolTip("Copies the keywords, separated by commas, to paste on a stock site")
        self.copy.clicked.connect(self.copy_keywords)

        self.review_box = QGroupBox("Review")
        self.review_text = QLabel(wordWrap=True, textFormat=Qt.TextFormat.RichText)
        self.review_text.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.use_review = QPushButton("Use suggestions")
        self.use_review.setToolTip("Puts the suggested title, description and keywords in the boxes above.\n"
                                   "Check them, then press Save changes.")
        self.use_review.clicked.connect(self.use_suggestions)
        box = QVBoxLayout(self.review_box)
        box.addWidget(self.review_text)
        box.addWidget(self.use_review)
        self.review = None

        layout = QVBoxLayout(self)
        layout.addWidget(self.picture)
        for label, widget in (("Title", self.title), ("Description", self.description),
                              ("Keywords, most important first", self.keywords)):
            layout.addWidget(QLabel(label))
            layout.addWidget(widget)
        row = QHBoxLayout()
        row.addWidget(legend)
        row.addStretch()
        row.addWidget(self.count)
        layout.addLayout(row)
        buttons = QHBoxLayout()
        buttons.addWidget(self.save, 1)
        buttons.addWidget(self.copy)
        layout.addLayout(buttons)
        layout.addWidget(self.review_box)

        self.title.textChanged.connect(self._changed)
        self.description.textChanged.connect(self._changed)
        self.keywords.textChanged.connect(self._changed)
        self.show_photo(None, None, {}, False)

    def show_photo(self, image, meta, sources, editable, review=None):
        self.review = review
        self.review_box.setVisible(review is not None)
        if review is not None:
            self.review_text.setText(describe_review(review, meta))
        self._loading = True
        self.picture.setPixmap(QPixmap.fromImage(image) if image else QPixmap())
        meta = meta or metadata.Metadata()
        self.title.setText(meta.title)
        self.description.setPlainText(meta.description)
        self.keywords.setPlainText(", ".join(meta.keywords))
        self.colors.set_sources(sources)
        self._loading = self.dirty = False
        self.set_editable(editable)
        self._update()

    def set_editable(self, editable):
        for box in (self.title, self.description, self.keywords):
            box.setReadOnly(not editable)
        self.use_review.setEnabled(editable)
        self._update()

    def use_suggestions(self):
        proposed = self.review.proposed
        self.title.setText(proposed.title)
        self.description.setPlainText(proposed.description)
        self.keywords.setPlainText(", ".join(proposed.keywords))

    def copy_keywords(self):
        QApplication.clipboard().setText(", ".join(engine.split_tags(self.keywords.toPlainText())[0]))

    def edited(self):
        """Returns (Metadata, tags that cannot be used)."""
        words, bad = engine.split_tags(self.keywords.toPlainText())
        words = [w for w, _ in engine.merge_keywords(words, [], [], [], len(words))]  # no repeats
        return metadata.Metadata(self.title.text().strip(),
                                 self.description.toPlainText().strip(), words), bad

    def _changed(self):
        # Colouring the keywords also reports a change, so compare only real edits
        if not self._loading:
            self.dirty = True
            self._update()

    def _update(self):
        self.save.setEnabled(self.dirty and not self.title.isReadOnly())
        count = len(engine.split_tags(self.keywords.toPlainText())[0])
        self.copy.setEnabled(count > 0)
        self.count.setText(f"{count} keywords")


def describe_review(review, meta):
    """The review as text for the window."""
    def words(items):
        return ", ".join(html.escape(k) for k in items)
    parts = []
    if review.remove:
        parts.append(f"<b>Remove ({len(review.remove)})</b><br>" + "<br>".join(
            f"{html.escape(k)}" + (f" <i>({html.escape(why)})</i>" if why else "")
            for k, why in review.remove))
    if review.add:
        parts.append(f"<b>Add ({len(review.add)})</b><br>{words(review.add)}")
    if review.extra:
        parts.append(f"<b>Also good, but over the keyword limit</b><br>{words(review.extra)}")
    meta = meta or metadata.Metadata()
    if review.proposed.title != meta.title:
        parts.append(f"<b>Title</b><br>{html.escape(review.proposed.title)}")
    if review.proposed.description != meta.description:
        parts.append(f"<b>Description</b><br>{html.escape(review.proposed.description)}")
    return "<br><br>".join(parts) or "The tags look right. Nothing to change."


class TagEditDialog(QDialog):
    """Asks for one change to make to all ticked photos."""

    def __init__(self, photo_count, known_tags, parent=None, spelling_ok=None):
        super().__init__(parent)
        self.spelling_ok = spelling_ok or (lambda _texts: True)
        self.setWindowTitle("Edit tags on ticked photos")
        self.setMinimumWidth(460)

        self.find = QComboBox(editable=True)
        self.find.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)
        self.find.addItems(known_tags)
        self.find.setCurrentIndex(-1)
        self.find.lineEdit().setPlaceholderText("Choose or type a tag")
        self.replace_with = QLineEdit(placeholderText="Amboseli")
        self.in_text = QCheckBox("Also replace it in titles and descriptions", checked=True)
        self.add = QLineEdit(placeholderText="Separate tags with commas")
        self.remove = QLineEdit(placeholderText="Separate tags with commas")

        swap, more = QGroupBox("Replace a tag"), QGroupBox("Add or remove tags")
        form = QFormLayout(swap)
        form.addRow("Old tag", self.find)
        form.addRow("New tag", self.replace_with)
        form.addRow(self.in_text)
        form = QFormLayout(more)
        form.addRow("Add", self.add)
        form.addRow("Remove", self.remove)

        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Cancel)
        self.apply = buttons.addButton(
            f"Change {photo_count} photo{'' if photo_count == 1 else 's'}",
            QDialogButtonBox.ButtonRole.AcceptRole)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)

        layout = QVBoxLayout(self)
        layout.addWidget(QLabel("Other tags stay as they are. Gemini is not used.", wordWrap=True))
        layout.addWidget(swap)
        layout.addWidget(more)
        layout.addWidget(buttons)

    def edit(self):
        return TagEdit(self.find.currentText(), self.replace_with.text(), self.in_text.isChecked(),
                       self.add.text(), self.remove.text())

    def accept(self):
        edit = self.edit()
        problem = edit.problem()
        if problem:
            QMessageBox.warning(self, "Edit tags", problem)
        elif self.spelling_ok([edit.replace_with, edit.add]):
            super().accept()


class KeyDialog(QDialog):
    """Asks for the user's own Gemini key and checks it with Google."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Gemini key")
        self.setMinimumWidth(500)
        text = QLabel(
            "Stock Tagger uses Google's Gemini to look at your photos. You need your own key:"
            f"<ol><li>Open <a href='{providers.KEY_PAGE}'>Google AI Studio</a> and sign in.</li>"
            "<li>Create an API key and copy it.</li><li>Paste it here.</li></ol>"
            "<b>Before you start</b><ul>"
            "<li>A small copy of each photo you tag is sent to Google.</li>"
            "<li>On Google's free plan, Google may use your photos to improve its products, and people "
            "may look at them. On the paid plan it does not use them for this.</li>"
            "<li>Google requires users to be 18 or older. In the European Economic Area, "
            "Switzerland and the UK, use a key with the paid plan.</li>"
            "<li>Google charges you for the paid plan.</li></ul>"
            "See <a href='https://ai.google.dev/gemini-api/terms'>Google's terms</a>. The key stays on "
            "this computer and is sent only to Google.", wordWrap=True, openExternalLinks=True)
        self.key = QLineEdit(placeholderText="Paste your key", echoMode=QLineEdit.EchoMode.Password)
        show = QCheckBox("Show the key")
        show.toggled.connect(lambda on: self.key.setEchoMode(
            QLineEdit.EchoMode.Normal if on else QLineEdit.EchoMode.Password))
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        if keystore.load():
            self.key.setPlaceholderText("A key is saved. Paste another one to replace it")
            forget = buttons.addButton("Delete saved key", QDialogButtonBox.ButtonRole.DestructiveRole)
            forget.clicked.connect(self.forget)
        layout = QVBoxLayout(self)
        for part in (text, self.key, show, buttons):
            layout.addWidget(part)

    def forget(self):
        keystore.delete()
        self.reject()

    def accept(self):
        key = "".join(self.key.text().split()).strip("\"'")
        if not key:
            QMessageBox.warning(self, "Gemini key", "Paste your key first.")
            return
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            valid, reason = providers.check_key(key)
        finally:
            QApplication.restoreOverrideCursor()
        if valid is False:
            QMessageBox.warning(self, "Gemini key", reason)
            return
        if valid is None and QMessageBox.question(
                self, "Gemini key", f"{reason}\n\nSave the key anyway?") != QMessageBox.StandardButton.Yes:
            return
        try:
            keystore.save(key)
        except OSError as e:
            QMessageBox.critical(self, "Gemini key", f"The key could not be saved:\n\n{e}")
            return
        super().accept()


class Photo:
    def __init__(self, path, item):
        self.path, self.item = path, item  # item is the first cell of its row
        self.image, self.meta, self.sources = None, None, {}
        self.review = None  # what the last review suggested
        self.status = WAITING
        self.ticked = True  # only ticked photos are tagged


# ---------------------------------------------------------------- main window

class Window(QMainWindow):
    def __init__(self, store=None, make_provider=GeminiProvider):
        super().__init__()
        self.setWindowTitle("Stock Tagger")
        self.resize(1280, 780)
        self.setAcceptDrops(True)
        self.make_provider = make_provider
        self.photos, self.shown, self.worker = {}, None, None
        self.last_run = None  # repeats the last run on other photos: last_run(paths)
        self.run_paths, self.pending = [], set()  # pending: not tagged yet in this run

        self.pool = QThreadPool()
        self.pool.setMaxThreadCount(3)
        self.loader_signals = LoaderSignals()
        self.loader_signals.loaded.connect(self.photo_loaded)

        self.settings = SettingsPanel(store or Store())
        self.result = ResultPanel()
        self.result.save_clicked.connect(self.save_changes)

        split = QSplitter()
        split.addWidget(self.settings)
        split.addWidget(self._photo_area())
        split.addWidget(self.result)
        split.setSizes([270, 620, 390])
        split.setStretchFactor(1, 1)
        self.setCentralWidget(split)
        self.update_buttons()

    def _photo_area(self):
        self.table = QTableWidget(0, 4)
        self.table.setHorizontalHeaderLabels(["Photo", "Status", "Keywords", "Notes"])
        self.table.setIconSize(THUMB)
        self.table.verticalHeader().hide()
        self.table.verticalHeader().setDefaultSectionSize(THUMB.height() + 8)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        header = self.table.horizontalHeader()
        header.setSectionResizeMode(NOTES, QHeaderView.ResizeMode.Stretch)
        for column, width in ((PHOTO, 275), (STATUS, 85), (COUNT, 75)):
            self.table.setColumnWidth(column, width)
        self.table.currentCellChanged.connect(self.selection_changed)
        self.table.itemChanged.connect(self.tick_changed)
        QShortcut(QKeySequence.StandardKey.Delete, self.table, self.remove_selected,
                  context=Qt.ShortcutContext.WidgetShortcut)

        self.add_folder = QPushButton("Add folder...")
        self.add_files = QPushButton("Add photos...")
        self.clear = QPushButton("Clear list")
        self.add_folder.clicked.connect(self.choose_folder)
        self.add_files.clicked.connect(self.choose_files)
        self.clear.clicked.connect(self.clear_list)
        top = QHBoxLayout()
        for button in (self.add_folder, self.add_files, self.clear):
            top.addWidget(button)
        top.addStretch()
        self.key_button, about = QPushButton("Gemini key..."), QPushButton("About")
        self.key_button.clicked.connect(self.enter_key)
        about.clicked.connect(self.show_about)
        top.addWidget(self.key_button)
        top.addWidget(about)

        self.all_ticked = QCheckBox()
        self.all_ticked.setToolTip("Tick or untick all photos. Only ticked photos are tagged.")
        self.all_ticked.clicked.connect(self.toggle_all)
        self.edit_ticked = QPushButton("Edit tags on ticked photos...")
        self.edit_ticked.setToolTip("Add, remove or replace tags on many photos, without Gemini")
        self.edit_ticked.clicked.connect(self.edit_tags)
        self.review_ticked = QPushButton("Review tags...")
        self.review_ticked.setToolTip("Gemini checks the tags the ticked photos already have:\n"
                                      "which are wrong and which are missing. The photos are not changed.")
        self.review_ticked.clicked.connect(self.review_tags)
        ticks = QHBoxLayout()
        ticks.addWidget(self.all_ticked)
        ticks.addStretch()
        ticks.addWidget(self.review_ticked)
        ticks.addWidget(self.edit_ticked)

        self.start = QPushButton("Start tagging")
        self.stop = QPushButton("Stop")
        self.retry = QPushButton("Retry failed")
        self.start.clicked.connect(self.start_all)
        self.stop.clicked.connect(self.stop_tagging)
        self.retry.clicked.connect(self.retry_failed)
        self.progress = QProgressBar(format="%v of %m")
        self.progress.setValue(0)
        bottom = QHBoxLayout()
        for button in (self.start, self.stop, self.retry):
            bottom.addWidget(button)
        bottom.addWidget(self.progress, 1)

        self.message = QLabel("Add photos, or drag them into this window.", wordWrap=True)
        area = QWidget()
        layout = QVBoxLayout(area)
        layout.addLayout(top)
        layout.addLayout(ticks)
        layout.addWidget(self.table, 1)
        layout.addLayout(bottom)
        layout.addWidget(self.message)
        return area

    # ---- the photo list

    def choose_folder(self):
        folder = QFileDialog.getExistingDirectory(self, "Folder with exported photos")
        if folder:
            self.add_paths([folder])

    def choose_files(self):
        files, _ = QFileDialog.getOpenFileNames(self, "Exported photos", "", "JPEG photos (*.jpg *.jpeg)")
        self.add_paths(files)

    def dragEnterEvent(self, event):
        if event.mimeData().hasUrls() and not self.worker:
            event.acceptProposedAction()

    def dropEvent(self, event):
        self.add_paths([u.toLocalFile() for u in event.mimeData().urls() if u.isLocalFile()])

    def add_paths(self, paths):
        found = []
        for path in map(Path, paths):
            found += sorted(path.iterdir()) if path.is_dir() else [path]
        new = 0
        for path in found:
            key = str(path.resolve())
            if path.suffix.lower() not in (".jpg", ".jpeg") or not path.is_file() or key in self.photos:
                continue
            row = self.table.rowCount()
            self.table.insertRow(row)
            for column in range(4):
                self.table.setItem(row, column, QTableWidgetItem())
            item = self.table.item(row, PHOTO)
            item.setText(path.name)
            item.setToolTip(key)
            item.setData(Qt.ItemDataRole.UserRole, key)
            self.photos[key] = Photo(key, item)
            item.setCheckState(Qt.CheckState.Checked)
            self.set_status(key, WAITING)
            self.pool.start(Loader(key, self.loader_signals))
            new += 1
        if paths:
            self.message.setText(f"{len(self.photos)} photos in the list." if new else "No new JPEG photos found.")
        if new and self.table.currentRow() < 0:
            self.table.selectRow(0)
        self.update_buttons()

    def photo_loaded(self, path, image, found):
        photo = self.photos.get(path)
        if not photo:
            return
        if not image.isNull():
            photo.image = image
            photo.item.setIcon(QIcon(QPixmap.fromImage(image)))
        if photo.status == WAITING:  # otherwise tagging was faster
            if isinstance(found, str):
                self.set_status(path, FAILED, found)
            else:
                photo.meta = found
                photo.sources = {k: EXISTING for k in found.keywords}
                if found.keywords:
                    self.set_status(path, TAGGED)
        if path == self.shown and not self.result.dirty:
            self.show_photo(path)

    def set_status(self, path, status, notes=""):
        photo = self.photos[path]
        photo.status = status
        row = photo.item.row()
        cell = self.table.item(row, STATUS)
        cell.setText(status)
        if status in COLORS:
            cell.setForeground(QColor(COLORS[status]))
        else:
            cell.setData(Qt.ItemDataRole.ForegroundRole, None)
        count = len(photo.meta.keywords) if photo.meta else 0
        self.table.item(row, COUNT).setText(str(count) if count else "")
        self.table.item(row, NOTES).setText(" ".join(notes.split()))
        self.table.item(row, NOTES).setToolTip(notes)

    def tick_changed(self, item):
        if item.column() != PHOTO:
            return
        photo = self.photos.get(item.data(Qt.ItemDataRole.UserRole))
        ticked = item.checkState() == Qt.CheckState.Checked
        if photo and photo.ticked != ticked:  # the thumbnail also arrives here
            photo.ticked = ticked
            self.update_buttons()

    def toggle_all(self):
        tick = not all(p.ticked for p in self.photos.values())
        self.table.blockSignals(True)
        for photo in self.photos.values():
            photo.ticked = tick
            photo.item.setCheckState(Qt.CheckState.Checked if tick else Qt.CheckState.Unchecked)
        self.table.blockSignals(False)
        self.table.viewport().update()
        self.update_buttons()

    def lock_ticks(self, locked):
        """Ticks cannot change during a run, because its photos are already chosen."""
        for photo in self.photos.values():
            flags = photo.item.flags()
            photo.item.setFlags(flags & ~Qt.ItemFlag.ItemIsUserCheckable if locked
                                else flags | Qt.ItemFlag.ItemIsUserCheckable)

    def remove_selected(self):
        if not self.worker and self.settle_edits():
            for row in sorted({i.row() for i in self.table.selectedIndexes()}, reverse=True):
                self._remove_row(row)
            self.after_removal()

    def clear_list(self):
        if self.settle_edits():
            for row in range(self.table.rowCount() - 1, -1, -1):
                self._remove_row(row)
            self.after_removal()

    def _remove_row(self, row):
        del self.photos[self.table.item(row, PHOTO).data(Qt.ItemDataRole.UserRole)]
        self.table.blockSignals(True)
        self.table.removeRow(row)
        self.table.blockSignals(False)

    def after_removal(self):
        self.show_photo(self.current_path())
        self.message.setText(f"{len(self.photos)} photos in the list.")
        self.update_buttons()

    def current_path(self):
        item = self.table.item(self.table.currentRow(), PHOTO)
        return item.data(Qt.ItemDataRole.UserRole) if item else None

    # ---- the selected photo

    def selection_changed(self, row, _column, old_row, _old_column):
        if row != old_row and self.current_path() != self.shown:
            if self.settle_edits():
                self.show_photo(self.current_path())
            else:  # go back to the photo with unsaved edits
                self.table.blockSignals(True)
                self.table.selectRow(self.photos[self.shown].item.row())
                self.table.blockSignals(False)

    def show_photo(self, path):
        self.shown = path
        photo = self.photos.get(path)
        if photo:
            self.result.setTitle(Path(path).name)
            self.result.show_photo(photo.image, photo.meta, photo.sources,
                                   photo.meta is not None and path not in self.pending, photo.review)
        else:
            self.result.setTitle("Selected photo")
            self.result.show_photo(None, None, {}, False)

    def settle_edits(self):
        """Ask about unsaved edits. Returns False if the user wants to stay."""
        if not self.result.dirty:
            return True
        buttons = QMessageBox.StandardButton
        choice = QMessageBox.question(
            self, "Unsaved changes", f"Save your changes to {Path(self.shown).name}?",
            buttons.Save | buttons.Discard | buttons.Cancel, buttons.Save)
        if choice == buttons.Save:
            return self.save_changes()
        if choice == buttons.Discard:
            self.show_photo(self.shown)
            return True
        return False

    def save_changes(self):
        photo = self.photos[self.shown]
        meta, bad = self.result.edited()
        if bad:
            QMessageBox.warning(self, "Keywords", "These keywords have no English letters, so stock "
                                "sites cannot use them. Change or remove them first:\n\n" + ", ".join(bad))
            return False
        before = photo.meta or metadata.Metadata()
        typed = [k for k in meta.keywords if k.lower() not in {b.lower() for b in before.keywords}]
        typed += [new for new, old in ((meta.title, before.title), (meta.description, before.description))
                  if new != old]
        if not self.spelling_ok(typed):
            return False
        try:
            photo.meta = metadata.write(photo.path, meta)
        except Exception as e:
            QMessageBox.critical(self, "Not saved", f"{Path(photo.path).name} could not be saved:\n\n{e}")
            return False
        photo.review = None
        self.set_status(photo.path, SAVED, ", ".join(engine.check(photo.meta)))
        self.show_photo(photo.path)
        return True

    def spelling_ok(self, texts):
        """Asks about words that look misspelt. Returns False to go back and fix them."""
        store = self.settings.store
        found = spelling.suspects(texts, store.known_words)
        if not found:
            return True
        box = QMessageBox(QMessageBox.Icon.Question, "Spelling", "These words may be misspelt:\n\n" + "\n".join(
            f"{word}  (did you mean {suggestion}?)" for word, suggestion in found.items()), parent=self)
        box.setInformativeText("Keep them if they are right, for example names. You will not be asked "
                               "about them again.")
        back = box.addButton("Go back and fix", QMessageBox.ButtonRole.RejectRole)
        keep = box.addButton("Keep them", QMessageBox.ButtonRole.AcceptRole)
        box.setDefaultButton(back)
        box.exec()
        if box.clickedButton() is not keep:
            return False
        store.known_words += [w for w in found if w not in store.known_words]
        try:
            store.save()
        except OSError as e:
            logging.warning("Settings not saved: %s", e)
        return True

    # ---- tagging

    def start_all(self):
        self.run([p for p, photo in self.photos.items() if photo.ticked])

    def retry_failed(self):
        paths = [p for p, photo in self.photos.items() if photo.ticked and photo.status == FAILED]
        if self.last_run:
            self.last_run(paths)

    def edit_tags(self):
        if self.worker or not self.settle_edits():
            return
        ticked = {p: photo for p, photo in self.photos.items() if photo.ticked}
        tags = Counter(k for photo in ticked.values() if photo.meta for k in photo.meta.keywords)
        dialog = TagEditDialog(len(ticked), [k for k, _ in tags.most_common()], self, self.spelling_ok)
        if dialog.exec():
            self.run_edit(list(ticked), dialog.edit())

    def run_edit(self, paths, edit):
        if not paths or self.worker or not self.settle_edits():
            return
        sources = {p: dict(self.photos[p].sources) for p in paths}
        self.last_run = lambda again: self.run_edit(again, edit)
        self.skipped_means = "had nothing to change"
        self.start_worker(paths, lambda: lambda path, _stop: engine.edit_photo(path, edit, sources[path]),
                          "Changing tags. Each photo is saved as soon as it is done.")

    def ask_existing(self, tagged, unread, total):
        """What to do with photos that already have tags. Returns None to cancel."""
        box = QMessageBox(QMessageBox.Icon.Question, "Photos with tags", (
            f"{tagged} of {total} ticked photos already have tags"
            + (f", and {unread} are still being read" if unread else "")
            + ". What should happen to them?"), parent=self)
        skip_possible = tagged < total
        box.setInformativeText(
            "Replace: write a new title, description and keywords. The old ones are lost.\n\n"
            "Add: keep everything and add new tags up to the keyword limit."
            + ("\n\nSkip: leave them as they are and tag only the others." if skip_possible else ""))
        role = QMessageBox.ButtonRole.ActionRole
        choices = {box.addButton("Replace", role): REPLACE, box.addButton("Add", role): ADD}
        if skip_possible:
            choices[box.addButton("Skip", role)] = SKIP
        box.setDefaultButton(box.addButton(QMessageBox.StandardButton.Cancel))
        box.exec()
        return choices.get(box.clickedButton())

    def review_tags(self):
        paths = [p for p, photo in self.photos.items() if photo.ticked]
        if not paths or self.worker or not self.settle_edits():
            return
        if not any(self.photos[p].meta is None or self.photos[p].meta.keywords for p in paths):
            QMessageBox.information(self, "Review tags", "None of the ticked photos has tags yet. "
                                    "Use Start tagging instead.")
            return
        self.review(paths)

    def review(self, paths):
        if not paths or self.worker or not self.settle_edits():
            return
        settings = self.usable_settings()
        if settings is None:
            return

        def prepare():
            provider = self.make_provider()
            return lambda path, stop: engine.review_photo(path, settings, provider, stop)

        self.last_run = self.review
        self.skipped_means = "had no tags to review"
        self.start_worker(paths, prepare, "Reviewing. The photos are not changed.")

    def usable_settings(self):
        """The settings, after asking for a key and checking the tags. None to cancel."""
        if self.make_provider is GeminiProvider and not providers.gemini_key() and not self.enter_key():
            return None
        settings = self.settings.get()
        unusable = (engine.split_tags(settings.location)[1] + engine.split_tags(settings.my_tags)[1]
                    + engine.split_tags(settings.popular)[1])
        if unusable:
            QMessageBox.warning(self, "Tags", "These tags have no English letters, so stock sites "
                                "cannot use them. Change or remove them first:\n\n" + ", ".join(unusable))
            return None
        if not self.spelling_ok([settings.my_tags, settings.popular]):
            return None
        try:
            self.settings.remember()
        except OSError as e:
            logging.warning("Settings not saved: %s", e)
        return settings

    def enter_key(self):
        return bool(KeyDialog(self).exec())

    def show_about(self):
        box = QMessageBox(QMessageBox.Icon.Information, "About Stock Tagger", (
            f"<b>Stock Tagger {VERSION}</b><br>Tags photos for stock sites, with help from Google's Gemini."
            "<p>AI tags can be wrong. Check them before you upload your photos.</p>"
            "<p>This app uses Qt and PySide6 under the GNU LGPL version 3, and other open-source "
            "libraries. Stock Tagger is not made or approved by Google or by any stock site.</p>"), parent=self)
        box.setStandardButtons(QMessageBox.StandardButton.Close)
        folder = HERE / "licenses"
        licenses = box.addButton("Open licences", QMessageBox.ButtonRole.ActionRole) if folder.is_dir() else None
        box.exec()
        if licenses and box.clickedButton() is licenses:
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(folder)))

    def run(self, paths, existing=None):
        if not paths or self.worker or not self.settle_edits():
            return
        settings = self.usable_settings()
        if settings is None:
            return
        tagged = sum(1 for p in paths if self.photos[p].meta and self.photos[p].meta.keywords)
        unread = sum(1 for p in paths if not self.photos[p].meta and self.photos[p].status == WAITING)
        if existing is None and (tagged or unread):
            existing = self.ask_existing(tagged, unread, len(paths))
            if existing is None:
                return
        settings = replace(settings, existing=existing or SKIP)

        def prepare():
            provider = self.make_provider()
            return lambda path, stop: engine.process_photo(path, settings, provider, stop)

        self.last_run = lambda again: self.run(again, existing)
        self.skipped_means = "skipped because they already had tags"
        self.start_worker(paths, prepare, "Tagging. Each photo is saved as soon as it is done.")

    def start_worker(self, paths, prepare, message):
        for path in paths:
            self.set_status(path, WAITING)
        self.run_paths, self.pending = paths, set(paths)
        self.progress.setMaximum(len(paths))
        self.progress.setValue(0)
        self.message.setText(message)
        self.worker = Tagger(paths, prepare)
        self.worker.started_photo.connect(self.photo_started)
        self.worker.finished_photo.connect(self.photo_finished)
        self.worker.fatal.connect(self.run_failed)
        self.worker.finished.connect(self.run_finished)
        self.lock_ticks(True)
        self.worker.start()
        self.show_photo(self.shown)
        self.update_buttons()

    def photo_started(self, path):
        self.set_status(path, WORKING)

    def photo_finished(self, path, outcome):
        photo = self.photos[path]
        self.pending.discard(path)
        if isinstance(outcome, str):
            self.set_status(path, FAILED, outcome)
        else:
            photo.meta, photo.sources, photo.review = outcome.meta, outcome.sources, outcome.review
            status = {"saved": SAVED, "reviewed": REVIEWED}.get(outcome.status, SKIPPED)
            self.set_status(path, status, ", ".join(outcome.warnings))
        self.progress.setValue(self.progress.value() + 1)
        if path == self.shown:
            self.show_photo(path)

    def run_failed(self, problem):
        if self.worker:  # otherwise the window was closed
            QMessageBox.critical(self, "Tagging stopped", problem)

    def run_finished(self):
        if not self.worker:  # the window was closed
            return
        stopped = self.worker.stop.is_set()
        self.worker = None
        self.pending.clear()
        self.lock_ticks(False)
        if not self.result.dirty:
            self.show_photo(self.shown)
        states = [self.photos[p].status for p in self.run_paths]
        parts = [f"{states.count(s)} {name}" for s, name in
                 ((SAVED, "saved"), (REVIEWED, "reviewed"), (SKIPPED, self.skipped_means), (FAILED, "failed"))
                 if states.count(s)]
        not_done = states.count(WAITING)
        if not_done:
            parts.append(f"{not_done} not done")
        self.message.setText(("Stopped: " if stopped or not_done else "Finished: ") + (", ".join(parts) or "nothing to do") + "."
                             + (" Select a photo to see what the review suggests." if REVIEWED in states else ""))
        self.update_buttons()

    def stop_tagging(self):
        if self.worker:
            self.worker.stop.set()
            self.stop.setEnabled(False)
            self.message.setText("Stopping after the current photo...")

    def update_buttons(self):
        busy = self.worker is not None
        self.settings.setEnabled(not busy)
        for button in (self.add_folder, self.add_files, self.key_button):
            button.setEnabled(not busy)
        self.clear.setEnabled(not busy and bool(self.photos))
        ticked = sum(p.ticked for p in self.photos.values())
        self.start.setEnabled(not busy and ticked > 0)
        self.edit_ticked.setEnabled(not busy and ticked > 0)
        self.review_ticked.setEnabled(not busy and ticked > 0)
        self.retry.setEnabled(not busy and any(p.ticked and p.status == FAILED for p in self.photos.values()))
        self.all_ticked.setEnabled(not busy and bool(self.photos))
        self.all_ticked.setText(f"{ticked} of {len(self.photos)} photos ticked")
        self.all_ticked.setCheckState(
            Qt.CheckState.Unchecked if not ticked else
            Qt.CheckState.Checked if ticked == len(self.photos) else Qt.CheckState.PartiallyChecked)
        self.stop.setEnabled(busy)

    def closeEvent(self, event):
        if not self.settle_edits():
            event.ignore()
            return
        if self.worker:
            if QMessageBox.question(self, "Tagging is running", "Stop tagging and close? The current photo "
                                    "is finished first.") != QMessageBox.StandardButton.Yes:
                event.ignore()
                return
            self.hide()
            self.worker.blockSignals(True)
            self.worker.stop.set()
            self.worker.wait()
            self.worker = None
        self.pool.clear()
        self.pool.waitForDone()
        try:
            self.settings.remember()
        except OSError as e:
            logging.warning("Settings not saved: %s", e)
        event.accept()


def self_test(report):
    """Checks an installed copy without a window: StockTagger.exe --self-test report.txt"""
    try:
        with tempfile.TemporaryDirectory() as folder:
            photo, preview = Path(folder, "photo.jpg"), Path(folder, "preview.jpg")
            Image.effect_noise((1600, 1200), 60).convert("RGB").save(photo)
            wanted = metadata.Metadata("Title", "Description", ["lion", "big cat"])
            metadata.write(photo, wanted)
            if metadata.read(photo) != wanted:
                raise RuntimeError("The tags were not saved")
            engine.make_preview(photo, preview)
            if QImageReader(str(preview)).read().isNull():
                raise RuntimeError("The picture cannot be shown")
        if spelling.suspects(["cheeta"]) != {"cheeta": "cheetah"}:
            raise RuntimeError("The spelling check does not work")
        valid, reason = providers.check_key("not-a-key")
        if valid is not False:
            raise RuntimeError(f"Google: {reason}")
        result = f"OK {VERSION}"
    except Exception:
        result = traceback.format_exc()
    Path(report).write_text(result, encoding="utf-8")
    return 0 if result.startswith("OK") else 1


def main():
    if len(sys.argv) == 3 and sys.argv[1] == "--self-test":
        sys.exit(self_test(sys.argv[2]))
    app = QApplication(sys.argv)
    app.setWindowIcon(QIcon(str(HERE / "icon.ico")))
    store = Store()

    def crash(kind, error, trace):
        text = "".join(traceback.format_exception(kind, error, trace))
        log = store.path.with_name("error.log")
        try:
            log.parent.mkdir(parents=True, exist_ok=True)
            log.write_text(text, encoding="utf-8")
        except OSError:
            pass
        QMessageBox.critical(None, "Stock Tagger", f"Something went wrong:\n\n{error}\n\nDetails: {log}")

    sys.excepthook = crash
    window = Window(store)
    window.show()
    if len(sys.argv) > 1:
        window.add_paths(sys.argv[1:])
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
