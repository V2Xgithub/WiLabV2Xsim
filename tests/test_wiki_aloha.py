"""The output of `wilabv2xsim validate aloha` that the wiki prints, and the data of its figure.

The wiki check runs the Python blocks of the pages but does not compare a printed output with the
command that prints it: on 26 November the table of the Validation page and the points of its figure
still had the confidence intervals of before the exact standard error of the SB-DS PRR. This test
runs the sweep and compares.
"""

import ast
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
PAGE = ROOT / "docs" / "wiki" / "Validation.md"
FIGURES = ROOT / "tools" / "wiki" / "figures.py"
if not PAGE.exists() or not FIGURES.exists():
    pytest.skip("docs/wiki or tools/wiki is not in this tree", allow_module_level=True)


def _printed_table(text: str) -> list[str]:
    """The lines of the table that the page prints after ``wilabv2xsim validate aloha``."""
    lines = text.splitlines()
    head = next(i for i, line in enumerate(lines) if line.split()[:3] == ["N", "G", "PRR"])
    table = []
    for line in lines[head:]:
        if not line.strip() or line.startswith("```"):
            break
        table.append(line.rstrip())
    return table


def _figure_rows() -> tuple:
    """``ALOHA_ROWS`` of tools/wiki/figures.py, read without importing matplotlib."""
    for node in ast.parse(FIGURES.read_text(encoding="utf-8")).body:
        if isinstance(node, ast.Assign) and any(getattr(t, "id", None) == "ALOHA_ROWS" for t in node.targets):
            return ast.literal_eval(node.value)
    raise AssertionError("ALOHA_ROWS not found in tools/wiki/figures.py")


@pytest.mark.slow
def test_the_wiki_prints_what_validate_aloha_prints():
    out = subprocess.run([sys.executable, "-m", "wilabv2xsim.cli", "validate", "aloha"], capture_output=True,
                         text=True, check=True, cwd=ROOT).stdout
    printed = _printed_table(out)
    assert len(printed) == 9
    assert _printed_table(PAGE.read_text(encoding="utf-8")) == printed

    # N, G, S sim, half-width of the PRR, S th: the columns the figure draws
    rows = [line.split() for line in printed[1:]]
    expected = tuple((int(r[0]), float(r[1]), float(r[5]), float(r[3]), float(r[6])) for r in rows)
    assert _figure_rows() == expected
