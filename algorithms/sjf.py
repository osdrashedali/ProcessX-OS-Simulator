"""Shortest Job First (non-preemptive)."""
from algorithms.scheduling_common import jobs_from_processes, simulate

NAME = "SJF"
DESCRIPTION = "Among arrived processes, picks the shortest burst and runs it to completion. Ties go to the earlier arrival."


def schedule(processes):
    return simulate(jobs_from_processes(processes), "sjf")
