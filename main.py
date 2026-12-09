"""ProcessX - Interactive Operating System Simulator.   Run with:  python main.py

Options:
    --selftest    build every page headlessly, visit each one, then exit (exit code 0 = OK)
"""
import os
import sys


def main() -> int:
    selftest = "--selftest" in sys.argv
    if selftest:
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    try:
        from PySide6.QtCore import QTimer
        from PySide6.QtGui import QFont
        from PySide6.QtWidgets import QApplication
    except ImportError:
        print("PySide6 is not installed.  Run:  pip install -r requirements.txt")
        return 1
    from ui import styles
    from ui.app_state import AppState
    from ui.main_window import MainWindow, NAV

    app = QApplication(sys.argv)
    app.setApplicationName("ProcessX")
    app.setFont(QFont(styles.FONT_FAMILY, 10))
    if selftest:
        import tempfile
        from database.db_manager import DatabaseManager
        state = AppState(DatabaseManager(os.path.join(tempfile.mkdtemp(), "selftest.db")))   # never touches real data
    else:
        state = AppState()
    styles.set_theme(state.db.get_setting("theme") or "dark")
    window = MainWindow(state)
    window.show()
    if selftest:
        state.load_samples()
        for name, *_ in NAV:
            window.navigate(name)
            app.processEvents()
        window.pages["CPU Scheduling"]._run()
        window.pages["CPU Scheduling"]._compare()
        window.navigate("Live Execution")
        for _ in range(5):
            window.pages["Live Execution"]._step()
        window.pages["Main Memory"]._allocate_all()
        window.pages["Virtual Memory"]._run_instant()
        window.pages["Virtual Memory"]._compare()
        window.pages["Deadlock Management"]._run_bankers()
        window.pages["Deadlock Management"]._detect()
        window.pages["Protection & Security"]._test()
        from core.process_model import Process
        tm = window.pages["Task Manager Simulation"]
        state.load_samples()
        window.navigate("Task Manager Simulation")
        tm._start()
        for _ in range(12):
            tm._tick()
        tm._create_task(Process(state.next_pid(), "SelfTest", state.task_engine.time, 3, 2, memory=64))
        new_pid = state.processes[-1].pid
        tm._run_op("suspend", new_pid)
        tm._run_op("resume", new_pid)
        tm._run_op("terminate", new_pid)
        tm._pause()
        tm._reset()
        app.processEvents()
        print("ProcessX self-test passed:", len(NAV), "pages built and exercised")
        return 0
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
