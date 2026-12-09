"""Real-Qt tests (offscreen) that the Task Manager graphs are wired to the engine, the timer and the shared state."""
import os, sys, tempfile, unittest
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

try:
    from PySide6.QtWidgets import QApplication
    HAVE_QT = True
except ImportError:
    HAVE_QT = False


@unittest.skipUnless(HAVE_QT, "PySide6 not installed")
class TestGraphWiring(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        from database.db_manager import DatabaseManager
        from ui import styles
        from ui.app_state import AppState
        from ui.task_manager_ui import TaskManagerPage
        styles.set_theme("dark")
        self.state = AppState(DatabaseManager(os.path.join(tempfile.mkdtemp(), "g.db")))
        self.state.load_samples()
        self.page = TaskManagerPage(self.state)
        self.page.resize(1300, 900)
        self.page.show()
        self.page.tabs.setCurrentIndex(1)                  # Performance tab
        self.app.processEvents()

    def test_empty_state_before_simulation(self):
        self.assertEqual(self.page.cpu_chart._pts, [])      # chart shows its "press Start" message, not a blank plot
        self.assertEqual(self.page.mem_chart._pts, [])

    def test_graphs_fill_while_running_and_keep_history(self):
        self.page._start()
        self.assertTrue(self.page.timer.isActive())
        for _ in range(8):
            self.page._tick()
        cpu, mem = self.page.cpu_chart._pts, self.page.mem_chart._pts
        self.assertEqual([t for t, _ in cpu], list(range(9)))          # starts at 0, one point per tick, no negatives
        self.assertEqual(len(mem), 9)
        self.assertGreater(max(v for _, v in cpu), 0)
        self.assertGreater(max(v for _, v in mem), 0)
        self.page.tabs.setCurrentIndex(0)                              # switching tabs must not drop history
        self.page.tabs.setCurrentIndex(1)
        self.assertEqual(len(self.page.cpu_chart._pts), 9)

    def test_pause_stops_data_and_reset_clears_it(self):
        self.page._start()
        for _ in range(4):
            self.page._tick()
        self.page._pause()
        self.assertFalse(self.page.timer.isActive())
        n = len(self.page.cpu_chart._pts)
        self.page._refresh_all()
        self.assertEqual(len(self.page.cpu_chart._pts), n)
        self.page._reset()
        self.assertEqual(self.page.cpu_chart._pts, [])
        self.assertEqual(self.page.engine.time, 0)

    def test_suspend_resume_terminate_reflected_in_graph(self):
        self.page._start()
        for _ in range(3):
            self.page._tick()
        used_before = self.page.engine.memory_stats()["used"]
        pid = next(p.pid for p in self.state.processes if p.status in ("Ready", "Running"))
        self.page._run_op("suspend", pid)
        self.assertEqual(self.state.processes[[p.pid for p in self.state.processes].index(pid)].status, "Suspended")
        self.page._run_op("terminate", pid)
        used_after = self.page.engine.memory_stats()["used"]
        self.assertLess(used_after, used_before)
        _, mem_pct = self.page.mem_chart._pts[-1]
        self.assertAlmostEqual(mem_pct, self.page.engine.memory_stats()["percent"], places=3)

    def test_summary_cards_and_theme_switch(self):
        from ui import styles
        self.page._start()
        for _ in range(3):
            self.page._tick()
        self.assertEqual(self.page.c_total.value.text(), str(len(self.state.processes)))
        self.assertEqual(self.page.c_time.value.text(), "3")
        styles.set_theme("light")
        self.state.theme_changed.emit()
        self.app.processEvents()
        self.page.grab()                                               # paints every widget without raising
        self.page.resize(760, 600)                                     # narrow window re-flows cards / panels
        self.app.processEvents()
        self.page.grab()


if __name__ == "__main__":
    unittest.main()
