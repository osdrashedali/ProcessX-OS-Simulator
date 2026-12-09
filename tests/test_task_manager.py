import os, sys, unittest
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from algorithms import fcfs, priority, round_robin, sjf, srtf
from core.memory_manager import MemoryManager
from core.process_model import Process, ValidationError, SAMPLE_PROCESSES
from core.task_manager_engine import TaskManagerEngine


def make(procs, algo="fcfs", quantum=2, total_kb=1024):
    plist = list(procs)
    return TaskManagerEngine(lambda: plist, MemoryManager(total_kb), algo, quantum), plist


def run_until_done(eng, limit=500):
    for _ in range(limit):
        eng.step()
        if all(p.status in ("Completed", "Terminated") for p in eng.processes):
            return
    raise AssertionError("simulation did not finish")


def sample():
    return [Process.from_dict(p.to_dict()) for p in SAMPLE_PROCESSES]


class TestConsistencyWithOfflineEngine(unittest.TestCase):
    """With no user interaction the online engine must reproduce the offline scheduler exactly."""

    def check(self, algo, offline, quantum=3):
        eng, plist = make(sample(), algo, quantum)
        run_until_done(eng)
        ref = offline(sample())
        got = [(s.pid, s.start, s.end) for s in eng.segments]
        want = [(s.pid, s.start, s.end) for s in ref.segments]
        self.assertEqual(got, want, algo)
        self.assertEqual(eng.context_switches, ref.summary["context_switches"], algo)

    def test_all_policies(self):
        self.check("fcfs", fcfs.schedule)
        self.check("sjf", sjf.schedule)
        self.check("srtf", srtf.schedule)
        self.check("rr", lambda p: round_robin.schedule(p, 3), 3)
        self.check("priority_np", lambda p: priority.schedule(p, False))
        self.check("priority_p", lambda p: priority.schedule(p, True))


class TestProcessControl(unittest.TestCase):
    def test_new_task_is_admitted_and_completes(self):
        eng, plist = make([Process("P1", burst=3)], "fcfs")
        eng.step()
        plist.append(Process("P2", "Calc", arrival=2, burst=2, memory=100))
        run_until_done(eng)
        self.assertEqual([p.status for p in plist], ["Completed", "Completed"])
        self.assertEqual(eng.memory_usage("P2"), 0)           # released on completion

    def test_admit_makes_task_visible_immediately(self):
        eng, plist = make([], "fcfs")
        plist.append(Process("P1", burst=2, arrival=0, memory=50))
        info = eng.admit()
        self.assertEqual(plist[0].status, "Ready")
        self.assertTrue(info.changed)
        self.assertEqual(eng.memory_usage("P1"), 50)

    def test_suspend_running_frees_cpu_and_resume_returns_to_ready(self):
        eng, plist = make([Process("P1", burst=5), Process("P2", burst=2)], "fcfs")
        eng.step()
        self.assertEqual(plist[0].status, "Running")
        eng.suspend("P1")
        self.assertEqual(plist[0].status, "Suspended")
        eng.step()
        self.assertEqual(plist[1].status, "Running")          # CPU handed over immediately
        before = plist[0].remaining
        for _ in range(5):
            eng.step()
        self.assertEqual(plist[0].remaining, before)          # suspended tasks never run
        eng.resume("P1")
        self.assertEqual(plist[0].status, "Ready")
        run_until_done(eng)
        self.assertEqual(plist[0].status, "Completed")

    def test_suspend_keeps_memory_and_resume_does_not_double_allocate(self):
        eng, plist = make([Process("P1", burst=5, memory=200)], "fcfs")
        eng.step()
        eng.suspend("P1")
        self.assertEqual(eng.memory_usage("P1"), 200)
        eng.resume("P1")
        self.assertEqual(eng.memory_stats()["used"], 200)

    def test_terminate_releases_memory_and_never_runs_again(self):
        eng, plist = make([Process("P1", burst=9, memory=300), Process("P2", burst=2)], "rr", 2)
        eng.step()
        eng.terminate("P1")
        self.assertEqual(plist[0].status, "Terminated")
        self.assertEqual(eng.memory_stats()["used"], 0)
        run_until_done(eng)
        self.assertGreater(plist[0].remaining, 0)             # it was cut short, not finished
        self.assertNotIn("P1", [s.pid for s in eng.segments if s.start >= 1])

    def test_invalid_operations_raise(self):
        eng, plist = make([Process("P1", burst=1)], "fcfs")
        with self.assertRaises(ValidationError): eng.suspend("P1")       # still New: not admitted yet
        with self.assertRaises(ValidationError): eng.resume("P1")
        with self.assertRaises(ValidationError): eng.terminate("nope")
        run_until_done(eng)
        with self.assertRaises(ValidationError): eng.terminate("P1")     # already completed
        with self.assertRaises(ValidationError): eng.suspend("P1")
        with self.assertRaises(ValidationError): eng.set_policy("rr", 0)
        with self.assertRaises(ValidationError): eng.set_policy("bogus")

    def test_policy_can_change_while_running(self):
        eng, plist = make([Process("P1", burst=6), Process("P2", burst=2)], "fcfs")
        eng.step()
        eng.set_policy("srtf")
        eng.step()
        self.assertEqual(plist[1].status, "Running")           # shorter job preempts after the switch


class TestCpuAndMemoryAccounting(unittest.TestCase):
    def test_cpu_usage_per_process_and_total(self):
        eng, plist = make([Process("P1", burst=4), Process("P2", burst=4)], "fcfs")
        for _ in range(8):
            eng.step()
        self.assertAlmostEqual(eng.cpu_usage("P1"), 50.0)
        self.assertAlmostEqual(eng.cpu_usage("P2"), 50.0)
        self.assertAlmostEqual(eng.total_cpu(), 100.0)
        for _ in range(10):
            eng.step()                                         # idle: window slides to 0 %
        self.assertAlmostEqual(eng.total_cpu(), 0.0)
        self.assertAlmostEqual(eng.cpu_usage("P1"), 0.0)

    def test_total_equals_sum_of_processes(self):
        eng, plist = make(sample(), "rr", 2)
        for _ in range(14):
            eng.step()
            self.assertAlmostEqual(eng.total_cpu(), sum(eng.cpu_usage(p.pid) for p in plist))

    def test_history_is_recorded(self):
        eng, _ = make([Process("P1", burst=2, memory=512)], "fcfs")
        eng.step(); eng.step(); eng.step()
        self.assertEqual([h[0] for h in eng.history], [1, 2, 3])
        self.assertAlmostEqual(eng.history[0][2], 50.0)      # while running: 512 of 1024 KB in use
        self.assertAlmostEqual(eng.history[1][1], 100.0)     # CPU fully busy for 2 of 2 samples
        self.assertAlmostEqual(eng.history[-1][2], 0.0)      # memory released after completion

    def test_memory_allocated_on_arrival_and_waits_when_full(self):
        eng, plist = make([Process("P1", burst=2, memory=600), Process("P2", burst=2, memory=600)], "fcfs", total_kb=1000)
        eng.step()
        self.assertEqual(plist[1].status, "Waiting")
        self.assertEqual(eng.memory_stats()["used"], 600)
        self.assertEqual(eng.queue("Waiting"), ["P2"])
        eng.step()                                              # P1 finishes and frees 600 KB
        self.assertEqual(plist[0].status, "Completed")
        eng.step()                                              # P2 now gets memory
        self.assertIn(plist[1].status, ("Ready", "Running"))   # memory freed -> admitted
        self.assertEqual(eng.allocator.stats()["failed"], [])  # no stale failure entry
        run_until_done(eng)

    def test_failed_list_has_no_duplicates(self):
        eng, plist = make([Process("P1", burst=9, memory=900), Process("P2", burst=1, memory=500)], "fcfs", total_kb=1000)
        for _ in range(5):
            eng.step()
        self.assertEqual(eng.allocator.stats()["failed"], ["P2"])

    def test_counts(self):
        eng, plist = make(sample(), "fcfs")
        for _ in range(3):
            eng.step()
        c = eng.counts()
        self.assertEqual(c["Total"], 5)
        self.assertEqual(c["Running"], 1)
        self.assertEqual(sum(c[s] for s in ("New", "Ready", "Running", "Waiting", "Suspended", "Completed", "Terminated")), 5)


class TestReset(unittest.TestCase):
    def test_reset_restores_everything(self):
        eng, plist = make(sample(), "rr", 2)
        for _ in range(10):
            eng.step()
        eng.terminate("P2")
        eng.reset()
        self.assertEqual(eng.time, 0)
        self.assertEqual({p.status for p in plist}, {"New"})
        self.assertTrue(all(p.remaining == p.burst for p in plist))
        self.assertEqual(eng.memory_stats()["used"], 0)
        self.assertEqual((eng.context_switches, eng.history, eng.segments), (0, [], []))
        run_until_done(eng)                                    # and it runs again from scratch

    def test_survives_process_list_being_replaced(self):
        holder = [Process("P1", burst=5)]
        eng = TaskManagerEngine(lambda: holder, MemoryManager(1024), "fcfs")
        eng.step()
        holder[:] = []                                         # e.g. 'Clear all' in Process Manager
        info = eng.step()
        self.assertIsNone(info.running)


class TestGraphData(unittest.TestCase):
    """The CPU / memory graphs are fed by TaskManagerEngine.series(); it must be correct and never lose history."""

    def test_series_starts_at_zero_and_is_never_negative(self):
        eng, _ = make([Process("P1", burst=5, arrival=0, memory=256)], "fcfs")
        self.assertEqual([s[0] for s in eng.series()], [0])            # data exists before the first tick
        for _ in range(4):
            eng.step()
        times = [s[0] for s in eng.series()]
        self.assertEqual(times, [0, 1, 2, 3, 4])
        self.assertTrue(all(t >= 0 for t in times) and all(s[1] >= 0 and s[2] >= 0 for s in eng.series()))

    def test_history_is_preserved_between_refreshes(self):
        eng, _ = make([Process("P1", burst=9, memory=128)], "fcfs")
        for _ in range(3):
            eng.step()
        before = list(eng.series())
        eng.touch()                                                    # a UI refresh must not clear / change history
        self.assertEqual(eng.series(), before)

    def test_cpu_and_memory_values_follow_the_simulation(self):
        eng, plist = make([Process("P1", burst=6, memory=512)], "fcfs", total_kb=1024)
        eng.step()
        t, cpu, mem, used, total = eng.series()[-1]
        self.assertEqual((cpu, mem, used, total), (100.0, 50.0, 512, 1024))

    def test_actions_update_the_newest_point_without_advancing_time(self):
        eng, plist = make([Process("P1", burst=9, memory=256), Process("P2", burst=9, memory=256)], "fcfs")
        eng.step()
        eng.suspend("P2")
        eng.touch()
        self.assertEqual(eng.series()[-1][0], eng.time)
        eng.terminate("P2")
        eng.touch()
        self.assertEqual(eng.series()[-1][3], 256)                     # P2's 256 KB released immediately
        self.assertEqual(len(eng.series()), 2)                         # no extra point was added by touch()

    def test_new_task_shows_up_before_any_tick(self):
        eng, plist = make([], "fcfs")
        plist.append(Process("P1", burst=3, memory=100))
        eng.admit()
        eng.touch()
        self.assertEqual(eng.series()[0][3], 100)

    def test_reset_clears_history_and_restarts_at_zero(self):
        eng, _ = make([Process("P1", burst=9, memory=64)], "fcfs")
        for _ in range(3):
            eng.step()
        eng.reset()
        self.assertEqual([s[0] for s in eng.series()], [0])
        self.assertEqual(eng.series()[0][1:4], (0.0, 0.0, 0))

    def test_no_new_data_while_nobody_steps(self):                     # i.e. while the simulation is paused
        eng, _ = make([Process("P1", burst=9, memory=64)], "fcfs")
        eng.step()
        n = len(eng.series())
        for _ in range(5):
            eng.touch()
        self.assertEqual(len(eng.series()), n)


if __name__ == "__main__":
    unittest.main()
