#!/usr/bin/env python3
"""Run a small native RVE benchmark and report per-process time and peak RSS."""
import os
from pathlib import Path
import subprocess
import sys
import time

root = Path(__file__).resolve().parent.parent
project = root / "tests/packages/rve-benchmark"
subprocess.run(
    [os.environ.get("ZINC") or str(root / "zinc/bin/zinc"), "build", "--offline", "--locked", str(project)],
    check=True,
)
binary = project / "build/rve-benchmark"
environment = os.environ.copy()
environment.update(SDL_VIDEODRIVER="dummy", SDL_RENDER_DRIVER="software")

for run in range(3):
    print(f"run={run + 1}", flush=True)
    start = time.monotonic()
    pid = os.fork()
    if pid == 0:
        os.execve(binary, [str(binary)], environment)
    _, status, usage = os.wait4(pid, 0)
    if os.waitstatus_to_exitcode(status) != 0:
        sys.exit(os.waitstatus_to_exitcode(status))
    print(
        f"wall_ms={(time.monotonic() - start) * 1000:.1f} "
        f"peak_rss_kib={usage.ru_maxrss}",
        flush=True,
    )
