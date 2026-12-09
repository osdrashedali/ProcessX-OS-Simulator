import os, sys, unittest
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from algorithms.bankers import is_safe, request_resources, need_matrix
from algorithms.deadlock_detection import detect_deadlock, find_cycle, check_conditions
from core.process_model import ValidationError

AVAIL = [3, 3, 2]
ALLOC = [[0, 1, 0], [2, 0, 0], [3, 0, 2], [2, 1, 1], [0, 0, 2]]
MAX = [[7, 5, 3], [3, 2, 2], [9, 0, 2], [2, 2, 2], [4, 3, 3]]


class TestBankers(unittest.TestCase):
    def test_need_matrix(self):
        self.assertEqual(need_matrix(ALLOC, MAX)[0], [7, 4, 3])

    def test_textbook_safe_sequence(self):
        r = is_safe(AVAIL, ALLOC, MAX)
        self.assertTrue(r.safe)
        self.assertEqual(r.sequence, [1, 3, 4, 0, 2])
        self.assertEqual(r.steps[0].work_after, [5, 3, 2])

    def test_sequence_is_valid(self):
        r = is_safe(AVAIL, ALLOC, MAX)
        work = list(AVAIL)
        for p in r.sequence:
            self.assertTrue(all(n <= w for n, w in zip(r.need[p], work)))
            work = [w + a for w, a in zip(work, ALLOC[p])]

    def test_requests(self):
        self.assertTrue(request_resources(1, [1, 0, 2], AVAIL, ALLOC, MAX).granted)
        self.assertFalse(request_resources(4, [3, 3, 0], AVAIL, ALLOC, MAX).granted)   # not available
        # textbook: after P1's (1,0,2) is granted, P0 asking (0,2,0) leaves an unsafe state
        avail2 = [2, 3, 0]
        alloc2 = [row[:] for row in ALLOC]; alloc2[1] = [3, 0, 2]
        r = request_resources(0, [0, 2, 0], avail2, alloc2, MAX)
        self.assertFalse(r.granted); self.assertFalse(r.safety.safe)
        self.assertFalse(request_resources(1, [9, 0, 0], AVAIL, ALLOC, MAX).granted)    # > need

    def test_inputs_not_mutated(self):
        a = [row[:] for row in ALLOC]
        request_resources(1, [1, 0, 2], AVAIL[:], a, MAX)
        self.assertEqual(a, ALLOC)

    def test_unsafe_state_and_validation(self):
        r = is_safe([0, 0, 0], [[1, 0, 0], [0, 1, 0]], [[1, 1, 0], [1, 1, 0]])
        self.assertFalse(r.safe); self.assertEqual(r.stuck, [0, 1])
        with self.assertRaises(ValidationError): is_safe([1], [[2]], [[1]])


class TestDetection(unittest.TestCase):
    A = [[0, 1, 0], [2, 0, 0], [3, 0, 3], [2, 1, 1], [0, 0, 2]]
    R = [[0, 0, 0], [2, 0, 2], [0, 0, 0], [1, 0, 0], [0, 0, 2]]

    def test_no_deadlock(self):
        d = detect_deadlock([0, 0, 0], self.A, self.R)
        self.assertFalse(d.has_deadlock)

    def test_deadlock(self):
        r = [row[:] for row in self.R]; r[2] = [0, 0, 1]
        d = detect_deadlock([0, 0, 0], self.A, r)
        self.assertEqual(d.deadlocked, [1, 2, 3, 4])

    def test_rag_cycle(self):
        alloc = [[1, 0], [0, 1]]; req = [[0, 1], [1, 0]]         # classic two-process cycle
        cyc = find_cycle(alloc, req)
        self.assertTrue(cyc and cyc[0] == cyc[-1])
        self.assertTrue(check_conditions(alloc, req, [0, 1])["Circular Wait"])
        self.assertEqual(find_cycle([[1, 0], [0, 1]], [[0, 0], [0, 0]]), [])


if __name__ == "__main__":
    unittest.main()
