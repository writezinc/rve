#!/usr/bin/env python3
"""Lower RVE declarations and mutations to ordinary Zinc source."""

import argparse
from bisect import bisect_right
from dataclasses import dataclass
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import os


TOKENS = re.compile(
    r"(?P<string>'(?:\\[\s\S]|[^'\\])*')"
    r"|(?P<comment>\#[^\n]*)|(?P<space>[ \r\t\n]+)"
    r"|(?P<name>[A-Za-z_][A-Za-z_0-9]*)|(?P<integer>[0-9]+)"
    r"|(?P<symbol>.)"
)
# Precedence follows Zinc for arithmetic and comparisons. min/max bind
# between comparisons and arithmetic, and may be grouped with brackets.
OPERATORS = {
    "eq": 1, "ne": 1, "lt": 1, "le": 1, "gt": 1, "ge": 1,
    "min": 2, "max": 2,
    "add": 3, "sub": 3,
    "mul": 4, "div": 4, "mod": 4,
}


@dataclass(frozen=True)
class Token:
    text: str
    kind: str
    start: int
    end: int
    line: int


class SourceError(Exception):
    def __init__(self, token, message):
        super().__init__(message)
        self.token = token


def tokenize(source):
    line_starts = [0, *(item.end() for item in re.finditer("\n", source))]
    tokens = []
    for match in TOKENS.finditer(source):
        if match.lastgroup not in {"comment", "space"}:
            token = Token(
                match[0], match.lastgroup, match.start(), match.end(),
                bisect_right(line_starts, match.start()),
            )
            if token.text == "'":
                raise SourceError(token, "unterminated Zinc string")
            tokens.append(token)
    return tokens


def brackets(tokens):
    opening = []
    pairs = {}
    for index, token in enumerate(tokens):
        if token.text == "[":
            opening.append(index)
        elif token.text == "]":
            if not opening:
                raise SourceError(token, "closing bracket has no opener")
            pairs[opening.pop()] = index
    if opening:
        raise SourceError(tokens[opening[-1]], "opening bracket has no closer")
    return pairs


def statement_blocks(tokens, pairs):
    """Identify Zinc function, conditional and loop bodies within brackets."""
    bodies = set()
    function_bodies = set()
    body_ends = set()
    for index, token in enumerate(tokens):
        start_of_line = index == 0 or tokens[index - 1].line < token.line
        if not start_of_line and index - 1 not in bodies and index - 1 not in body_ends:
            continue
        head = index + 1 if token.text == "pub" else index
        if head >= len(tokens):
            continue
        keyword = tokens[head].text
        body = None
        if keyword == "fn" and head + 2 in pairs:
            after_arguments = pairs[head + 2] + 1
            current = after_arguments
            # A type name, optional qualifier and pointer marker may precede
            # the body. Stop at the first token that cannot be part of a type.
            while current < len(tokens) and tokens[current].line == tokens[after_arguments - 1].line:
                candidate = tokens[current]
                if candidate.text == "[":
                    body = current
                    break
                if candidate.kind != "name" and candidate.text != ".":
                    break
                current += 1
            if body is None and current in pairs:
                body = current
            if body is not None:
                function_bodies.add(body)
        elif keyword in {"if", "while"} and head + 1 in pairs:
            body = pairs[head + 1] + 1
        elif keyword == "else":
            body = head + 1
        elif keyword == "loop" and head + 4 < len(tokens) and tokens[head + 2].text == "in":
            body = head + 4
        if body in pairs:
            bodies.add(body)
            body_ends.add(pairs[body])
    return bodies, function_bodies


def runtime_alias(tokens):
    """Find a top-level full import of the public RVE package."""
    depth = 0
    for index, token in enumerate(tokens):
        if token.text == "[":
            depth += 1
        elif token.text == "]":
            depth -= 1
        elif depth == 0 and token.text == "use":
            imported = tokens[index + 1:index + 5]
            if (
                len(imported) >= 3
                and imported[0].text == "'rve'"
                and imported[1].text == "as"
                and imported[2].kind == "name"
                and (len(imported) == 3 or imported[3].text != "only")
            ):
                return imported[2].text
    return None


def lookup(scopes, name):
    for scope in reversed(scopes):
        if name in scope:
            return scope[name]
    return None


def is_directive(tokens, index):
    marker = tokens[index]
    prefix = tokens[index + 1:index + 3]
    if len(prefix) < 2 or prefix[-1].line != marker.line or prefix[0].kind != "name":
        return False
    if marker.text == "set":
        return prefix[1].text == "="
    return marker.text in {"state", "derive"} and prefix[1].kind == "name"


class DerivedExpression:
    """Parse the side-effect-free subset supported by the integer graph."""

    def __init__(self, tokens, scopes, alias):
        self.tokens = tokens
        self.scopes = scopes
        self.alias = alias
        self.index = 0

    def peek(self):
        if self.index < len(self.tokens):
            return self.tokens[self.index]
        return None

    def operand(self, depth):
        token = self.peek()
        if token is None:
            raise SourceError(self.tokens[-1], "expected an integer dependency or literal")
        self.index += 1
        if token.text == "[":
            if depth >= 64:
                raise SourceError(token, "derived expressions support up to 64 nested groups")
            value = self.expression(1, depth + 1)
            close = self.peek()
            if close is None or close.text != "]":
                raise SourceError(close or token, "expected ']' in derived expression")
            self.index += 1
            return value

        if token.kind == "integer":
            digits = token.text.lstrip("0") or "0"
            if len(digits) > 10 or int(digits) > 2147483647:
                raise SourceError(token, "integer literal exceeds Zinc int range")
            return f"{self.alias}.state_int {digits}", False

        if token.kind == "name":
            binding = lookup(self.scopes, token.text)
            if binding is None:
                raise SourceError(token, f"unknown reactive dependency '{token.text}'")
            if binding == "text":
                raise SourceError(token, f"dependency '{token.text}' must be an integer")
            return token.text, False

        raise SourceError(token, "expected an integer dependency, literal or '['")

    def expression(self, precedence, depth):
        left, derived = self.operand(depth)
        operator = self.peek()
        while operator is not None and OPERATORS.get(operator.text, 0) >= precedence:
            self.index += 1
            right, _ = self.expression(OPERATORS[operator.text] + 1, depth)
            left = f"{self.alias}.derive_{operator.text} [{left}], [{right}]"
            derived = True
            operator = self.peek()
        return left, derived

    def lower(self):
        if len(self.tokens) > 257:
            raise SourceError(self.tokens[257], "derived expression is too long")
        value, derived = self.expression(1, 0)
        trailing = self.peek()
        if trailing is not None:
            raise SourceError(trailing, "unsupported operator in derived expression")
        if derived:
            return value
        # Even a single input produces a read-only handle.
        return f"{self.alias}.derive_add [{value}], [{self.alias}.state_int 0]"


def rewrite(statement, scopes, alias, source):
    marker = statement[0]
    if alias is None:
        raise SourceError(marker, "add an RVE import such as use 'rve' as ui")
    if marker.text == "set":
        if len(statement) < 4 or statement[1].kind != "name" or statement[2].text != "=":
            raise SourceError(marker, "expected set name = expression")
        name = statement[1]
        binding = lookup(scopes, name.text)
        if binding is None:
            raise SourceError(name, f"unknown reactive state '{name.text}'")
        if binding == "derived":
            raise SourceError(name, f"derived state '{name.text}' is read-only")
        value = source[statement[3].start:statement[-1].end]
        return f"{alias}.set_{binding} {name.text}, [{value}]"

    if (
        len(statement) < 5 or statement[1].kind != "name"
        or statement[2].kind != "name" or statement[3].text != "="
    ):
        raise SourceError(marker, f"expected {marker.text} type name = expression")
    datatype, name = statement[1:3]
    if lookup(scopes, name.text) is not None:
        raise SourceError(name, f"duplicate reactive name '{name.text}' in this scope")
    if marker.text == "derive":
        if datatype.text != "int":
            raise SourceError(datatype, "derive supports int declarations")
        value = DerivedExpression(statement[4:], scopes, alias).lower()
        scopes[-1][name.text] = "derived"
    else:
        binding = {"int": "int", "str": "text"}.get(datatype.text)
        if binding is None:
            raise SourceError(datatype, "state supports int and str declarations")
        value = source[statement[4].start:statement[-1].end]
        value = f"{alias}.state_{binding} [{value}]"
        scopes[-1][name.text] = binding
    return f"int {name.text} = {value}"


def translate(source):
    tokens = tokenize(source)
    pairs = brackets(tokens)
    bodies, function_bodies = statement_blocks(tokens, pairs)
    body_ends = {pairs[body] for body in bodies}
    alias = runtime_alias(tokens)
    scopes = []
    openings = []
    edits = []
    index = 0
    while index < len(tokens):
        token = tokens[index]
        start_of_line = index == 0 or tokens[index - 1].line < token.line
        start_of_statement = start_of_line or index - 1 in bodies or index - 1 in body_ends
        inside_body = bool(openings and openings[-1] in bodies and scopes)
        if start_of_statement and is_directive(tokens, index):
            if not inside_body or not start_of_line:
                raise SourceError(token, "RVE statements belong on their own line in a function body")
            end = index + 1
            while end < len(tokens) and tokens[end].line == token.line:
                end += 1
            for position in range(index + 1, end):
                argument = tokens[position]
                if "\n" in argument.text or (
                    argument.text == "[" and pairs[position] >= end
                ) or (argument.text == "]" and pairs[openings[-1]] == position):
                    raise SourceError(argument, "RVE statements must fit on one line")
            statement = tokens[index:end]
            replacement = rewrite(statement, scopes, alias, source)
            edits.append((token.start, statement[-1].end, replacement))
            index = end
            continue

        if (
            start_of_statement and inside_body and token.kind == "name"
            and lookup(scopes, token.text) is not None
            and index + 1 < len(tokens) and tokens[index + 1].text == "="
        ):
            raise SourceError(token, "reactive handles cannot be reassigned; use set for mutable state")

        if token.text == "[":
            openings.append(index)
            if index in function_bodies or (scopes and index in bodies):
                scopes.append({})
        elif token.text == "]":
            opening = openings.pop()
            if scopes and opening in bodies:
                scopes.pop()
        index += 1

    output = []
    previous = 0
    for start, end, replacement in edits:
        output.extend((source[previous:start], replacement))
        previous = end
    output.append(source[previous:])
    return "".join(output)


def build_source(args, output):
    """Compile a unique sibling so Zinc resolves local and package imports."""
    source_path = args.source.resolve()
    destination = args.output.absolute()
    if not destination.parent.is_dir():
        raise OSError(f"output directory does not exist: {destination.parent}")
    temporary_source = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w", encoding="utf-8", newline="", suffix=".zn",
            prefix=".rve-generated-", dir=source_path.parent, delete=False,
        ) as generated:
            temporary_source = Path(generated.name)
            generated.write(output)
        # The compiler writes intermediate files beside its output. A private
        # directory keeps concurrent builds and prior outputs independent.
        with tempfile.TemporaryDirectory(prefix=".rve-build-", dir=destination.parent) as temp:
            executable = Path(temp) / "program"
            result = subprocess.run(
                [args.zinc, str(temporary_source), "-o", str(executable), f"-O{args.opt}"],
                stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                text=True, errors="replace",
            )
            for stream, message in ((sys.stdout, result.stdout), (sys.stderr, result.stderr)):
                # Line numbers remain intact. Zinc columns refer to lowered
                # code and can differ on transformed lines.
                stream.write(message.replace(str(temporary_source), str(args.source)))
            if result.returncode:
                return result.returncode if result.returncode > 0 else 1
            os.replace(executable, destination)
    finally:
        if temporary_source is not None:
            temporary_source.unlink(missing_ok=True)
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, help="RVE-extended Zinc source file")
    parser.add_argument("-o", "--output", required=True, type=Path, help="generated .zn file")
    parser.add_argument(
        "--build", action="store_true",
        help="compile generated source with Zinc and atomically install the executable",
    )
    parser.add_argument("--zinc", default="zinc", help="Zinc executable for --build")
    parser.add_argument(
        "--opt", choices=("0", "1", "2", "3"), default="2",
        help="Zinc optimization level for --build (default: 2)",
    )
    args = parser.parse_args(argv)
    try:
        if args.source.resolve() == args.output.resolve():
            parser.error("source and output must be different files")
        source = args.source.read_bytes().decode("utf-8")
        output = translate(source)
        if args.build:
            return build_source(args, output)
        args.output.write_bytes(output.encode("utf-8"))
    except SourceError as error:
        token = error.token
        line_start = source.rfind("\n", 0, token.start) + 1
        column = len(source[line_start:token.start].encode("utf-8")) + 1
        print(f"{args.source}:{token.line}:{column}: error: {error}", file=sys.stderr)
        return 1
    except (OSError, UnicodeError) as error:
        print(f"rve_frontend: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
