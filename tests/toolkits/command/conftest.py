"""Shared helpers for the command toolkit tests."""

from pathlib import Path


def _script(scripts: Path, name: str, body: str) -> None:
    (scripts / f"{name}.py").write_text(body, encoding="utf-8")


def _exit_script(scripts: Path, name: str, code: int, output: str = "") -> None:
    _script(scripts, name, f"import sys\nprint({output!r})\nsys.exit({code})\n")


def _writes_report(scripts: Path, xml: str, code: int) -> None:
    _script(
        scripts,
        "test",
        "import pathlib, sys\n"
        "pathlib.Path('out').mkdir(exist_ok=True)\n"
        f"pathlib.Path('out/junit.xml').write_text({xml!r})\n"
        "print('runner output')\n"
        f"sys.exit({code})\n",
    )
