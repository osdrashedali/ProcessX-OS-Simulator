"""Round Robin with a configurable time quantum."""
from algorithms.scheduling_common import jobs_from_processes, simulate

NAME = "Round Robin"
DESCRIPTION = ("Each process runs for at most one quantum, then goes to the back of the ready queue. "
               "A process arriving exactly when a quantum expires is queued before the preempted one.")


def schedule(processes, quantum: int = 2):
    return simulate(jobs_from_processes(processes), "rr", quantum)
