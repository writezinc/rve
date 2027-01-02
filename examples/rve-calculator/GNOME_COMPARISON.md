# GNOME Calculator comparison

On 2026-12-09, the Zinc calculator was compared with GNOME Calculator 51.1 on
Linux x86-64, using the `C` locale and GNOME's command-line `--solve` mode.
The GNOME executable came from Arch Linux package `gnome-calculator-51.1-1`;
its detached package signature verified with the system pacman keyring. Package
SHA-256: `eaf65cbdf99479395dfe4d56817c6cb1fae64c261912a6de730dfc8fc2c0f57a`.
The GNOME package was extracted to a temporary directory, not installed.

Thirteen common expressions passed comparison with an absolute tolerance of
5e-10 or relative tolerance of 1e-9, because GNOME's CLI prints rounded values.
Both programs rejected division by zero and `0^0`. This covers a small subset;
it does not establish feature parity or correctly rounded arithmetic.

| Expression | Zinc | GNOME 51.1 | Difference |
| --- | --- | --- | --- |
| `200+10%` | `200.1` | `220` | GNOME treats this percentage relative to the preceding value; Zinc treats `%` as postfix division by 100. |
| `200-10%` | `199.9` | `180` | Same percentage difference. |
| `4^0.5` | Error | `2` | Zinc's `^` currently requires an integer exponent. |
| `sqrt(-1)` | Error | `i` | Zinc supports real values only. |
| `1e-6` | `0.000001` | approximately `-3.281718172` | Zinc interprets scientific notation; GNOME interprets the input differently. |

The complete outputs are in [gnome-comparison.json](gnome-comparison.json).
To repeat with an installed GNOME Calculator:

```sh
python3 tests/rve_calculator_compare.py --gnome gnome-calculator --output /tmp/gnome-comparison.json
```

The test checks the common subset and expected errors; it records the difference
cases for inspection instead of requiring GNOME to retain those behaviors in
future versions. GNOME settings and version can affect displayed values.
