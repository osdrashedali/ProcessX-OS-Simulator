"""Minimal fake of PySide6 / pyqtgraph used ONLY to smoke-test the UI code where Qt is not installed.

It does not render anything; it lets every page be constructed and every handler executed, so name
errors, wrong attribute use and logic mistakes in ProcessX's own code are caught.  Real Qt behaviour
is verified by running `python main.py --selftest` on a machine with PySide6."""
import sys
import types


class _Meta(type):
    def __getattr__(cls, name):
        if name.startswith("__"):
            raise AttributeError(name)
        return _Val()


DEFAULTS = {"value": 1, "text": "", "currentText": "", "currentRow": -1, "currentIndex": 0, "isChecked": False,
            "width": 900, "height": 600, "count": 0, "toPlainText": "", "rowCount": 0, "columnCount": 0}


class _Val(metaclass=_Meta):
    """Permissive value: supports operators, iteration, attribute access and calls."""
    def __init__(self, *a, **k):
        self.__dict__["_sprops"] = {}
        self.__dict__["_sitems"] = []
        self.__dict__["_sdata"] = []
        self.__dict__["_sidx"] = 0
        self.__dict__["_scells"] = {}
        if len(a) == 2 and all(isinstance(x, int) for x in a):
            self._sprops["rowCount"], self._sprops["columnCount"] = a
        if a and isinstance(a[0], str):
            self._sprops["text"] = a[0]

    def __getattr__(self, name):
        if name.startswith("__"):
            raise AttributeError(name)
        props, items = self._sprops, self._sitems
        if name in ("addItem", "addItems"):
            def add(x, d=None):
                for it in ([x] if name == "addItem" else list(x)):
                    items.append(it); self._sdata.append(d)
            return add
        if name == "clear":
            return lambda *a: (items.clear(), self._sdata.clear(), props.update(idx=0))
        if name == "currentText":
            return lambda: props.get("text", items[self._sidx] if self._sidx < len(items) else "")
        if name == "currentData":
            return lambda *a: self._sdata[self._sidx] if self._sidx < len(self._sdata) else None
        if name in ("currentIndex",):
            return lambda: self._sidx if items else -1
        if name == "setCurrentIndex":
            return lambda i: self.__dict__.__setitem__("_sidx", i)
        if name == "setEditText":
            return lambda t: props.__setitem__("text", t)
        if name in ("setCurrentText",):
            return lambda t: (props.__setitem__("text", t), self.__dict__.__setitem__("_sidx", items.index(t) if t in items else 0))
        if name == "findData":
            return lambda d: self._sdata.index(d) if d in self._sdata else -1
        if name == "count" and items:
            return lambda: len(items)
        if name == "itemText":
            return lambda i: items[i] if i < len(items) else ""
        if name == "setItem":
            return lambda r, c, it: self._scells.__setitem__((r, c), it)
        if name == "item":
            return lambda r, c: self._scells.get((r, c))
        if name == "setText":
            return lambda t: props.__setitem__("text", t)
        if name == "text":
            return lambda *a: props.get("text", "")
        if name.startswith("set") and len(name) > 3:
            key = name[3].lower() + name[4:]
            return lambda *a, **k: props.__setitem__(key, a[0] if a else None)
        if name in props:
            return lambda *a, **k: props[name]
        if name in DEFAULTS:
            return lambda *a, **k: DEFAULTS[name]
        if name in ("connect", "emit", "disconnect"):
            return lambda *a, **k: None
        return _Val()

    def __call__(self, *a, **k): return _Val()
    def __or__(self, o): return self
    __ror__ = __and__ = __rand__ = __or__
    def __lt__(self, o): return False
    __le__ = __gt__ = __ge__ = __lt__
    def __bool__(self): return True
    def __iter__(self): return iter(())
    def __len__(self): return 0
    def __int__(self): return 0
    def __float__(self): return 0.0
    def __index__(self): return 0
    def __getitem__(self, i): return _Val()
    def __add__(self, o): return self
    __radd__ = __sub__ = __rsub__ = __mul__ = __rmul__ = __truediv__ = __floordiv__ = __add__
    def __enter__(self): return self
    def __exit__(self, *a): return False


class _Bound:
    def __init__(self): self.slots = []
    def connect(self, fn): self.slots.append(fn)
    def disconnect(self, *a): self.slots.clear()
    def emit(self, *a):
        for s in list(self.slots):
            s(*a)


class Signal:
    def __init__(self, *types_): self.name = None
    def __set_name__(self, owner, name): self.name = name
    def __get__(self, obj, owner=None):
        if obj is None:
            return self
        return obj.__dict__.setdefault("_sig_" + self.name, _Bound())


class _Module(types.ModuleType):
    def __init__(self, name):
        super().__init__(name)
        self._cache = {}

    def __getattr__(self, name):
        if name.startswith("__"):
            raise AttributeError(name)
        if name == "Signal":
            return Signal
        if name not in self._cache:
            self._cache[name] = type(name, (_Val,), {})
        return self._cache[name]


def install() -> None:
    for name in ("PySide6", "PySide6.QtCore", "PySide6.QtGui", "PySide6.QtWidgets", "pyqtgraph"):
        sys.modules[name] = _Module(name)
    sys.modules["PySide6"].QtCore = sys.modules["PySide6.QtCore"]
    sys.modules["PySide6"].QtGui = sys.modules["PySide6.QtGui"]
    sys.modules["PySide6"].QtWidgets = sys.modules["PySide6.QtWidgets"]
