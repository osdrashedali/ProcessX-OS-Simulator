# ProcessX - Interactive Operating System Simulator
*Visualize. Execute. Understand.*

A native **Python / PySide6** desktop application for a university Operating Systems course. It simulates CPU scheduling,
disk scheduling, memory management, deadlocks, file allocation and protection, with live visualisations.
It is **not** a web app and never touches real Windows files or measures real security.

## Install & run (Windows)
```bat
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python main.py
```
Python 3.10+ is required. Preferences, history, processes and demo users are stored in `%APPDATA%\ProcessX\processx.db`.

## Features
| Module | What it does |
|---|---|
| CPU Scheduling | FCFS, SJF, SRTF, Round Robin, Priority (preemptive and not), EDF, RMS; metrics, comparison table, PDF/CSV export |
| Live Execution | Start / pause / resume / reset / step, speed slider, ready/waiting/completed queues, live Gantt, state-change log |
| Process Manager | Add, edit, delete, search, sort, filter, samples (persisted in SQLite) |
| **Task Manager Simulation** | Windows 11-style Task Manager: live process table, suspend / resume / end task, CPU and memory graphs, per-process resource bars |
| Main Memory | Fixed and variable partitions, First/Best/Worst Fit, compaction, fragmentation, strategy comparison |
| Virtual Memory | FIFO / LRU / Optimal replacement (animated), comparison chart, paging with address translation |
| Deadlock | Banker's algorithm with step-through, resource-request check, detection, draggable resource allocation graph |
| File System | Sandboxed disk: contiguous / linked / indexed allocation, directory tree, block map |
| Disk Scheduling | FCFS, SSTF, SCAN, C-SCAN, LOOK, C-LOOK; head movement graph, seek totals and comparison |
| Security | Salted PBKDF2 passwords, RBAC roles, access-control matrix, granted/denied with reason |
| Memory Monitor | Simulated memory accounting (clearly separated from real host RAM) |
| Analytics | Cross-algorithm comparisons, simulation history, PDF/CSV reports |

## Task Manager Simulation
Open **Task Manager Simulation** in the sidebar (under Processes). It is a *real interactive simulation*, not a static screen:
a `QTimer` advances an online scheduler one time unit per tick, and every number is derived from ProcessX's own process model.

**Controls (top bar)**
| Control | What it does |
|---|---|
| Start Simulation / Pause Simulation | Run or freeze the clock (the timer drives the scheduler, so the GUI never blocks) |
| Reset Simulation | Back to t = 0: every task returns to *New*, memory is released, graphs are cleared |
| Scheduler + quantum | Switch policy live: FCFS, SJF, SRTF, Round Robin, Priority (preemptive or not) |
| Speed | 1-20 ticks per second |

**Processes tab** - table with Process Name, PID, Status, CPU (%), Memory (KB), Priority, Arrival, Burst. Search by name or PID,
filter by status, click a header to sort (default: highest CPU first). The running task's row is highlighted.
States: *New, Ready, Running, Waiting* (arrived but no free memory), *Suspended, Completed, Terminated*.

| Button | Effect |
|---|---|
| Start New Task | Dialog for name, burst, arrival, priority, memory. The PID is generated automatically and inputs are validated |
| Suspend | Ready / Running / Waiting task -> *Suspended*. A running task gives up the CPU at once and keeps its memory |
| Resume | *Suspended* -> *Ready* (re-queued at the back) |
| End Task | Asks for confirmation, then *Terminated*; its memory is released |
| Refresh | Redraw the table (it also refreshes automatically on every tick) |

Right-click a row for the same actions. Buttons enable only when the action is valid for the selected task.

**Summary cards (always visible above the tabs)** - Total Processes, Running, CPU (Sim.), Memory (Sim.), Context Switches, Simulation Time.

**Performance tab** - a large CPU ring gauge and a real-time CPU line graph (0-100 %), running process, ready / waiting / suspended queues and
context-switch count; a large memory ring gauge, total / used / available memory, a utilisation bar and a real-time memory line graph; an event log
(dispatch, preemption, completion, your actions). Hover a graph point for its time and value.

**Graph behaviour**
* Time starts at 0 and is never negative; the x axis scrolls after 60 time units but older samples are kept (up to 300), so switching tabs never loses history.
* One sample is recorded per `QTimer` tick. **Pause** stops adding samples; **Reset** clears the history and restarts at t = 0.
* Start New Task, Suspend, Resume and End Task update the newest graph point immediately (even while paused) without advancing time.
* Before any simulation data exists the graphs show a "Press Start Simulation" message instead of a blank plot.
* The graphs are custom `QPainter` widgets (`LiveLineChart`, `RingGauge`, `BarChart` in `ui/components/charts.py`) fed by `TaskManagerEngine.series()`.

**Resources tab** - total / running / suspended / completed / ready-waiting counts, a progress-bar row per process for CPU and memory, and two bar charts.

**How the simulated values are computed**
* **CPU % of a task** = share of the last 10 time units in which it held the simulated CPU. **Total CPU %** = share of those 10 units
  in which the CPU was busy (so it equals the sum over tasks, and falls to 0 % when idle).
* **Memory** is the simulated KB allocated by the existing Main Memory manager when a task arrives (it uses the strategy and partitioning
  chosen on the *Main Memory* page). If no block is big enough the task stays *Waiting* and is admitted automatically when memory is freed.
  Completing or ending a task releases its memory; suspended tasks keep theirs.
* **One source of truth:** the engine changes `Process.status` / `Process.remaining` directly, so the Process Manager, Dashboard,
  Main Memory and Memory Monitor pages always agree with the Task Manager. Tasks started here appear in the Process Manager and the database.
* **Same scheduling rules as CPU Scheduling:** the engine reuses the offline scheduler's selection rule. With no user interaction it produces
  the identical timeline and context-switch count (checked by a unit test for all six policies).
* Only one live simulation drives process states at a time: starting *Live Execution* pauses the Task Manager (and vice versa);
  the Task Manager restarts cleanly from t = 0 the next time you press Start.
* Nothing here reads, suspends or ends real Windows processes, and no administrator rights are needed.

## Conventions (state these in your viva)
* Time is in whole abstract units; idle CPU time is shown in the Gantt chart.
* Lower priority number = higher priority; ties are broken by arrival order.
* A **context switch** is the CPU being given to a different process than the one that ran last (the first dispatch is not one).
* CPU utilization = busy time / time until the last completion (from t = 0).
* Round Robin: a process arriving exactly when a quantum expires is queued *before* the preempted process.
* Metrics are computed from the same timeline that draws the Gantt chart, so the two cannot disagree.
* External fragmentation = free memory that is not in the largest free block.

## Tests
```bat
python -m unittest discover -s tests -t .
```
77 tests (plus the UI smoke test) check the algorithms against textbook answers (Silberschatz): FCFS average wait 17, SJF 7.75 vs SRTF 6.5,
RR q=4, Priority 8.2, fixed-partition First/Best/Worst Fit, page faults 15/12/9 (FIFO/LRU/Optimal),
Belady's anomaly, the Banker's safe sequence P1,P3,P4,P0,P2, deadlock detection, file allocation, security and the database.
`tests/test_task_manager.py` covers the Task Manager engine (suspend / resume / end, CPU and memory accounting, memory waits, reset, consistency with the offline scheduler). `tests/test_task_manager_graphs.py` drives the real Qt page offscreen and checks the graphs (empty state, fill while running, history kept, pause, reset, suspend / resume / end, summary cards, theme switch, resize). `tests/test_ui_smoke.py` builds every page and runs every handler, including a full Task Manager scenario, against a Qt stand-in when PySide6 is absent.
With PySide6 installed, verify the real GUI headlessly with:
```bat
python main.py --selftest
```

## Build a standalone .exe
```bat
build_exe.bat
```
or manually: `pyinstaller ProcessX.spec --noconfirm --clean` -> `dist\ProcessX\ProcessX.exe`.
(Optional: put an icon at `assets\icons\processx.ico` before building.)

## Project layout
```
main.py            entry point (--selftest for a headless check)
ui/                pages, main window, design system (styles.py), components/ (Gantt, memory map, RAG, tables, icons)
algorithms/        pure scheduling, memory, paging, Banker's and deadlock logic (no Qt)
core/              process model, metrics, playback engine, memory/VM/file-system/security managers
database/          SQLite manager
reports/           CSV and PDF generation
tests/             unit tests + UI smoke test
data/              sample datasets
```
