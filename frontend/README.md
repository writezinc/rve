# RVE source frontend

This opt-in Python 3.9+ tool generates ordinary Zinc from single-line RVE
statements inside a Zinc function, conditional, or loop body. It uses the
public `rve` package API, so the generated file builds with the existing Zinc
compiler and the project's usual manifest.

```zn
use 'rve' as ui

fn main [] int [
    state int price = 1500
    state int quantity = 1
    derive int total = price mul quantity

    set quantity = 5
    int order_total = ui.get_int total
    ui.close []
    if [order_total ne 7500] [ = 1 ]
    = 0
]
```

- `state int` and `state str` create observable state handles. Pass the handle
  directly to widgets such as `ui.slider`, `ui.input`, and `ui.text_from`. Read
  its value in a regular Zinc expression with `ui.get_int` or `ui.get_text`.
- `derive int` creates a read-only integer handle. Its expression accepts
  previously declared integer handles, nonnegative integer literals, and
  `add`, `sub`, `mul`, `div`, `mod`, `min`, `max`, `eq`, `ne`,
  `lt`, `le`, `gt`, and `ge`. Square brackets group expressions.
  Multiplication, division and remainder bind most tightly, then addition and
  subtraction, min and max, and finally comparisons. Operators at the same
  precedence associate left. Comparisons yield 1 or 0. Division or remainder
  by zero yields 0. The INT_MIN / -1 result wraps to INT_MIN and its remainder
  is 0.
  Express negative constants as `[0 sub 1]`.
- `set name = expression` changes writable state. Its right side is an
  ordinary Zinc expression, with the state value available through the getter.
  Multiple explicit writes can use the regular RVE batch API.
- State declarations are visible in their own lexical block and nested
  blocks after the declaration. Handles and their dependencies live until
  `ui.close`. Repeated execution of a declaration creates a fresh handle
  in the runtime's bounded graph.

The frontend reports invalid declarations and reactive dependencies against
the original file and preserves physical line numbers in the generated
source. Zinc checks ordinary expressions and reports their generated file
locations. Keep generated files beside their source when using relative
imports.

To compile an existing RVE source in a Zinc package with its normal relative
imports and dependencies, use the opt-in build command:

```sh
python3 frontend/rve_frontend.py path/to/app/src/main.rve.zn \
  --build --zinc "$PWD/zinc/bin/zinc" -o path/to/app/build/app
```

The output directory must exist. The generated source is a unique temporary
sibling of the input, and the executable replaces the destination only after
compilation succeeds. Zinc diagnostics are mapped back to the original source
path and line. Columns on transformed lines refer to the generated Zinc code.
The command uses the existing Zinc file compiler and installed dependencies.
It does not invoke package lockfile checks. Run `zinc/bin/zinc check --locked` on
the package separately when a locked build is required.

From the root of this repository, with Zinc built in its `zinc` folder and
RVE's native dependencies installed, generate and build the interactive order
example:

```sh
zinc/bin/zinc init build/rve-frontend-demo rve-frontend-demo
zinc/bin/zinc add rve --path ../.. build/rve-frontend-demo
python3 frontend/rve_frontend.py frontend/example.rve.zn \
  -o build/rve-frontend-demo/src/main.zn
zinc/bin/zinc build build/rve-frontend-demo --offline
./build/rve-frontend-demo/build/rve-frontend-demo
```

Run the frontend tests with `python3 frontend/test_frontend.py`.
