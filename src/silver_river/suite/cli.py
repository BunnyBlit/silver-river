""" Run a suite of benchmarks for AGD streaming"""
import argparse
import sys
from silver_river.suite.preflight import PreflightError, preflight
from silver_river.suite.smoke import smoke
from pathlib import Path

def cmd_check(args) -> None:
    try:
        plans, warnings = preflight(args.root, args.targets)
        print("targets:")
        for plan in plans:
            print(f"{plan.name}")
            print(f"\t{plan.settings.label}")
            print(f"\t{plan.settings.role}")
            print(f"\t{plan.deploy.size}")
            print(f"\t{plan.settings.duration}") 

        if warnings:
            print("Warning!")
            for warning in warnings:
                print(f"{warning}")
    except PreflightError as e:
        print("Errors found:")
        for error in e.errors:
            print(f"{error}")
        if e.warnings:
            print("Warning!")
            for warning in e.warnings:
                print(f"{warning}")
        sys.exit(2)

def cmd_smoke(args) -> None:
    try:
        smoke(args.root, args.targets)
    except Exception as e:
        print(f"{type(e).__name__}: {e}")
        sys.exit(2)

def build_cli() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="Script for running a Brawler AGD streaming benchmark suite")
    command = p.add_subparsers(dest="command", required=True, help="subcommands")
    check = command.add_parser("check", help="validate a set of targets")
    check.add_argument("--root", type=Path, default=Path.cwd(), help="root directory where the targets/ folder lives")
    check.add_argument("targets", nargs="+", help="targets to validate (names of files in targets/)")
    check.set_defaults(func=cmd_check)

    run_smoke = command.add_parser("smoke", help="run a smoke test on a set of target")
    run_smoke.add_argument("--root", type=Path, default=Path.cwd(), help="root directory where the targets/ folder lives")
    run_smoke.add_argument("targets", nargs="+", help="targets to smoke test (names of files in targets/)")
    run_smoke.set_defaults(func=cmd_smoke)

    return p

def main() -> None:
    cli = build_cli()
    args = cli.parse_args()
    args.func(args)

if __name__ == "__main__":
    main()