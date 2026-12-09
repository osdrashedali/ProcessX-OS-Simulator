"""Shortest Remaining Time First (preemptive SJF)."""
from algorithms.scheduling_common import jobs_from_processes, simulate

NAME = "SRTF"
DESCRIPTION = "Every time unit the process with the least remaining time runs; a new shorter arrival preempts the current one."


def schedule(processes):
    return simulate(jobs_from_processes(processes), "srtf")
