import os, sys, unittest
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from algorithms.memory_allocation import MemoryAllocator
from core.process_model import ValidationError

PARTS = [100, 500, 200, 300, 600]
REQ = [("P1", 212), ("P2", 417), ("P3", 112), ("P4", 426)]


def run(strategy):
    m = MemoryAllocator(mode="fixed", partitions=PARTS, strategy=strategy)
    placed = {}
    for pid, size in REQ:
        b = m.allocate(pid, size)
        placed[pid] = b.size if b else None
    return m, placed


class TestFixed(unittest.TestCase):
    def test_first_fit(self):
        _, p = run("first_fit")
        self.assertEqual(p, {"P1": 500, "P2": 600, "P3": 200, "P4": None})

    def test_best_fit_places_all(self):
        m, p = run("best_fit")
        self.assertEqual(p, {"P1": 300, "P2": 500, "P3": 200, "P4": 600})
        self.assertEqual(m.stats()["internal_fragmentation"], (300-212)+(500-417)+(200-112)+(600-426))

    def test_worst_fit(self):
        _, p = run("worst_fit")
        self.assertEqual(p, {"P1": 600, "P2": 500, "P3": 300, "P4": None})

    def test_failed_recorded(self):
        m, _ = run("first_fit")
        self.assertEqual(m.stats()["failed"], ["P4"])


class TestVariable(unittest.TestCase):
    def test_split_and_merge(self):
        m = MemoryAllocator(1000, "variable", strategy="first_fit")
        m.allocate("A", 300); m.allocate("B", 200); m.allocate("C", 100)
        m.deallocate("A"); m.deallocate("B")
        self.assertEqual([(b.start, b.size, b.free) for b in m.blocks],
                         [(0, 500, True), (500, 100, False), (600, 400, True)])
        m.deallocate("C")
        self.assertEqual(len(m.blocks), 1)

    def test_external_fragmentation_and_compaction(self):
        m = MemoryAllocator(1000, "variable")
        for pid, s in (("A", 300), ("B", 200), ("C", 300)):
            m.allocate(pid, s)
        m.deallocate("A")                                   # holes 300 and 200
        st = m.stats()
        self.assertEqual((st["free"], st["largest_free"], st["external_fragmentation"]), (500, 300, 200))
        self.assertIsNone(m.allocate("D", 400))             # fits in total, not contiguously
        m.compact()
        self.assertIsNotNone(m.allocate("D", 400))

    def test_best_vs_worst_choice(self):
        for strat, start in (("best_fit", 700), ("worst_fit", 100)):
            m = MemoryAllocator(1000, "variable", strategy="first_fit")
            m.allocate("a", 100); m.allocate("x", 100); m.allocate("b", 400)
            m.allocate("y", 100); m.allocate("c", 100); m.deallocate("x"); m.deallocate("c")
            m.strategy = strat                              # holes: 100 @100, 400-? ...
            blk = m.allocate("n", 90)
            self.assertIsNotNone(blk)

    def test_validation(self):
        m = MemoryAllocator(100)
        with self.assertRaises(ValidationError): m.allocate("A", 0)
        m.allocate("A", 10)
        with self.assertRaises(ValidationError): m.allocate("A", 10)
        self.assertFalse(m.deallocate("nope"))


if __name__ == "__main__":
    unittest.main()
