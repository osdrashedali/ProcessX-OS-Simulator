import os, sys, unittest
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from algorithms.page_replacement import simulate, compare_all, parse_reference_string
from core.virtual_memory_manager import VirtualMemory
from core.process_model import ValidationError

REFS = [7, 0, 1, 2, 0, 3, 0, 4, 2, 3, 0, 3, 2, 1, 2, 0, 1, 7, 0, 1]


class TestReplacement(unittest.TestCase):
    def test_classic_counts(self):                  # Silberschatz, 3 frames
        r = compare_all(REFS, 3)
        self.assertEqual((r["FIFO"].faults, r["LRU"].faults, r["Optimal"].faults), (15, 12, 9))

    def test_hit_ratio_and_history(self):
        r = simulate("LRU", REFS, 3)
        self.assertAlmostEqual(r.hit_ratio, 8 / 20)
        self.assertEqual(r.hits + r.faults, 20)
        self.assertEqual(len(r.history), r.faults - 3)       # first 3 faults fill empty frames

    def test_belady_anomaly_fifo(self):
        s = [1, 2, 3, 4, 1, 2, 5, 1, 2, 3, 4, 5]
        self.assertEqual(simulate("FIFO", s, 3).faults, 9)
        self.assertEqual(simulate("FIFO", s, 4).faults, 10)

    def test_step_frames(self):
        r = simulate("FIFO", [1, 2, 3, 4], 3)
        self.assertEqual(r.steps[-1].frames, [4, 2, 3])
        self.assertEqual(r.steps[-1].replaced, 1)

    def test_parse_and_validation(self):
        self.assertEqual(parse_reference_string("1, 2 3"), [1, 2, 3])
        for bad in ("", "a b", "-1 2"):
            with self.assertRaises(ValidationError): parse_reference_string(bad)
        with self.assertRaises(ValidationError): simulate("FIFO", [1], 0)


class TestPaging(unittest.TestCase):
    def test_translation_and_fault(self):
        vm = VirtualMemory(page_size=100, num_frames=2, num_pages=5)
        t = vm.access(250)                                   # page 2 offset 50 -> frame 0
        self.assertEqual((t.page, t.offset, t.frame, t.physical, t.fault), (2, 50, 0, 50, True))
        self.assertFalse(vm.access(299).fault)
        vm.access(0); t = vm.access(400)                     # evicts FIFO victim page 2
        self.assertEqual(t.victim_page, 2)
        self.assertEqual(vm.faults, 3)

    def test_lru_policy_and_bounds(self):
        vm = VirtualMemory(10, 2, 4, "LRU")
        vm.access(0); vm.access(10); vm.access(0)
        self.assertEqual(vm.access(20).victim_page, 1)       # page 1 least recently used
        with self.assertRaises(ValidationError): vm.access(40)


if __name__ == "__main__":
    unittest.main()
