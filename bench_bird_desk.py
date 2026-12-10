#!/usr/bin/env python3
"""鸟票十六名 × 中英 32 查的单笔耗时与第 95 百分位校验。

用法（仓库根目录）：
    python3 bench_bird_desk.py            # 计时 open-bird-letter 全链路（递信→签条）
    python3 bench_bird_desk.py --find     # 计时不落库的 find-bird-name
    python3 bench_bird_desk.py --both

每个样本都经过 runtime.dispatch.invoke：新建 SQLite 连接、迁移快检、
领域处理、审计事件与（开签时）签条持久化和提交，与测试里的 self.call 同路径。
判定口径：32 笔排序后最近秩 p95（ceil(0.95*32)=第 31 笔）不超过 12ms。
"""
import argparse
import math
import statistics
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from app import seed  # noqa: E402
from domain.bird_catalog import BIRDS  # noqa: E402
from runtime.dispatch import invoke  # noqa: E402

THRESHOLD_S = 0.012


def cases():
    result = []
    for index, (_, zh, en, _, _) in enumerate(BIRDS, start=1):
        result.append((f"zh-{index:02d}", "zh", zh))
        result.append((f"en-{index:02d}", "en", en))
    assert len(result) == 32
    return result


def percentile_nearest(values, p):
    ordered = sorted(values)
    rank = math.ceil(p * len(ordered))
    return ordered[rank - 1]


def percentile_linear(values, p):
    return statistics.quantiles(values, n=100, method="inclusive")[int(p * 100) - 1] \
        if len(values) >= 2 else values[0]


def run(mode, path):
    samples = cases()
    durations = []
    detail = []
    # 预热：连接/索引/JIT 无关的缓存与 WAL 状态先稳定。
    invoke("find-bird-name", {"locale": "zh", "query": "燕子"}, "viewer", path)
    if mode == "open":
        for i, (tag, locale, query) in enumerate(samples):
            body = {"letter_no": f"BENCH-{tag}", "locale": locale, "query": query}
            started = time.perf_counter()
            response = invoke("open-bird-letter", body, "operator", path)
            elapsed = time.perf_counter() - started
            durations.append(elapsed)
            slip = response["slips"][0]
            detail.append((tag, locale, query, slip["status"], slip["granularity"], elapsed * 1000))
    else:
        for tag, locale, query in samples:
            body = {"locale": locale, "query": query}
            started = time.perf_counter()
            response = invoke("find-bird-name", body, "viewer", path)
            elapsed = time.perf_counter() - started
            durations.append(elapsed)
            detail.append((tag, locale, query, response["status"], response.get("granularity"),
                           elapsed * 1000))
    p95_nr = percentile_nearest(durations, 0.95) * 1000
    p95_lin = percentile_linear(durations, 0.95) * 1000
    print(f"[{mode}] 32 笔单笔耗时（ms）：")
    for tag, locale, query, status, gran, ms in detail:
        flag = "OK " if ms <= 12 else "SLOW"
        print(f"  {flag} {tag} {locale} {query:<12} {status:<12} {str(gran):<6} {ms:8.3f}")
    print(f"min={min(durations)*1000:.3f} median={statistics.median(durations)*1000:.3f} "
          f"mean={statistics.mean(durations)*1000:.3f} max={max(durations)*1000:.3f}")
    print(f"p95 nearest-rank = {p95_nr:.3f} ms ; p95 linear = {p95_lin:.3f} ms ; budget = 12 ms")
    passed = p95_nr <= 12.0
    print("RESULT:", "PASS" if passed else "FAIL")
    return passed


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--find", action="store_true", help="benchmark stateless find-bird-name")
    parser.add_argument("--both", action="store_true", help="benchmark both paths")
    args = parser.parse_args(argv)
    with tempfile.TemporaryDirectory(prefix="bird-bench-") as directory:
        path = Path(directory) / "bench.sqlite3"
        seed(path)
        modes = ["open", "find"] if args.both else ["find" if args.find else "open"]
        ok = True
        for mode in modes:
            ok = run(mode, path) and ok
            print()
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
