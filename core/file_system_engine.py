"""Isolated, in-memory simulated file system on a virtual disk.

Nothing here touches the real Windows file system."""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from datetime import datetime
from typing import Dict, List, Optional

from core.process_model import ValidationError

METHODS = ("contiguous", "linked", "indexed")
FILE_TYPES = {".txt": "Text", ".py": "Python", ".png": "Image", ".jpg": "Image", ".mp3": "Audio",
              ".pdf": "PDF", ".docx": "Document", ".exe": "Executable", ".csv": "Data"}


@dataclass
class FileNode:
    name: str
    is_dir: bool = False
    size_kb: int = 0
    method: Optional[str] = None
    blocks: List[int] = field(default_factory=list)       # data blocks in order
    index_block: Optional[int] = None                     # indexed allocation
    owner: str = "admin"
    created: str = ""
    children: Dict[str, "FileNode"] = field(default_factory=dict)

    @property
    def file_type(self) -> str:
        if self.is_dir:
            return "Folder"
        dot = self.name.rfind(".")
        return FILE_TYPES.get(self.name[dot:].lower(), "File") if dot > 0 else "File"


class FileSystemEngine:
    def __init__(self, total_blocks: int = 64, block_size_kb: int = 1):
        if total_blocks < 4:
            raise ValidationError("Disk needs at least 4 blocks.")
        self.total_blocks, self.block_size = total_blocks, block_size_kb
        self.disk: List[Optional[str]] = [None] * total_blocks    # block -> full path of owner
        self.root = FileNode("/", True, created=self._now())

    @staticmethod
    def _now() -> str:
        return datetime.now().strftime("%Y-%m-%d %H:%M")

    # ---- path helpers -------------------------------------------------------
    @staticmethod
    def _parts(path: str) -> List[str]:
        return [p for p in path.replace("\\", "/").split("/") if p]

    def _get(self, path: str) -> FileNode:
        node = self.root
        for part in self._parts(path):
            if not node.is_dir or part not in node.children:
                raise ValidationError(f"Path not found: {path}")
            node = node.children[part]
        return node

    def _parent_and_name(self, path: str):
        parts = self._parts(path)
        if not parts:
            raise ValidationError("Path cannot be empty.")
        name = parts[-1]
        if any(c in name for c in '<>:"|?*'):
            raise ValidationError("Name contains invalid characters.")
        return self._get("/" + "/".join(parts[:-1])), name

    def exists(self, path: str) -> bool:
        try:
            self._get(path); return True
        except ValidationError:
            return False

    # ---- folders ------------------------------------------------------------
    def create_folder(self, path: str) -> FileNode:
        parent, name = self._parent_and_name(path)
        if not parent.is_dir:
            raise ValidationError("Parent is not a folder.")
        if name in parent.children:
            raise ValidationError(f"'{name}' already exists.")
        parent.children[name] = FileNode(name, True, created=self._now())
        return parent.children[name]

    # ---- allocation ---------------------------------------------------------
    def _free(self) -> List[int]:
        return [i for i, b in enumerate(self.disk) if b is None]

    def _allocate(self, path: str, blocks_needed: int, method: str):
        free = self._free()
        if method == "contiguous":
            run: List[int] = []
            for b in free:
                run = run + [b] if run and b == run[-1] + 1 else [b]
                if len(run) == blocks_needed:
                    return run, None
            raise ValidationError("No contiguous run of free blocks is large enough "
                                  "(external fragmentation).")
        extra = 1 if method == "indexed" else 0
        if len(free) < blocks_needed + extra:
            raise ValidationError("Not enough free disk blocks.")
        if method == "indexed":
            return free[1:blocks_needed + 1], free[0]
        return free[:blocks_needed], None

    def create_file(self, path: str, size_kb: int, method: str = "contiguous", owner: str = "admin") -> FileNode:
        if method not in METHODS:
            raise ValidationError(f"Unknown allocation method '{method}'.")
        if size_kb <= 0:
            raise ValidationError("File size must be greater than zero.")
        parent, name = self._parent_and_name(path)
        if name in parent.children:
            raise ValidationError(f"'{name}' already exists.")
        need = math.ceil(size_kb / self.block_size)
        blocks, index = self._allocate(path, need, method)
        full = "/" + "/".join(self._parts(path))
        for b in blocks + ([index] if index is not None else []):
            self.disk[b] = full
        node = FileNode(name, False, size_kb, method, blocks, index, owner, self._now())
        parent.children[name] = node
        return node

    def _release(self, node: FileNode) -> None:
        if node.is_dir:
            for c in node.children.values():
                self._release(c)
        else:
            for b in node.blocks + ([node.index_block] if node.index_block is not None else []):
                self.disk[b] = None

    def delete(self, path: str) -> None:
        parent, name = self._parent_and_name(path)
        if name not in parent.children:
            raise ValidationError(f"Path not found: {path}")
        self._release(parent.children.pop(name))

    def rename(self, path: str, new_name: str) -> None:
        parent, name = self._parent_and_name(path)
        if name not in parent.children:
            raise ValidationError(f"Path not found: {path}")
        if not new_name or "/" in new_name or new_name in parent.children:
            raise ValidationError("Invalid or duplicate new name.")
        node = parent.children.pop(name)
        old_full = "/" + "/".join(self._parts(path))
        new_full = "/" + "/".join(self._parts(path)[:-1] + [new_name])
        node.name = new_name
        parent.children[new_name] = node
        self._retag(node, old_full, new_full)

    def _retag(self, node: FileNode, old: str, new: str) -> None:
        if node.is_dir:
            for c in node.children.values():
                self._retag(c, f"{old}/{c.name}", f"{new}/{c.name}")
        else:
            for b in node.blocks + ([node.index_block] if node.index_block is not None else []):
                self.disk[b] = new

    # ---- queries ------------------------------------------------------------
    def listdir(self, path: str = "/") -> List[FileNode]:
        node = self._get(path)
        if not node.is_dir:
            raise ValidationError("Not a folder.")
        return sorted(node.children.values(), key=lambda n: (not n.is_dir, n.name.lower()))

    def all_files(self) -> List[tuple]:
        out = []

        def walk(node: FileNode, prefix: str):
            for c in node.children.values():
                path = f"{prefix}/{c.name}"
                if c.is_dir:
                    walk(c, path)
                else:
                    out.append((path, c))
        walk(self.root, "")
        return out

    def search(self, text: str) -> List[str]:
        text, hits = text.lower(), []

        def walk(node: FileNode, prefix: str):
            for c in node.children.values():
                p = f"{prefix}/{c.name}"
                if text in c.name.lower():
                    hits.append(p)
                if c.is_dir:
                    walk(c, p)
        walk(self.root, "")
        return sorted(hits)

    def properties(self, path: str) -> dict:
        n = self._get(path)
        d = {"name": n.name, "type": n.file_type, "created": n.created, "owner": n.owner}
        if n.is_dir:
            d["items"] = len(n.children)
        else:
            d.update(size_kb=n.size_kb, method=n.method, blocks=n.blocks, index_block=n.index_block,
                     chain=" -> ".join(map(str, n.blocks)) + " -> NULL" if n.method == "linked" else None)
        return d

    def stats(self) -> dict:
        free = self._free()
        runs, best, cur = 0, 0, 0
        for b in self.disk:
            cur = cur + 1 if b is None else 0
            best = max(best, cur)
        return {"total_blocks": self.total_blocks, "used": self.total_blocks - len(free),
                "free": len(free), "largest_free_run": best,
                "external_fragmentation": len(free) - best}
