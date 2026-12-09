"""File System page: an isolated simulated disk with contiguous / linked / indexed allocation."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QComboBox, QDialog, QDialogButtonBox, QFormLayout, QInputDialog, QLineEdit, QSpinBox,
                               QTreeWidget, QTreeWidgetItem)

from core.file_system_engine import FileSystemEngine
from core.process_model import ValidationError
from ui.components.charts import DiskMapWidget
from ui.components.widgets import (BasePage, Card, StatTile, button, confirm, hbox, info_banner, label, show_error,
                                   vbox)

METHOD_NOTES = {
    "contiguous": "Contiguous: every file occupies one run of adjacent blocks. Fast access, but suffers external fragmentation and files cannot easily grow.",
    "linked": "Linked: each block stores a pointer to the next, so files can use any free block. No external fragmentation, but access is sequential.",
    "indexed": "Indexed: one index block lists all data blocks of the file. Supports direct access without fragmentation, at the cost of one extra block per file.",
}


class NewFileDialog(QDialog):
    def __init__(self, parent):
        super().__init__(parent)
        self.setWindowTitle("New file")
        self.name = QLineEdit()
        self.name.setPlaceholderText("report.txt")
        self.size = QSpinBox(); self.size.setRange(1, 4096); self.size.setValue(4); self.size.setSuffix(" KB")
        self.method = QComboBox()
        for m in ("contiguous", "linked", "indexed"):
            self.method.addItem(m.capitalize(), m)
        form = QFormLayout()
        form.addRow("File name", self.name)
        form.addRow("Size (1 block = 1 KB)", self.size)
        form.addRow("Allocation method", self.method)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(self.accept); bb.rejected.connect(self.reject)
        lay = vbox(form, bb)
        self.setLayout(lay)


class FileSystemPage(BasePage):
    title = "File System"

    def __init__(self, state):
        super().__init__(state)
        self.fs: FileSystemEngine = state.fs
        self.heading("File System", "A sandboxed virtual disk. Nothing here ever touches real Windows files.")
        self.root.addWidget(info_banner("Isolated simulation: every file and folder lives in memory inside ProcessX."))
        self.search = QLineEdit()
        self.search.setPlaceholderText("Search files and folders")
        self.search.setClearButtonEnabled(True)
        self.search.returnPressed.connect(self._search)
        self.root.addLayout(hbox(self.search, None,
                                 button("New folder", icon="folder", on_click=self._new_folder),
                                 button("New file", "primary", "plus", self._new_file),
                                 button("Rename", icon="edit", on_click=self._rename),
                                 button("Delete", "danger", "trash", self._delete),
                                 button("Reset disk", on_click=self._reset)))
        self.tiles = {k: StatTile(c) for k, c in (("used", "Used blocks"), ("free", "Free blocks"),
                                                   ("run", "Largest free run"), ("ext", "External fragmentation"))}
        self.root.addLayout(hbox(*self.tiles.values(), spacing=12))

        self.tree = QTreeWidget()
        self.tree.setHeaderLabels(["Name", "Type", "Size", "Method"])
        self.tree.setColumnWidth(0, 220)
        self.tree.setMinimumHeight(330)
        self.tree.itemSelectionChanged.connect(self._selected)
        self.path_label = label("/", role="muted")
        tc = Card("Directory tree")
        tc.add(self.path_label)
        tc.add(self.tree)

        self.disk = DiskMapWidget(16)
        dc = Card("Disk block map", "64 blocks. White outline = index block. Select a file to highlight its blocks.")
        dc.add(self.disk)
        self.details = label("Select a file to see its allocation details.", wrap=True)
        self.note = label("", role="muted", wrap=True)
        dd = Card("File allocation details")
        dd.add(self.details)
        dd.add(self.note)
        right = vbox(dc, dd, spacing=16)
        self.root.addLayout(hbox(tc, right, spacing=16))
        self.root.setStretch(self.root.count() - 1, 1)
        self._seed()
        self.refresh_tree()

    def _seed(self) -> None:
        if self.fs.root.children:
            return
        for folder in ("/docs", "/media"):
            self.fs.create_folder(folder)
        self.fs.create_file("/docs/notes.txt", 3, "contiguous")
        self.fs.create_file("/media/song.mp3", 6, "linked")
        self.fs.create_file("/docs/thesis.pdf", 5, "indexed")

    # ---- view -----------------------------------------------------------------------
    def refresh_tree(self) -> None:
        self.tree.clear()

        def add(parent, node, path):
            for c in self.fs.listdir(path):
                cpath = f"{path.rstrip('/')}/{c.name}"
                it = QTreeWidgetItem([c.name, c.file_type, "" if c.is_dir else f"{c.size_kb} KB", c.method or ""])
                it.setData(0, Qt.UserRole, cpath)
                parent.addChild(it) if parent else self.tree.addTopLevelItem(it)
                if c.is_dir:
                    add(it, c, cpath)
        add(None, self.fs.root, "/")
        self.tree.expandAll()
        self._refresh_disk()

    def _refresh_disk(self, highlight=None) -> None:
        idx = {n.index_block for _, n in self.fs.all_files() if n.index_block is not None}
        self.disk.set_disk(self.fs.disk, idx, highlight)
        s = self.fs.stats()
        self.tiles["used"].set(s["used"], f"of {s['total_blocks']}")
        self.tiles["free"].set(s["free"])
        self.tiles["run"].set(s["largest_free_run"], "contiguous blocks")
        self.tiles["ext"].set(s["external_fragmentation"], "free blocks outside the largest run")
        self.state.fs_runs = [{"method": n.method, "blocks": len(n.blocks) + (1 if n.index_block is not None else 0),
                               "size_kb": n.size_kb, "path": p} for p, n in self.fs.all_files()]
        self.state.simulation_changed.emit()
        self.state.memory_changed.emit()

    def _path(self):
        it = self.tree.currentItem()
        return it.data(0, Qt.UserRole) if it else None

    def _cwd(self) -> str:
        p = self._path()
        if not p:
            return "/"
        return p if self.fs._get(p).is_dir else p.rsplit("/", 1)[0] or "/"

    def _selected(self) -> None:
        p = self._path()
        if not p:
            return
        self.path_label.setText(p)
        props = self.fs.properties(p)
        if props["type"] == "Folder":
            self.details.setText(f"<b>{props['name']}</b> - folder, {props['items']} item(s), created {props['created']}")
            self.note.setText("")
            return self._refresh_disk()
        extra = ""
        if props["method"] == "linked":
            extra = f"<br>Chain: {props['chain']}"
        elif props["method"] == "indexed":
            extra = f"<br>Index block: {props['index_block']} -> data blocks {props['blocks']}"
        else:
            extra = f"<br>Blocks: {props['blocks'][0]} to {props['blocks'][-1]}"
        self.details.setText(f"<b>{props['name']}</b> - {props['type']}, {props['size_kb']} KB, owner {props['owner']}, "
                             f"created {props['created']}<br>Method: {props['method']}{extra}")
        self.note.setText(METHOD_NOTES[props["method"]])
        self._refresh_disk(highlight=p)

    # ---- actions ----------------------------------------------------------------------
    def _guard(self, fn) -> None:
        try:
            fn()
        except ValidationError as e:
            show_error(self, str(e))
        self.refresh_tree()

    def _new_folder(self) -> None:
        name, ok = QInputDialog.getText(self, "New folder", "Folder name:")
        if ok and name.strip():
            self._guard(lambda: self.fs.create_folder(f"{self._cwd().rstrip('/')}/{name.strip()}"))

    def _new_file(self) -> None:
        d = NewFileDialog(self)
        if d.exec() and d.name.text().strip():
            path = f"{self._cwd().rstrip('/')}/{d.name.text().strip()}"
            self._guard(lambda: self.fs.create_file(path, d.size.value(), d.method.currentData()))

    def _rename(self) -> None:
        p = self._path()
        if not p:
            return show_error(self, "Select a file or folder first.")
        name, ok = QInputDialog.getText(self, "Rename", "New name:", text=p.rsplit("/", 1)[-1])
        if ok and name.strip():
            self._guard(lambda: self.fs.rename(p, name.strip()))

    def _delete(self) -> None:
        p = self._path()
        if not p:
            return show_error(self, "Select a file or folder first.")
        if confirm(self, f"Delete {p} from the simulated disk?"):
            self._guard(lambda: self.fs.delete(p))

    def _search(self) -> None:
        text = self.search.text().strip()
        if not text:
            return
        hits = self.fs.search(text)
        if not hits:
            return show_error(self, f"No files or folders match '{text}'.", "Search")
        it = self._find_item(hits[0])
        if it:
            self.tree.setCurrentItem(it)
        self.details.setText(f"{len(hits)} match(es): " + ", ".join(hits[:8]))

    def _find_item(self, path):
        stack = [self.tree.topLevelItem(i) for i in range(self.tree.topLevelItemCount())]
        while stack:
            it = stack.pop()
            if it.data(0, Qt.UserRole) == path:
                return it
            stack += [it.child(i) for i in range(it.childCount())]

    def _reset(self) -> None:
        if confirm(self, "Erase the whole simulated disk?"):
            self.fs.__init__(self.fs.total_blocks, self.fs.block_size)
            self.refresh_tree()
