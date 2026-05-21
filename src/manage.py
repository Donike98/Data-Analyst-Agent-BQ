"""Project CLI — `retail <command>` (replaces Makefile).

Install (optional):  pip install -e .
Otherwise:           python -m src.manage <command>
"""

from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def _run(argv: list[str]) -> int:
    print("$", " ".join(argv))
    return subprocess.run(argv, cwd=str(ROOT)).returncode


def _python(*args: str) -> int:
    return _run([sys.executable, *args])


def cmd_chat(_: argparse.Namespace) -> int:
    from src.cli import main

    main()
    return 0


def cmd_api(ns: argparse.Namespace) -> int:
    host, port = ns.host, ns.port
    reload = ["--reload"] if ns.reload else []
    return _run(
        [
            sys.executable,
            "-m",
            "uvicorn",
            "src.api.app:app",
            "--host",
            host,
            "--port",
            str(port),
            *reload,
        ]
    )


def cmd_eval(ns: argparse.Namespace) -> int:
    argv = [str(ROOT / "scripts" / "run_eval.py")]
    if ns.demo:
        argv.append("--demo")
    if ns.live:
        argv.append("--live")
    if ns.category:
        argv.extend(["--category", ns.category])
    return _python(*argv)


def cmd_migrate(_: argparse.Namespace) -> int:
    return _python("-m", "alembic", "upgrade", "head")


def cmd_learn(ns: argparse.Namespace) -> int:
    argv = [str(ROOT / "scripts" / "ops_learn.py"), ns.learn_cmd]
    if ns.force:
        argv.append("--force")
    if ns.with_golden:
        argv.append("--with-golden")
    if ns.vertex_deploy:
        argv.append("--vertex-deploy")
    if ns.vertex_deploy_full:
        argv.append("--vertex-deploy-full")
    if ns.skip_eval:
        argv.append("--skip-eval")
    return _python(*argv)


def cmd_sync(ns: argparse.Namespace) -> int:
    if ns.target == "golden":
        argv = [str(ROOT / "scripts" / "golden_bucket_sync.py")]
        if ns.local_only:
            argv.append("--local-only")
        return _python(*argv)
    return _python(str(ROOT / "scripts" / "interactions_sync.py"))


def cmd_docker(ns: argparse.Namespace) -> int:
    argv = ["docker", "compose", "up"]
    if ns.detach:
        argv.append("-d")
    if ns.build:
        argv.insert(2, "build")
    return _run(argv)


def cmd_costs(ns: argparse.Namespace) -> int:
    argv = [str(ROOT / "scripts" / "ops_stop_costs.py")]
    if ns.restore_env:
        argv.append("--restore-env")
    if ns.dry_run:
        argv.append("--dry-run")
    return _python(*argv)


def cmd_test(ns: argparse.Namespace) -> int:
    argv = ["-m", "pytest", "tests/"]
    if ns.quiet:
        argv.append("-q")
    return _python(*argv)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="retail",
        description="Retail data analysis agent — runbook CLI",
        epilog="Full setup: docs/SETUP.md",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("chat", help="Interactive CLI (Deep Agent + BigQuery)").set_defaults(
        func=cmd_chat
    )

    api = sub.add_parser("api", help="Start FastAPI (uvicorn)")
    api.add_argument("--host", default="127.0.0.1")
    api.add_argument("--port", type=int, default=8000)
    api.add_argument("--reload", action="store_true", help="Dev auto-reload")
    api.set_defaults(func=cmd_api)

    ev = sub.add_parser("eval", help="QA regression (scripts/run_eval.py)")
    ev.add_argument("--demo", action="store_true", help="Golden SQL + BigQuery, no LLM")
    ev.add_argument("--live", action="store_true", help="Full agent end-to-end")
    ev.add_argument("--category", default="", help="Filter eval/questions.yaml")
    ev.set_defaults(func=cmd_eval)

    sub.add_parser("migrate", help="Alembic upgrade head").set_defaults(func=cmd_migrate)

    learn = sub.add_parser("learn", help="Continuous improvement (ops_learn.py)")
    learn.add_argument(
        "learn_cmd",
        choices=("run", "status", "eval", "sync-interactions", "sync-golden", "vertex-deploy"),
        help="Subcommand",
    )
    learn.add_argument("--force", action="store_true")
    learn.add_argument("--with-golden", action="store_true")
    learn.add_argument("--vertex-deploy", action="store_true")
    learn.add_argument("--vertex-deploy-full", action="store_true")
    learn.add_argument("--skip-eval", action="store_true")
    learn.set_defaults(func=cmd_learn)

    sync = sub.add_parser("sync", help="Golden bucket or interactions index")
    sync.add_argument("target", choices=("golden", "interactions"))
    sync.add_argument("--local-only", action="store_true", help="Golden: skip GCS upload")
    sync.set_defaults(func=cmd_sync)

    docker = sub.add_parser("docker", help="Docker Compose")
    docker.add_argument("compose_cmd", choices=("up",), nargs="?", default="up")
    docker.add_argument("-d", "--detach", action="store_true")
    docker.add_argument("--build", action="store_true")
    docker.set_defaults(func=cmd_docker)

    costs = sub.add_parser("costs", help="Reduce GCP/Docker spend (dev)")
    costs.add_argument("action", choices=("stop",), nargs="?", default="stop")
    costs.add_argument("--restore-env", action="store_true")
    costs.add_argument("--dry-run", action="store_true")
    costs.set_defaults(func=cmd_costs)

    test = sub.add_parser("test", help="Run pytest")
    test.add_argument("-q", "--quiet", action="store_true")
    test.set_defaults(func=cmd_test)

    return parser


def main() -> None:
    from dotenv import load_dotenv

    load_dotenv(ROOT / ".env")
    parser = build_parser()
    ns = parser.parse_args()
    rc = ns.func(ns)
    raise SystemExit(rc or 0)


if __name__ == "__main__":
    main()
