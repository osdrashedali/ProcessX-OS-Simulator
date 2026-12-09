import os, sys, unittest
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from core.process_model import Process, ValidationError
from algorithms import fcfs, sjf, srtf, round_robin, priority, edf, rate_monotonic


def procs(rows):
    return [Process(f"P{i+1}", arrival=a, burst=b, priority=p) for i, (a, b, p) in enumerate(rows)]


def order(result):
    return [s.pid for s in result.segments if not s.is_idle]


class TestClassicSchedules(unittest.TestCase):
    def test_fcfs_convoy(self):                         # Silberschatz: avg wait 17
        r = fcfs.schedule(procs([(0, 24, 0), (0, 3, 0), (0, 3, 0)]))
        self.assertEqual(order(r), ["P1", "P2", "P3"])
        self.assertAlmostEqual(r.summary["avg_waiting"], 17.0)

    def test_sjf_and_srtf(self):                        # 7.75 vs 6.5
        rows = [(0, 8, 0), (1, 4, 0), (2, 9, 0), (3, 5, 0)]
        self.assertAlmostEqual(sjf.schedule(procs(rows)).summary["avg_waiting"], 7.75)
        self.assertAlmostEqual(srtf.schedule(procs(rows)).summary["avg_waiting"], 6.5)

    def test_round_robin_q4(self):                      # avg wait 17/3
        r = round_robin.schedule(procs([(0, 24, 0), (0, 3, 0), (0, 3, 0)]), 4)
        self.assertAlmostEqual(r.summary["avg_waiting"], 17 / 3)
        self.assertEqual(r.summary["context_switches"], 3)   # P1>P2>P3>P1
        self.assertEqual([(s.pid, s.start, s.end) for s in r.segments][:3],
                         [("P1", 0, 4), ("P2", 4, 7), ("P3", 7, 10)])

    def test_priority_nonpreemptive(self):              # avg wait 8.2
        r = priority.schedule(procs([(0, 10, 3), (0, 1, 1), (0, 2, 4), (0, 1, 5), (0, 5, 2)]))
        self.assertEqual(order(r), ["P2", "P5", "P1", "P3", "P4"])
        self.assertAlmostEqual(r.summary["avg_waiting"], 8.2)

    def test_priority_preemptive(self):
        r = priority.schedule(procs([(0, 5, 3), (1, 2, 1)]), preemptive=True)
        self.assertEqual([(s.pid, s.start, s.end) for s in r.segments],
                         [("P1", 0, 1), ("P2", 1, 3), ("P1", 3, 7)])

    def test_priority_ties_use_arrival_order(self):
        r = priority.schedule(procs([(0, 1, 2), (0, 1, 2), (0, 1, 2)]))
        self.assertEqual(order(r), ["P1", "P2", "P3"])


class TestEngineConsistency(unittest.TestCase):
    def test_idle_time_and_metrics(self):
        r = fcfs.schedule(procs([(3, 2, 0), (4, 2, 0)]))
        self.assertTrue(r.segments[0].is_idle)
        self.assertEqual((r.segments[0].start, r.segments[0].end), (0, 3))
        self.assertAlmostEqual(r.summary["cpu_utilization"], 4 / 7 * 100)
        m = {x.pid: x for x in r.metrics}
        self.assertEqual((m["P2"].completion, m["P2"].waiting, m["P2"].response), (7, 1, 1))

    def test_gantt_matches_burst_totals(self):
        for algo in (fcfs.schedule, sjf.schedule, srtf.schedule, priority.schedule):
            ps = procs([(0, 7, 2), (2, 4, 1), (4, 1, 3), (5, 4, 2)])
            r = algo(ps)
            for p in ps:
                ran = sum(s.duration for s in r.segments if s.pid == p.pid)
                self.assertEqual(ran, p.burst)
            self.assertEqual(sum(s.duration for s in r.segments), r.summary["total_time"])

    def test_trace_matches_segments(self):
        r = round_robin.schedule(procs([(0, 5, 0), (1, 3, 0), (2, 2, 0)]), 2)
        for st in r.trace[:-1]:
            seg = next(s for s in r.segments if s.start <= st.time < s.end)
            self.assertEqual(st.running, seg.pid)

    def test_rr_arrival_before_requeue(self):
        r = round_robin.schedule(procs([(0, 4, 0), (2, 2, 0)]), 2)
        self.assertEqual(order(r), ["P1", "P2", "P1"])

    def test_validation(self):
        with self.assertRaises(ValidationError):
            fcfs.schedule([])
        with self.assertRaises(ValidationError):
            fcfs.schedule([Process("P1", burst=0)])
        with self.assertRaises(ValidationError):
            round_robin.schedule(procs([(0, 1, 0)]), 0)
        with self.assertRaises(ValidationError):
            fcfs.schedule([Process("A", burst=1), Process("A", burst=1)])


class TestRealTime(unittest.TestCase):
    def tasks(self, rows):
        return [Process(f"T{i+1}", burst=c, period=t, deadline=t) for i, (c, t) in enumerate(rows)]

    def test_both_schedule_easy_set(self):
        ts = self.tasks([(1, 4), (2, 6), (3, 12)])
        self.assertEqual(edf.schedule(ts).summary["deadline_misses"], 0)
        r = rate_monotonic.schedule(ts)
        self.assertEqual(r.summary["deadline_misses"], 0)
        self.assertTrue(r.analysis["schedulable"])

    def test_edf_beats_rms(self):                    # U = 0.971
        ts = self.tasks([(2, 5), (4, 7)])
        e, r = edf.schedule(ts), rate_monotonic.schedule(ts)
        self.assertTrue(e.analysis["feasible"])
        self.assertEqual(e.summary["deadline_misses"], 0)
        self.assertFalse(r.analysis["passes_bound"])
        self.assertFalse(r.analysis["schedulable"])
        self.assertGreaterEqual(r.summary["deadline_misses"], 1)

    def test_rms_priority_by_period(self):
        r = rate_monotonic.schedule(self.tasks([(1, 10), (1, 3)]))
        self.assertEqual(r.analysis["priority_order"], ["T2", "T1"])
        self.assertEqual(r.segments[0].pid, "T2#0")

    def test_overload_detected(self):
        r = edf.schedule(self.tasks([(3, 4), (3, 5)]))
        self.assertFalse(r.analysis["feasible"])
        self.assertGreaterEqual(r.summary["deadline_misses"], 1)

    def test_validation(self):
        with self.assertRaises(ValidationError):
            edf.schedule([Process("T1", burst=5, period=4)])


if __name__ == "__main__":
    unittest.main()
