"""First-Come First-Served: non-preemptive, ordered by arrival time."""
from algorithms.scheduling_common import jobs_from_processes, simulate

NAME = "FCFS"
DESCRIPTION = "Runs processes in arrival order, each to completion. Simple, but short jobs can wait behind long ones (convoy effect)."


def schedule(processes):
    return simulate(jobs_from_processes(processes), "fcfs")
