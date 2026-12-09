"""Priority scheduling (smaller number = higher priority), preemptive or not."""
from algorithms.scheduling_common import jobs_from_processes, simulate

NAME = "Priority"
DESCRIPTION = ("Runs the highest-priority (lowest number) ready process. Equal priorities are served in arrival "
               "order. The preemptive version interrupts the running process when a higher-priority one arrives.")


def schedule(processes, preemptive: bool = False):
    return simulate(jobs_from_processes(processes), "priority_p" if preemptive else "priority_np")
