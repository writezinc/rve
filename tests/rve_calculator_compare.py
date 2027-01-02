#!/usr/bin/env python3
"""Compare the supported common subset with an installed GNOME Calculator."""
import argparse
from decimal import Decimal, InvalidOperation
import json
import os
from pathlib import Path
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
COMMON = ['2+3*4', '(2+3)*4', '-2^2', '(-2)^3', '2^-3', '2^3^2',
          '0.1+0.2', '1/7', '1/3', 'sqrt(2)', 'sqrt(144)', '200*10%', '200/10%']
DIFFERENCES = ['200+10%', '200-10%', '4^0.5', 'sqrt(-1)', '1e-6']
ERRORS = ['1/0', '0^0']


def run(command, env):
    result = subprocess.run(command, env=env, capture_output=True, text=True, timeout=15)
    return {'status': result.returncode, 'stdout': result.stdout.strip(),
            'stderr': result.stderr.strip()}


def error_lines(value):
    return '\n'.join(line for line in value.splitlines() if line.startswith('Error:'))


def decimal(value):
    return Decimal(value.replace('−', '-'))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--gnome', default='gnome-calculator')
    parser.add_argument('--output', type=Path)
    args = parser.parse_args()
    env = os.environ.copy()
    env.update(LC_ALL='C', GSETTINGS_BACKEND='memory')
    version = run([args.gnome, '--version'], env)
    if version['status']:
        raise RuntimeError('GNOME Calculator version command failed')
    with tempfile.TemporaryDirectory(prefix='rve-calc-compare-') as directory:
        zinc = str(Path(directory) / 'calculator')
        subprocess.run([os.environ.get('ZINC') or str(ROOT / 'zinc/bin/zinc'), str(ROOT / 'tests/rve_calculator_cli.zn'), '-o', zinc],
                       cwd=ROOT, check=True)
        cases = []
        for category, expressions in [('common', COMMON), ('error', ERRORS), ('difference', DIFFERENCES)]:
            for expression in expressions:
                our = run([zinc, expression], env)
                reference = run([args.gnome, '--solve', expression], env)
                # Omit unrelated runtime warnings with timestamps and PIDs.
                reference['stderr'] = error_lines(reference['stderr'])
                case = {'category': category, 'expression': expression, 'zinc': our, 'gnome': reference}
                if category == 'common':
                    if our['status'] or reference['status']:
                        raise RuntimeError(f'common expression failed: {case}')
                    try:
                        a, b = decimal(our['stdout']), decimal(reference['stdout'])
                    except InvalidOperation as exc:
                        raise RuntimeError(f'non-numeric output: {case}') from exc
                    # GNOME displays a rounded answer, so compare displayed values
                    # with both an absolute and a relative tolerance.
                    if abs(a - b) > max(Decimal('0.0000000005'), abs(b) * Decimal('0.000000001')):
                        raise RuntimeError(f'common expression mismatch: {case}')
                if category == 'error' and (our['status'] == 0 or reference['status'] == 0):
                    raise RuntimeError(f'expected both calculators to reject: {case}')
                cases.append(case)
    result = {'gnome_version': version['stdout'] or version['stderr'], 'locale': 'C', 'cases': cases,
              'comparison': 'GNOME displayed values compared with absolute 5e-10 or relative 1e-9 tolerance; known differences are informational.'}
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(result, indent=2, ensure_ascii=False) + '\n')
    print(f"{result['gnome_version']}: {len(COMMON)} common expressions and {len(ERRORS)} error cases passed; {len(DIFFERENCES)} differences recorded")


if __name__ == '__main__':
    main()
