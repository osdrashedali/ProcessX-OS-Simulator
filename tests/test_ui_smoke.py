"""Headless smoke test of the whole UI layer.

If PySide6 is not installed, a lightweight stand-in (tests/qt_stub.py) lets every page be built and every
handler run, which catches name/logic errors.  With real PySide6 installed, use `python main.py --selftest`."""
import os, sys, tempfile, traceback, unittest
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

try:
    import PySide6  # noqa: F401
    HAVE_QT = True
except ImportError:
    HAVE_QT = False


@unittest.skipIf(HAVE_QT, "real PySide6 present - run: python main.py --selftest")
class TestUISmoke(unittest.TestCase):
    def test_all_pages_and_handlers(self):
        from tests import qt_stub
        qt_stub.install()
        from database.db_manager import DatabaseManager
        from ui.app_state import AppState
        from ui.main_window import MainWindow, NAV
        state = AppState(DatabaseManager(os.path.join(tempfile.mkdtemp(), "s.db")))
        win = MainWindow(state)
        errors = []

        def attempt(label, fn):
            try:
                fn()
            except Exception:
                errors.append((label, traceback.format_exc()))
        state.load_samples()
        for name, *_ in NAV:
            attempt("navigate " + name, lambda n=name: win.navigate(n))
        P = win.pages

        for name, *_ in NAV:
            attempt("navigate " + name, lambda n=name: win.navigate(n))
        P = win.pages
        attempt("sched run", P["CPU Scheduling"]._run)
        attempt("sched compare", P["CPU Scheduling"]._compare)
        attempt("live prepare", P["Live Execution"]._prepare)
        for i in range(40):
            attempt("live step", P["Live Execution"]._step)
        attempt("live reset", P["Live Execution"]._reset)
        attempt("mem apply", P["Main Memory"]._apply)
        attempt("mem all", P["Main Memory"]._allocate_all)
        attempt("mem compare", P["Main Memory"]._compare)
        attempt("mem compact", P["Main Memory"]._compact)
        attempt("vm instant", P["Virtual Memory"]._run_instant)
        attempt("vm animated", P["Virtual Memory"]._run_animated)
        for i in range(25):
            attempt("vm reveal", P["Virtual Memory"]._reveal_next)
        attempt("vm compare", P["Virtual Memory"]._compare)
        attempt("vm access", P["Virtual Memory"]._access)
        attempt("dl bankers", P["Deadlock Management"]._run_bankers)
        attempt("dl steps", P["Deadlock Management"]._step_once)
        attempt("dl all", P["Deadlock Management"]._show_all)
        attempt("dl detect", P["Deadlock Management"]._detect)
        attempt("dl request", P["Deadlock Management"]._check_request)
        attempt("dl cycle example", lambda: (P["Deadlock Management"]._load(__import__("ui.deadlock_ui", fromlist=["x"]).CYCLE_EXAMPLE), P["Deadlock Management"]._detect()))
        attempt("fs refresh", P["File System"].refresh_tree)
        attempt("fs selected", P["File System"]._selected)
        attempt("sec refresh", P["Protection & Security"].refresh_all)
        attempt("sec login", P["Protection & Security"]._login)
        attempt("sec test", P["Protection & Security"]._test)
        attempt("monitor", P["Memory Monitor"].refresh)
        attempt("dashboard", P["Dashboard"].refresh)
        attempt("analytics", P["Analytics & Reports"].refresh)
        attempt("theme toggle", win._toggle_theme)
        attempt("theme toggle back", win._toggle_theme)
        attempt("global search", lambda: (win.search.setText("memory"), win._global_search()))
        attempt("settings reset", lambda: (setattr(P["Settings"], "x", 0)))


        # ---------------- Task Manager Simulation: end-to-end through the page, shared state and Process Manager
        from core.process_model import Process
        tm, eng = P["Task Manager Simulation"], state.task_engine

        def check(label, cond):
            if not cond:
                errors.append((label, "assertion failed"))
        state.load_samples()
        check("tm: samples reset to New", {p.status for p in state.processes} == {"New"} and eng.time == 0)
        attempt("tm start", tm._start)
        check("tm: running flag", tm._running and state.sim_owner == "taskmanager")
        seen_running, never_two = False, True
        for _ in range(12):
            attempt("tm tick", tm._tick)
            running = sum(p.status == "Running" for p in state.processes)    # Process Manager reads the SAME objects
            seen_running |= running == 1
            never_two &= running <= 1
        check("tm: exactly one process owns the CPU at a time", seen_running and never_two)
        check("tm: cpu usage > 0", eng.total_cpu() > 0 and eng.history)
        check("tm: graph series starts at t=0 and grows with the simulation",
              eng.series()[0][0] == 0 and len(eng.series()) == len(eng.history) + 1)
        attempt("tm graphs refresh", tm._refresh_performance)
        check("tm: graph widgets present", hasattr(tm, "cpu_chart") and hasattr(tm, "mem_chart"))
        n_pts = len(eng.series())
        attempt("tm pause keeps history", tm._pause)
        attempt("tm refresh while paused", tm._refresh_all)
        check("tm: paused adds no graph data", len(eng.series()) == n_pts)
        attempt("tm resume sim", tm._start)
        check("tm: memory in use", state.mem.snapshot()["allocated"] > 0)
        n_before = len(state.processes)
        attempt("tm create", lambda: tm._create_task(Process("P9", "Notepad", eng.time, 3, 2, memory=64)))
        check("tm: task added to shared model", len(state.processes) == n_before + 1 and state.db.load_processes()[-1].pid == "P9")
        attempt("tm duplicate pid rejected", lambda: tm._create_task(Process("P9", "Dup", 0, 1, 1)))
        check("tm: duplicate not added", len(state.processes) == n_before + 1)
        attempt("tm suspend", lambda: tm._run_op("suspend", "P9"))
        check("tm: suspended", state.processes[-1].status == "Suspended")
        attempt("tm resume", lambda: tm._run_op("resume", "P9"))
        check("tm: resumed to Ready", state.processes[-1].status == "Ready")
        attempt("tm invalid resume handled", lambda: tm._run_op("resume", "P9"))
        attempt("tm end", lambda: tm._run_op("terminate", "P9"))
        check("tm: terminated + memory freed", state.processes[-1].status == "Terminated" and eng.memory_usage("P9") == 0)
        attempt("pm refresh sees states", P["Process Manager"].refresh)
        attempt("delete while running", lambda: state.delete_process("P3"))
        for _ in range(30):
            attempt("tm tick after delete", tm._tick)
        attempt("tm pause", tm._pause)
        check("tm: paused", not tm._running)
        attempt("tm policy change", lambda: (tm.policy.setCurrentIndex(2), tm._policy_changed()))
        attempt("tm perf/res tabs", lambda: (tm._refresh_performance(), tm._refresh_resources()))
        attempt("tm live takes over", lambda: state.claim_simulation("live"))
        check("tm: stale after live ran", tm._stale and not tm._running)
        attempt("tm restart after live", tm._start)
        check("tm: restarted cleanly", tm._running and not tm._stale)
        attempt("tm reset", tm._reset)
        check("tm: reset restores", eng.time == 0 and all(p.status == "New" for p in state.processes)
              and state.mem.snapshot()["allocated"] == 0)
        attempt("tm theme dark/light", lambda: (win._toggle_theme(), tm._refresh_all(), win._toggle_theme(), tm._refresh_all()))
        attempt("tm empty state", lambda: (state.clear_processes(), tm._refresh_all(), tm._start()))
        self.assertEqual(errors, [], "\n".join(l + "\n" + e for l, e in errors))


if __name__ == "__main__":
    unittest.main()
