import os, sys, tempfile, unittest
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from core.file_system_engine import FileSystemEngine
from core.security_manager import SecurityManager, verify_password
from core.simulation_engine import SimulationEngine
from core.process_model import ValidationError, SAMPLE_PROCESSES
from database.db_manager import DatabaseManager
from algorithms import round_robin
from reports import report_generator


class TestFileSystem(unittest.TestCase):
    def test_allocation_methods(self):
        fs = FileSystemEngine(16)
        a = fs.create_file("/a", 3, "contiguous")
        fs.create_file("/b", 2, "contiguous")
        i = fs.create_file("/i", 3, "indexed")
        self.assertEqual(a.blocks, [0, 1, 2])
        self.assertEqual(i.index_block, 5); self.assertEqual(i.blocks, [6, 7, 8])
        fs.delete("/a")
        l = fs.create_file("/l", 5, "linked")           # linked can use scattered blocks
        self.assertEqual(l.blocks, [0, 1, 2, 9, 10])
        with self.assertRaises(ValidationError):
            fs.create_file("/big", 6, "contiguous")       # 7 free blocks, but no run of 6

    def test_contiguous_fragmentation_failure(self):
        fs = FileSystemEngine(8)
        for n in "abcd": fs.create_file("/" + n, 2, "contiguous")
        fs.delete("/a"); fs.delete("/c")
        self.assertEqual(fs.stats()["free"], 4)
        with self.assertRaises(ValidationError): fs.create_file("/x", 3, "contiguous")

    def test_tree_ops(self):
        fs = FileSystemEngine(16)
        fs.create_folder("/d"); fs.create_file("/d/x.txt", 2)
        self.assertEqual(fs.properties("/d/x.txt")["type"], "Text")
        fs.rename("/d", "e"); self.assertTrue(fs.exists("/e/x.txt"))
        with self.assertRaises(ValidationError): fs.create_file("/e/x.txt", 1)
        fs.delete("/e"); self.assertEqual(fs.stats()["used"], 0)


class TestSecurity(unittest.TestCase):
    def setUp(self):
        s = self.s = SecurityManager()
        s.add_user("alice", "secret1", "editor"); s.add_user("bob", "secret2", "viewer")
        s.add_resource("report.txt", "alice")
        s.set_permissions("report.txt", "bob", {"read", "write"})

    def test_hash_not_plaintext(self):
        h = self.s.users["alice"]["hash"]
        self.assertNotIn("secret1", h); self.assertTrue(verify_password("secret1", h))
        self.assertFalse(self.s.authenticate("alice", "wrong"))

    def test_rbac_and_acl(self):
        self.assertTrue(self.s.check_access("alice", "report.txt", "write").granted)
        d = self.s.check_access("bob", "report.txt", "write")      # ACL yes, role no
        self.assertFalse(d.granted); self.assertIn("RBAC", d.reason)
        self.assertFalse(self.s.check_access("alice", "report.txt", "execute").granted)
        self.assertEqual(self.s.matrix()["bob"]["report.txt"], "rw-")


class TestSimulationAndPersistence(unittest.TestCase):
    def test_playback_matches_segments(self):
        r = round_robin.schedule(SAMPLE_PROCESSES, 3)
        eng = SimulationEngine(r); eng.start()
        seen = []
        while not eng.finished:
            seen.append(eng.state.running); eng.step()
        expected = []
        for s in r.segments: expected += [s.pid] * s.duration
        self.assertEqual(seen, expected)
        self.assertEqual(eng.context_switches_so_far(), r.summary["context_switches"])

    def test_database_roundtrip(self):
        with tempfile.TemporaryDirectory() as d:
            db = DatabaseManager(os.path.join(d, "t.db"))
            for p in SAMPLE_PROCESSES: db.save_process(p)
            db.save_process(SAMPLE_PROCESSES[0])                    # upsert: no duplicate
            self.assertEqual(len(db.load_processes()), 5)
            db.set_setting("theme", "light"); self.assertEqual(db.get_setting("theme"), "light")
            self.assertEqual(db.get_setting("speed"), "5")
            db.add_history("cpu", "FCFS", {"n": 5}, {"avg": 1.5})
            self.assertEqual(db.history()[0]["summary"]["avg"], 1.5)
            db.save_user("u", "hash", "viewer"); self.assertEqual(db.users()[0]["role"], "viewer")
            db.close()

    def test_reports(self):
        r = round_robin.schedule(SAMPLE_PROCESSES, 2)
        with tempfile.TemporaryDirectory() as d:
            report_generator.export_metrics_csv(r, os.path.join(d, "a.csv"))
            report_generator.export_pdf(r, os.path.join(d, "a.pdf"))
            with open(os.path.join(d, "a.pdf"), "rb") as f: self.assertEqual(f.read(4), b"%PDF")
            with open(os.path.join(d, "a.csv")) as f: self.assertIn("P1", f.read())


if __name__ == "__main__":
    unittest.main()
