""" Run a suite of benchmarks for AGD streaming"""
import argparse
import sys
from silver_river.suite.collect import collect
from silver_river.suite.launch import launch
from silver_river.suite.cleanup import cleanup
from silver_river.suite.preflight import PreflightError, preflight
from silver_river.suite.smoke import smoke
from pathlib import Path

from silver_river.suite.state import new_suite_id

def cmd_check(args) -> None:
    try:
        plans, warnings = preflight(args.root, args.targets)
        print("targets:")
        for plan in plans:
            print(f"{plan.name}")
            print(f"\t{plan.settings.label}")
            print(f"\t{plan.settings.role}")
            print(f"\t{plan.deploy.model_dump_json()}")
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

def cmd_cleanup(args) -> None:
    try:
        result = cleanup(args.root, args.suite_id, args.all, args.yes)
    except Exception as e:
        print(f"{type(e).__name__}: {e}")
        sys.exit(2)
    sys.exit(result)

def cmd_launch(args) -> None:
    suite_id = new_suite_id()
    try:
        state = launch(args.root, args.targets, suite_id)
    except PreflightError as e:
        print("Errors found:")
        for error in e.errors:
            print(f"{error}")
        if e.warnings:
            print("Warning!")
            for warning in e.warnings:
                print(f"{warning}")
        sys.exit(2)
    except Exception as e:
        print(f"{type(e).__name__}: {e}") 
        print(f"run: silver-river-suite cleanup {suite_id}")
        sys.exit(2)
    
    print(f"launched {state.suite_id}, check back in ~35 mins")
    sys.exit(0)

def cmd_collect(args):
    try:
        sys.exit(collect(args.root, args.suite_id, args.keep))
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

    run_cleanup = command.add_parser("cleanup", help="teardown remote machines")
    run_cleanup.add_argument("--root", type=Path, default=Path.cwd(), help="root directory where the targets/ folder lives")
    run_cleanup.add_argument("--all", action="store_true", help="destroy all machines that are currently live")
    run_cleanup.add_argument("--yes", action="store_true", help="automatically agree to all prompts")
    run_cleanup.add_argument("suite_id", nargs="?", help="teardown a suite by the given id")
    run_cleanup.set_defaults(func=cmd_cleanup)

    run_launch=command.add_parser("launch", help="run a benchmarking suite")
    run_launch.add_argument("--root", type=Path, default=Path.cwd(), help="root directory where the targets/ folder lives")
    run_launch.add_argument("targets", nargs="+", help="targets to benchmark (names of files in targets/)")
    run_launch.set_defaults(func=cmd_launch)

    run_collect=command.add_parser("collect", help="collect stats from the benchmark suite")
    run_collect.add_argument("--root", type=Path, default=Path.cwd(), help="root directory where the targets/ folder lives")
    run_collect.add_argument("--keep", action="store_true", help="don't destroy collected boxes")
    run_collect.add_argument("suite_id", nargs="?", help="collect stats from this suite")
    run_collect.set_defaults(func=cmd_collect)

    return p

def main() -> None:
    cli = build_cli()
    args = cli.parse_args()
    args.func(args)

if __name__ == "__main__":
    main()