#!/usr/bin/env python3
"""Measure RVE virtual-list updates and software-rendered frames on Linux."""
import argparse
import hashlib
import json
import math
import os
from pathlib import Path
import platform
import signal
import statistics
import subprocess
import tempfile
import time

ROOT = Path(__file__).resolve().parents[2]
PROJECT = ROOT / 'tests/packages/rve-virtual-benchmark'
ZINC = Path(os.environ.get('ZINC') or ROOT / 'zinc/bin/zinc')


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def source_digest():
    sha = hashlib.sha256()
    files = sorted((ROOT / 'src').glob('*.zn'))
    files.append(PROJECT / 'src/main.zn')
    for path in files:
        sha.update(str(path.relative_to(ROOT)).encode() + b'\0')
        sha.update(path.read_bytes())
        sha.update(b'\0')
    return sha.hexdigest()


def measure(binary, timeout):
    env = os.environ.copy()
    env.update(SDL_VIDEODRIVER='dummy', SDL_RENDER_DRIVER='software')
    with tempfile.TemporaryFile() as output, tempfile.TemporaryFile() as errors:
        start = time.monotonic()
        process = subprocess.Popen([str(binary)], cwd=ROOT, env=env, stdout=output,
                                   stderr=errors, start_new_session=True)
        try:
            while True:
                pid, status, usage = os.wait4(process.pid, os.WNOHANG)
                if pid:
                    break
                if time.monotonic() - start >= timeout:
                    raise TimeoutError('virtual list benchmark timed out')
                time.sleep(.005)
        except BaseException:
            try:
                os.killpg(process.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            os.wait4(process.pid, 0)
            raise
        process.returncode = os.waitstatus_to_exitcode(status)
        elapsed = (time.monotonic() - start) * 1000
        if process.returncode:
            errors.seek(0)
            raise RuntimeError(f'benchmark exited {process.returncode}: {errors.read().decode(errors="replace")[-2000:]}')
        output.seek(0)
        lines = output.read().decode().splitlines()
    if len(lines) != 200 or any(not line.startswith('frame_us=') for line in lines):
        raise RuntimeError('benchmark did not produce exactly 200 frame samples')
    frames = [int(line.split('=', 1)[1]) for line in lines]
    if any(frame < 0 for frame in frames):
        raise RuntimeError('negative frame duration')
    return {'wall_ms': elapsed, 'cpu_ms': (usage.ru_utime + usage.ru_stime) * 1000,
            'peak_rss_kib': usage.ru_maxrss, 'frame_us': frames}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--runs', type=int, default=5)
    parser.add_argument('--warmups', type=int, default=1)
    parser.add_argument('--timeout', type=float, default=120)
    parser.add_argument('--output', type=Path)
    args = parser.parse_args()
    if args.runs < 1 or args.warmups < 0 or not math.isfinite(args.timeout) or args.timeout <= 0:
        parser.error('runs must be positive, warmups nonnegative and timeout finite and positive')
    if platform.system() != 'Linux' or not hasattr(os, 'wait4'):
        parser.error('Linux with wait4 is required')
    with tempfile.TemporaryDirectory(prefix='rve-virtual-benchmark-') as directory:
        binary = Path(directory) / 'rve-virtual-benchmark'
        subprocess.run([str(ZINC), 'build', '--offline', '--locked',
                        str(PROJECT), '-o', str(binary)], cwd=ROOT, check=True)
        binary_sha256 = digest(binary)
        for _ in range(args.warmups):
            measure(binary, args.timeout)
        samples = [measure(binary, args.timeout) for _ in range(args.runs)]
    frames = sorted(frame for sample in samples for frame in sample['frame_us'])
    revision = subprocess.run(['git', 'rev-parse', 'HEAD'], cwd=ROOT, capture_output=True, text=True)
    report = {'environment': {'platform': platform.platform(), 'machine': platform.machine(),
                              'cpu_count': os.cpu_count(), 'renderer': 'SDL dummy / software',
                              'frame_clock': 'SDL performance counter; values truncated to microseconds', 'logical_rows': 10000,
                              'pool_nodes': 16, 'frames_per_run': 200, 'warmups': args.warmups,
                              'git_revision': revision.stdout.strip() if revision.returncode == 0 else None,
                              'compiler_sha256': digest(ZINC.parent.parent / 'build/zincc'),
                              'executable_sha256': binary_sha256, 'rve_sources_sha256': source_digest()},
              'summary': {'runs': args.runs, 'median_wall_ms': statistics.median(s['wall_ms'] for s in samples),
                          'median_cpu_ms': statistics.median(s['cpu_ms'] for s in samples),
                          'median_peak_rss_kib': statistics.median(s['peak_rss_kib'] for s in samples),
                          'median_frame_us': statistics.median(frames),
                          'p95_frame_us': frames[math.ceil(.95 * len(frames)) - 1]},
              'samples': samples}
    text = json.dumps(report, indent=2) + '\n'
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(text)
    print(json.dumps(report['summary'], indent=2))


if __name__ == '__main__':
    main()
