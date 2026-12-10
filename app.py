"""Run the service, inspect or invoke its commands, and replay the seeded demonstration."""
import argparse
from importlib import import_module
import json
import logging
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

from runtime import auth, dispatch, gateway, services, storage, web
from runtime.errors import BusinessError


def parser():
    root = argparse.ArgumentParser(description=__doc__)
    root.add_argument("--database", help="Override the SQLite file for this invocation")
    commands = root.add_subparsers(dest="action", required=True)
    commands.add_parser("seed", help="Install demo records without resetting existing state")
    commands.add_parser("demo", help="Replay the business example in a temporary database")
    commands.add_parser("bird-demo", help="Replay the bird-label letter desk journey")
    bird_bench = commands.add_parser("bird-bench", help="Run the 16 bird names x zh/en p95 check")
    bird_bench.add_argument("--find", action="store_true", help="benchmark stateless find-bird-name")
    bird_bench.add_argument("--both", action="store_true", help="benchmark both command paths")
    commands.add_parser("api", help="Serve the authenticated HTTP API")
    commands.add_parser("gateway", help="Forward HTTP traffic to the API container")
    call = commands.add_parser("call", help="Invoke a business command on the local database")
    call.add_argument("command")
    call.add_argument("--body", default="{}")
    call.add_argument("--role", choices=auth.ROLES, default="viewer")
    call.add_argument("--request-key")
    ls = commands.add_parser("commands", help="List operations for a role")
    ls.add_argument("--role", choices=auth.ROLES, default="viewer")
    for name, help_text in (("monitor", "Run a background operation"), ("health", "Check a background process")):
        runner = commands.add_parser(name, help=help_text)
        runner.add_argument("service", choices=services.JOBS)
    return root


def seed(path):
    module = import_module("domain.seed")
    with storage.transaction(path) as conn:
        result = module.seed(conn)
    return {"status": "seeded", "result": result}


def demo():
    module = import_module("domain.seed")
    with TemporaryDirectory(prefix="service-replay-") as directory:
        path = Path(directory) / "scenario.sqlite3"
        seed(path)
        with storage.transaction(path) as conn:
            return module.demo(conn)


def bird_demo():
    """Scripted bird-desk journey over an isolated store, via the real dispatcher."""
    from runtime.dispatch import invoke

    steps = [
        ("来信开签 · 唯一鸟名（中文·仙鹤，改名前）", "open-bird-letter", "operator",
         {"letter_no": "LET-DEMO-01", "locale": "zh", "query": "仙鹤"}),
        ("来信开签 · 唯一鸟名（英文）", "open-bird-letter", "operator",
         {"letter_no": "LET-DEMO-02", "locale": "en", "query": "Kingfisher"}),
        ("同名裁决 · 燕子只放一条套票线索", "open-bird-letter", "operator",
         {"letter_no": "LET-DEMO-03", "locale": "zh", "query": "燕子"}),
        ("断线重试 · 原信号不新增签条", "open-bird-letter", "operator",
         {"letter_no": "LET-DEMO-01", "locale": "zh", "query": "仙鹤"}),
        ("回查签处 · 报信号读回套票线索", "get-bird-letter", "viewer",
         {"letter_no": "LET-DEMO-03"}),
        ("晚到改名 · 仙鹤改丹顶鹤，旧名译签失效", "register-bird-rename", "operator",
         {"name_code": "BN-RED-CROWNED-CRANE-ZH", "new_name": "丹顶鹤",
          "source": "晚到改名记录 · 馆藏改名册"}),
        ("原签仍读当时线索（译签快照仍核准）", "get-bird-letter", "viewer",
         {"letter_no": "LET-DEMO-01"}),
        ("译签状态复核（15 核准 / 1 失效）", "browse-bird-translation", "viewer", {"limit": 32}),
    ]
    with TemporaryDirectory(prefix="bird-demo-") as directory:
        path = Path(directory) / "bird-demo.sqlite3"
        seed(path)
        transcript = []
        for label, command, role, body in steps:
            response = invoke(command, body, role, path)
            transcript.append({"stage": label, "command": command,
                               "request": body, "result": response})
        with storage.connect(path) as conn:
            counts = {
                "labels": conn.execute("SELECT COUNT(*) FROM bird_labels").fetchone()[0],
                "letters": conn.execute("SELECT COUNT(*) FROM bird_letters").fetchone()[0],
                "slips": conn.execute("SELECT COUNT(*) FROM bird_slips").fetchone()[0],
                "invalid_translations": conn.execute(
                    "SELECT COUNT(*) FROM bird_translations WHERE status='invalidated'").fetchone()[0],
            }
    return {"transcript": transcript, "counts": counts}


def main(argv=None):
    args = parser().parse_args(argv)
    logging.basicConfig(level=logging.INFO)
    try:
        if args.action == "call":
            outcome = dispatch.invoke(args.command, json.loads(args.body), args.role, args.database, args.request_key)
        elif args.action == "commands":
            outcome = {"commands": dispatch.list_for(args.role)}
        elif args.action == "seed":
            outcome = seed(args.database)
        elif args.action == "demo":
            outcome = demo()
        elif args.action == "bird-demo":
            outcome = bird_demo()
        elif args.action == "bird-bench":
            from bench_bird_desk import main as bench_main
            return bench_main(["--both"] if args.both else (["--find"] if args.find else []))
        elif args.action == "health":
            return 0 if services.healthy(args.service) else 1
        elif args.action == "monitor":
            services.monitor(args.service)
            return 0
        elif args.action == "api":
            seed(args.database)
            web.serve()
            return 0
        else:
            gateway.serve()
            return 0
        print(dispatch.canonical(outcome))
        return 0
    except (BusinessError, ValueError) as error:
        result = error.payload() if isinstance(error, BusinessError) else {"error": "invalid_input", "detail": str(error)}
        print(dispatch.canonical(result), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
