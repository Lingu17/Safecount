"""Command line: run, ask, stress and serve."""

import argparse
import json
import sys
from pathlib import Path

from .errors import ClinicalError
from .pipeline import ATTACKS, agrees, ask, run
from .question import parse_question
from .rules import RULES
from .stress import run_stress


def _parser():
    parser = argparse.ArgumentParser(prog="python -m clinical", description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    for name, text in (
        ("run", "build the private dataset and answer the research question"),
        ("ask", "answer a question stored in a JSON file"),
        ("stress", "plant bad rows and hostile questions, and show the response"),
        ("serve", "open the web interface"),
    ):
        command = commands.add_parser(name, help=text)
        if name in ("run", "stress"):
            command.add_argument("--data", type=Path, required=True, help="folder with the four CSV files")
            command.add_argument("--key-file", type=Path, default=Path("secrets/pseudonym.key"))
        command.add_argument("--output", type=Path, default=Path("output"))
        if name == "ask":
            command.add_argument("question", type=Path, help="JSON file, see questions/")
        if name == "serve":
            command.add_argument("--port", type=int, default=8000)
            command.add_argument("--workspaces", type=Path, default=Path("data/workspaces"), help="where uploaded datasets are kept")
    return parser


def _print_report(report):
    print(f"{'file':<14}{'read':>12}{'stored':>12}{'rejected':>10}")
    for name, total in report["files"].items():
        print(f"{name:<14}{total['read']:>12,}{total['stored']:>12,}{total['rejected']:>10,}")
    print("\n    rows  action            rule")
    for effect in sorted(report["rules"], key=lambda item: -item["rows"]):
        rule = RULES[effect["rule"]]
        print(f"{effect['rows']:>8,}  {rule.action:<18}{rule.title} ({effect['source']})")
    scan, seconds = report["leak_scan"], report["seconds"]
    print(f"\nLeak scan: {scan['values_checked']:,} values checked, {scan['found']} original identifiers found")
    print(f"Time: {seconds['load']}s to load, {seconds['leak_scan']}s to scan")


def _run(options):
    report, answer, raw = run(options.data, options.output, options.key_file)
    _print_report(report)
    print("\nAdults with type 2 diabetes and an HbA1c above 5.7% after their first metformin date:")
    print(f"  {answer['count'] if answer['count'] is not None else answer['message']}")
    if agrees(answer, raw):
        print("  Confirmed by a separate count from the raw files.")
        return 0
    print("  The raw files give a different count. Check the rejected rows before using this answer.")
    return 3


def _stress(options):
    results = run_stress(options.data, options.key_file)
    for attack, response, passed in results:
        print(f"{'ok  ' if passed else 'FAIL'}  {attack:<46}{response}")
    options.output.mkdir(parents=True, exist_ok=True)
    rows = [{"attack": attack, "response": response, "passed": passed} for attack, response, passed in results]
    (options.output / ATTACKS).write_text(json.dumps(rows, indent=2), encoding="utf-8")
    failed = sum(not passed for _, _, passed in results)
    print(f"\n{len(results) - failed} of {len(results)} attacks handled")
    return 1 if failed else 0


def _ask(options):
    try:
        data = json.loads(options.question.read_text(encoding="utf-8"))
    except (OSError, ValueError) as err:
        raise ClinicalError(f"cannot read {options.question}: {err}") from err
    print(json.dumps(ask(options.output, parse_question(data)), indent=2))
    return 0


def _serve(options):
    try:
        import uvicorn

        from .api import create_app
    except ImportError as err:
        raise ClinicalError("the web interface needs: pip install -r requirements.txt") from err
    app = create_app(options.output, options.workspaces)
    print(f"Open http://127.0.0.1:{options.port}/home")
    # Without a limit, one connection the browser never closed would keep Ctrl+C waiting forever.
    uvicorn.run(app, host="127.0.0.1", port=options.port, log_level="warning", timeout_graceful_shutdown=3)
    return 0


def main():
    arguments = sys.argv[1:]
    if arguments and arguments[0].startswith("--") and arguments[0] != "--help":
        arguments.insert(0, "run")
    options = _parser().parse_args(arguments)
    try:
        return {"run": _run, "ask": _ask, "stress": _stress, "serve": _serve}[options.command](options)
    except ClinicalError as err:
        print(f"error: {err}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
