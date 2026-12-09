"""Disk scheduling algorithms for the ProcessX educational simulator.

Tracks are numbered 0..disk_size-1. For SCAN/C-SCAN the head travels to
physical disk boundaries before reversing/wrapping; LOOK variants only travel
as far as the last request in that direction.
"""
from __future__ import annotations

ALGORITHMS = ("FCFS", "SSTF", "SCAN", "C-SCAN", "LOOK", "C-LOOK")


def schedule(requests, head: int, disk_size: int = 200, direction: str = "right", algorithm: str = "FCFS"):
    """Return a detailed, deterministic disk-head movement result."""
    req = [int(x) for x in requests]
    if not 1 <= int(disk_size) <= 1_000_000:
        raise ValueError("Disk size must be between 1 and 1,000,000 tracks.")
    disk_size, head = int(disk_size), int(head)
    if not 0 <= head < disk_size:
        raise ValueError("Initial head must be inside the disk range.")
    if any(x < 0 or x >= disk_size for x in req):
        raise ValueError(f"Every request must be between 0 and {disk_size - 1}.")
    algorithm = algorithm.upper()
    if algorithm not in ALGORITHMS:
        raise ValueError(f"Unknown algorithm: {algorithm}")
    if direction not in ("left", "right"):
        raise ValueError("Direction must be 'left' or 'right'.")

    left = sorted(x for x in req if x < head)
    right = sorted(x for x in req if x >= head)
    order = []
    path = [head]
    if algorithm == "FCFS":
        order = req[:]
    elif algorithm == "SSTF":
        pending, cur = req[:], head
        while pending:
            nxt = min(pending, key=lambda x: (abs(x-cur), x))
            order.append(nxt); pending.remove(nxt); cur = nxt
    elif algorithm in ("SCAN", "C-SCAN", "LOOK", "C-LOOK"):
        if direction == "right":
            first, second = right, list(reversed(left))
        else:
            first, second = list(reversed(left)), right
        order.extend(first)
        if second:
            if algorithm == "SCAN":
                boundary = disk_size - 1 if direction == "right" else 0
                if path[-1] != boundary: path.append(boundary)
            elif algorithm == "C-SCAN":
                boundary = disk_size - 1 if direction == "right" else 0
                opposite = 0 if direction == "right" else disk_size - 1
                if path[-1] != boundary: path.append(boundary)
                path.append(opposite)
            elif algorithm == "C-LOOK":
                # Circular LOOK jumps to the furthest pending request on the other side.
                pass
            order.extend(second)
    # Build the path with explicit boundary/wrap movement for scan families.
    if algorithm in ("FCFS", "SSTF"):
        path.extend(order)
    elif algorithm in ("SCAN", "C-SCAN", "LOOK", "C-LOOK"):
        path = [head]
        first = right if direction == "right" else list(reversed(left))
        second = list(reversed(left)) if direction == "right" else right
        path.extend(first)
        if second:
            if algorithm == "SCAN":
                boundary = disk_size - 1 if direction == "right" else 0
                if path[-1] != boundary:
                    path.append(boundary)
                path.extend(second)
            elif algorithm == "C-SCAN":
                boundary = disk_size - 1 if direction == "right" else 0
                opposite = 0 if direction == "right" else disk_size - 1
                if path[-1] != boundary:
                    path.append(boundary)
                path.append(opposite)
                path.extend(second)
            elif algorithm == "LOOK":
                path.extend(second)
            else:  # C-LOOK: circular jump to the furthest request on the other side
                path.append(second[0])
                path.extend(second[1:])
        order = [x for x in path[1:] if x in req]
    movements = [abs(b-a) for a, b in zip(path, path[1:])]
    return {"algorithm": algorithm, "head": head, "requests": req, "order": order,
            "path": path, "movements": movements, "total_movement": sum(movements),
            "average_movement": sum(movements) / len(req) if req else 0.0}


def compare(requests, head, disk_size=200, direction="right"):
    return [schedule(requests, head, disk_size, direction, a) for a in ALGORITHMS]
