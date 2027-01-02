# Zinc Calculator

An independently implemented calculator inspired by basic desktop calculator
workflows. It uses Zinc and RVE, and does not use GNOME Calculator source code.

```sh
zinc/bin/zinc build --offline --locked examples/rve-calculator
examples/rve-calculator/build/rve-calculator
```

Type an expression and press Enter, or use the on-screen keypad. The evaluator
supports decimal numbers, scientific notation (for example `1.5e-3`), parentheses,
unary signs, and `+`, `-`, `*`, `/` with standard precedence. Postfix `%` divides
its preceding value by 100, so `200 * 10%` is 20 and `200 + 10%` is 200.1.
Exponents are limited to -308 through 308. `Ans` refers to the last successful result at full internal
floating-point precision. After a successful calculation, pressing an operator or `%`
on the keypad starts an expression with `Ans`; pressing a digit starts a new
expression. Clear removes the expression but keeps `Ans`. It reports invalid expressions, division by zero, nesting
beyond 32 levels, expressions longer than 256 bytes, and intermediate magnitudes
greater than 10^12. Results display up to 15 significant decimal digits using
floating-point arithmetic; this is not arbitrary-precision decimal arithmetic.
The last five successful calculations are kept in memory, and selecting a history
entry reuses its displayed result. Enter and a trailing `=` evaluate; Escape
clears the expression. The `sqrt`, `x²`, `1/x`, and `+/-` buttons operate on the
expression or the last answer. This is a basic prototype, not GNOME Calculator's full
scientific, financial, unit conversion, or arbitrary-precision implementation.
RVE runs on Linux and Windows and requires its documented native libraries.

`^` raises a number to a whole-number exponent between -1000 and 1000. Powers
associate right to left (`2^3^2` is 512), and bind more tightly than unary
minus (`-2^2` is -4). A fractional exponent is reported as unsupported.
`sqrt(expression)` accepts nonnegative values. History lasts for the current
session and is not persisted to disk.
`0^0` is reported as undefined. Unlike GNOME Calculator, `200 + 10%` uses
postfix arithmetic and returns `200.1`; complex results are not supported.
See [GNOME comparison](GNOME_COMPARISON.md) for the tested common cases and
known differences, including fractional powers and scientific notation.
