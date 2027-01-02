import json
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import unittest

from rve_frontend import SourceError, translate


FRONTEND = Path(__file__).resolve().parent
PACKAGE = FRONTEND.parent
ZINC = Path(os.environ.get("ZINC") or PACKAGE / "zinc" / "bin" / "zinc")


class FrontendTests(unittest.TestCase):
    def test_preserves_source_lines_comments_and_literals(self):
        source = "\n".join([
            "use 'rve' as ui",
            "fn main [] int [",
            "    # state int pretend = [1",
            "    state str remark = 'set quantity = 0 ] \\' # quoted'",
            "    state int quantity = 1   # preserve spacing",
            "    derive int amount = quantity mul [2 add 3]",
            "    set remark = 'unchanged'",
            "    = 0",
            "]",
        ])
        lowered = translate(source)
        self.assertEqual(lowered.count("\n"), source.count("\n"))
        self.assertIn("    # state int pretend = [1", lowered)
        self.assertIn("[\'set quantity = 0 ] \\' # quoted\']", lowered)
        self.assertIn("ui.state_int [1]   # preserve spacing", lowered)
        self.assertIn("ui.derive_mul [quantity], [ui.derive_add", lowered)
        self.assertIn("ui.set_text remark, ['unchanged']", lowered)

    def test_diagnostics_point_to_invalid_uses(self):
        cases = [
            (
                "state int amount = 0",
                "function body",
            ),
            (
                "fn main [] int [\n    state bool amount = true\n]",
                "supports int and str",
            ),
            (
                "fn main [] int [\n    derive int amount = future add 1\n]",
                "unknown reactive dependency 'future'",
            ),
            (
                "fn main [] int [\n    state str title = ''\n    derive int n = title\n]",
                "dependency 'title' must be an integer",
            ),
            (
                "fn main [] int [\n    state int n = 1\n    derive int amount = n\n    set amount = 5\n]",
                "derived state 'amount' is read-only",
            ),
            (
                "fn main [] int [\n    state int n = 1\n    if [true] [n = 9]\n]",
                "reactive handles cannot be reassigned",
            ),
            (
                "fn main [] int [\n    if [true] [\n        state int inner = 5\n    ]\n    set inner = 4\n]",
                "unknown reactive state 'inner'",
            ),
            (
                "fn main [] int [\n    state int n = 1\n    derive int total = n unknown 2\n]",
                "unsupported operator in derived expression",
            ),
        ]
        for suffix, message in cases:
            with self.subTest(suffix=suffix):
                with self.assertRaisesRegex(SourceError, message):
                    translate("use 'rve' as ui\n" + suffix)

    def test_all_derived_operators_and_precedence(self):
        prefix = "use 'rve' as ui\nfn main [] int [\n    state int a = 10\n    state int b = 2\n"
        for op in ("div", "mod", "min", "max", "eq", "ne", "lt", "le", "gt", "ge"):
            with self.subTest(op=op):
                result = translate(prefix + f"    derive int value = a {op} b\n]\n")
                self.assertIn(f"ui.derive_{op} [a], [b]", result)
        result = translate(prefix + "    derive int value = a add b mul 2 max 3 eq 14\n]\n")
        self.assertIn("ui.derive_eq [ui.derive_max [ui.derive_add [a], [ui.derive_mul [b],", result)
        result = translate(prefix + "    derive int value = a sub b sub 1\n]\n")
        self.assertIn("ui.derive_sub [ui.derive_sub [a], [b]],", result)

    def test_regular_zinc_source_is_unchanged(self):
        source = (
            "fn print_demo [] int [\r\n"
            "    io.print 'a multiline string\r\n"
            "state int unchanged = [1]\r\n"
            "# still inside the string'\r\n"
            "    = 0\r\n"
            "]\r\n"
        )
        self.assertEqual(translate(source), source)

    def test_rve_namespace_can_itself_be_named_state(self):
        source = (
            "use 'rve' as state\n"
            "fn main [] int [\n"
            "    state int quantity = 1\n"
            "    state.number quantity\n"
            "    = state.get_int quantity\n"
            "]\n"
        )
        lowered = translate(source)
        self.assertIn("int quantity = state.state_int [1]", lowered)
        self.assertIn("state.number quantity", lowered)

    def test_build_failure_preserves_existing_output_and_cleans_up(self):
        with TemporaryDirectory(prefix="rve-build-test-") as temporary:
            project = Path(temporary)
            source = project / "app.rve.zn"
            source.write_text("use 'rve' as ui\nfn main [] int [\n    state int n = 1\n]\n", encoding="utf-8")
            binary = project / "app"
            binary.write_bytes(b"previous executable")
            compiler = project / "fake-zinc"
            compiler.write_text(
                "#!/usr/bin/env python3\n"
                "import sys\n"
                "print(f'{sys.argv[1]}:3:2: error: bad expression', file=sys.stderr)\n"
                "sys.exit(1)\n",
                encoding="utf-8",
            )
            compiler.chmod(0o755)
            result = subprocess.run(
                ["python3", FRONTEND / "rve_frontend.py", source, "--build",
                 "--zinc", compiler, "-o", binary],
                capture_output=True, text=True, timeout=10,
            )
            self.assertEqual(result.returncode, 1)
            self.assertIn(f"{source}:3:2: error", result.stderr)
            self.assertEqual(binary.read_bytes(), b"previous executable")
            self.assertFalse(list(project.glob(".rve-generated-*")))
            self.assertFalse(list(project.glob(".rve-build-*")))

    def test_real_package_build_and_native_reactivity(self):
        with TemporaryDirectory(prefix="rve-frontend-") as temporary:
            project = Path(temporary)
            package_path = json.dumps(os.path.relpath(PACKAGE, project))
            (project / "zinc.toml").write_text(
                '[package]\nname = "rve-frontend-test"\nversion = "0.1.0"\n'
                'entry = "main.zn"\n\n[dependencies]\n'
                f'rve = {{ path = {package_path} }}\n',
                encoding="utf-8",
            )
            entry = project / "main.zn"
            (project / "helper.zn").write_text(
                "pub fn value [] int [ = 7 ]\n", encoding="utf-8",
            )
            example = "use './helper.zn' as helper\n" + (FRONTEND / "example.rve.zn").read_text(encoding="utf-8")
            example = example.replace("fn main [] int [", "fn show_example [] int [", 1)
            compiler = ZINC
            entry.write_text(example + """
fn main [] int [
    if [helper.value [] ne 7] [ = 15 ]
    state int quantity = 2
    state int price = 12
    state str customer = 'old'
    derive int total = price mul quantity add 1
    derive int grouped = price mul [quantity add 1]
    derive int read_only = quantity
    derive int divided = price div quantity
    derive int remainder = price mod quantity
    derive int smaller = price min quantity
    derive int larger = price max quantity
    derive int equality = price eq quantity
    derive int inequality = price ne quantity
    derive int below = price lt quantity
    derive int at_most = price le quantity
    derive int above = price gt quantity
    derive int at_least = price ge quantity
    derive int zero_division = price div [quantity sub quantity]
    derive int ordered = price add quantity mul 2 max 3 eq 16
    state int minimum = 0 sub 2147483647 sub 1
    derive int negative_one = 0 sub 1
    derive int overflow_division = minimum div negative_one
    derive int overflow_remainder = minimum mod negative_one
    if [ui.get_int overflow_division ne ui.get_int minimum] [ = 13 ]
    if [ui.get_int overflow_remainder ne 0] [ = 14 ]
    if [ui.get_int divided ne 6 or ui.get_int remainder ne 0] [ = 6 ]
    if [ui.get_int smaller ne 2 or ui.get_int larger ne 12] [ = 7 ]
    if [ui.get_int equality ne 0 or ui.get_int inequality ne 1] [ = 8 ]
    if [ui.get_int below ne 0 or ui.get_int at_most ne 0] [ = 9 ]
    if [ui.get_int above ne 1 or ui.get_int at_least ne 1] [ = 10 ]
    if [ui.get_int zero_division ne 0 or ui.get_int ordered ne 1] [ = 11 ]
    if [ui.get_int total ne 25 or ui.get_int grouped ne 36] [ = 1 ]
    if [ui.set_int read_only, 5] [ = 2 ]
    if [true] [
        state int other = 3
        set quantity = [ui.get_int other] add 2
    ]
    if [false] [
        set quantity = 9
    ] else [
        set customer = 'Zinc'
    ]
    if [ui.get_int total ne 61 or ui.get_int grouped ne 72] [ = 3 ]
    if [ui.get_int read_only ne 5] [ = 4 ]
    if [ui.get_int divided ne 2 or ui.get_int remainder ne 2 or ui.get_int smaller ne 5] [ = 12 ]
    if [not str.eq [ui.get_text customer], 'Zinc'] [ = 5 ]
    ui.close []
    = 0
]
""", encoding="utf-8")
            subprocess.run(
                ["python3", FRONTEND / "rve_frontend.py", entry, "--build",
                 "--zinc", compiler, "-o", project / "verify"],
                check=True, timeout=120,
            )
            subprocess.run([project / "verify"], check=True, timeout=10)


if __name__ == "__main__":
    unittest.main()
