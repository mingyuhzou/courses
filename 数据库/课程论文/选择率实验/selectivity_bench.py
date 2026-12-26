"""Full scan vs. secondary-index scan in SQLite as selectivity varies.

Creates a synthetic table in a temporary directory, runs the same range
aggregate under a forced full scan, a forced index scan, and the
optimizer's own choice, and writes medians and query plans to JSON.
"""
import argparse
import json
import os
import platform
import random
import sqlite3
import statistics
import tempfile
import time

N = 400_000
PAD = 120
SELECTIVITIES = [1e-4, 3e-4, 1e-3, 3e-3, 0.01, 0.02, 0.05, 0.1, 0.2, 0.35, 0.5, 0.75, 1.0]
REPEATS = 9

QUERIES = {
    "full_scan": "SELECT count(*), sum(length(pad)) FROM t NOT INDEXED WHERE k < ?",
    "index_scan": "SELECT count(*), sum(length(pad)) FROM t INDEXED BY t_k WHERE k < ?",
    "optimizer": "SELECT count(*), sum(length(pad)) FROM t WHERE k < ?",
}


def build(conn, seed):
    rng = random.Random(seed)
    conn.execute("CREATE TABLE t (id INTEGER PRIMARY KEY, k INTEGER NOT NULL, pad TEXT NOT NULL)")
    rows = ((i, rng.randrange(N), "x" * PAD) for i in range(N))
    with conn:
        conn.executemany("INSERT INTO t VALUES (?, ?, ?)", rows)
    with conn:
        conn.execute("CREATE INDEX t_k ON t(k)")


def run(conn, analyzed):
    out = []
    for s in SELECTIVITIES:
        bound = int(s * N)
        rec = {"selectivity": s, "bound": bound}
        expect = None
        for name, sql in QUERIES.items():
            res = conn.execute(sql, (bound,)).fetchone()  # warm-up
            if expect is None:
                expect = res
            assert res == expect, (name, s, res, expect)
            times = []
            for _ in range(REPEATS):
                t0 = time.perf_counter()
                conn.execute(sql, (bound,)).fetchone()
                times.append((time.perf_counter() - t0) * 1000)
            plan = " | ".join(r[-1] for r in conn.execute("EXPLAIN QUERY PLAN " + sql, (bound,)))
            rec[name] = {"median_ms": statistics.median(times), "plan": plan}
        rec["rows"] = expect[0]
        out.append(rec)
    return {"analyzed": analyzed, "points": out}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--seed", type=int, default=2026)
    args = ap.parse_args()
    with tempfile.TemporaryDirectory() as d:
        conn = sqlite3.connect(os.path.join(d, "bench.db"))
        conn.execute("PRAGMA cache_size = -262144")  # 256 MiB, keeps the file cached
        build(conn, args.seed)
        pages = conn.execute("PRAGMA page_count").fetchone()[0]
        before = run(conn, False)
        conn.execute("ANALYZE")
        after = run(conn, True)
        conn.close()
    result = {
        "sqlite_version": sqlite3.sqlite_version,
        "python": platform.python_version(),
        "machine": platform.platform(),
        "processor": platform.machine(),
        "rows": N,
        "pad_bytes": PAD,
        "db_pages": pages,
        "repeats": REPEATS,
        "runs": [before, after],
    }
    with open(args.out, "w") as f:
        json.dump(result, f, indent=1)


if __name__ == "__main__":
    main()
