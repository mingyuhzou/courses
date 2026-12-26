"""Synthetic dependency inventory benchmark using only the Python standard library."""
import argparse
from collections import defaultdict
import json
import math
from pathlib import Path
import platform
import random
import sqlite3
import statistics
import tempfile
from time import perf_counter_ns

SEED = 265149
SNAPSHOTS = 64
NODES = 420
SQL = """WITH RECURSIVE reach(id) AS (
  VALUES (:root)
  UNION
  SELECT d.child FROM edge AS d JOIN reach AS r ON d.parent = r.id
  WHERE d.snapshot = :sid
)
SELECT r.id FROM reach AS r
JOIN version AS v ON v.id = r.id
JOIN advisory AS a ON a.package_id = v.package_id
WHERE r.id <> :root AND v.ver >= a.lo AND v.ver < a.hi
ORDER BY r.id"""
SCHEMA = """
CREATE TABLE snapshot(id INTEGER PRIMARY KEY);
CREATE TABLE version(id INTEGER PRIMARY KEY, package_id INTEGER NOT NULL, ver INTEGER NOT NULL,
                     UNIQUE(package_id, ver));
CREATE TABLE advisory(package_id INTEGER PRIMARY KEY, lo INTEGER NOT NULL, hi INTEGER NOT NULL,
                      CHECK(lo < hi));
CREATE TABLE edge(id INTEGER PRIMARY KEY, snapshot INTEGER NOT NULL REFERENCES snapshot(id),
                  parent INTEGER NOT NULL REFERENCES version(id), child INTEGER NOT NULL REFERENCES version(id));
"""
INDEX = 'CREATE INDEX ix_edge_snapshot_parent_child ON edge(snapshot, parent, child)'


def make_data():
    rng = random.Random(SEED)
    edges = []
    by_snapshot = {}
    for sid in range(1, SNAPSHOTS + 1):
        pairs = {(0, 1), (0, 2), (0, 3), (round(NODES / 2), 0)}
        for child in range(4, NODES):
            parents = rng.sample(range(child), k=rng.choice((1, 2, 3)))
            pairs.update((p, child) for p in parents)
        # Duplicates are intentional inputs, and the back edge creates a cycle.
        edges.extend((sid, p, c) for p, c in sorted(pairs) + [(0, 1)])
        by_snapshot[sid] = pairs
    return edges, by_snapshot


def reference(pairs, root=0):
    arcs = defaultdict(list)
    for p, c in pairs:
        arcs[p].append(c)
    seen, pending = {root}, [root]
    for u in pending:
        for v in arcs[u]:
            if v not in seen:
                seen.add(v)
                pending.append(v)
    return sorted(v for v in seen if v != root and (v // 3) % 8 == 0 and v % 3 in (1, 2))


def setup(path, indexed, auto):
    db = sqlite3.connect(path)
    db.executescript(f'PRAGMA foreign_keys=ON; PRAGMA automatic_index={int(auto)}; '
                     'PRAGMA journal_mode=DELETE; PRAGMA synchronous=FULL; '
                     'PRAGMA cache_size=-8192; PRAGMA temp_store=MEMORY;' + SCHEMA)
    with db:
        db.executemany('INSERT INTO snapshot VALUES (?)', ((i,) for i in range(1, SNAPSHOTS + 1)))
        db.executemany('INSERT INTO version VALUES (?, ?, ?)', ((i, i // 3, i % 3) for i in range(NODES)))
        db.executemany('INSERT INTO advisory VALUES (?, 1, 3)', ((p,) for p in range(0, NODES // 3, 8)))
        if indexed:
            db.execute(INDEX)
    return db


def bench(folder):
    edges, pairs = make_data()
    keys = list(range(1, 64, 6))
    expected = {s: reference(p) for s, p in pairs.items()}
    result = {'python': platform.python_version(), 'sqlite': sqlite3.sqlite_version,
              'os': platform.platform(), 'seed': SEED, 'snapshots': SNAPSHOTS,
              'edges': len(edges), 'versions': NODES, 'query_snapshots': keys,
              'result_counts': sorted(set(map(len, expected.values()))), 'groups': {}}
    dbs = {}
    samples = {'A': [], 'B': [], 'C': []}
    for label in samples:
        path = Path(folder) / f'{label}.sqlite3'
        db = dbs[label] = setup(path, label == 'B', label == 'C')
        with db:
            db.execute('BEGIN')
            start = perf_counter_ns()
            db.executemany('INSERT INTO edge(snapshot,parent,child) VALUES (?,?,?)', edges)
            db.commit()
        write_ms = (perf_counter_ns() - start) / 1e6
        db.execute('ANALYZE')
        db.commit()
        plan = [row[3] for row in db.execute('EXPLAIN QUERY PLAN ' + SQL, {'root': 0, 'sid': 1})]
        for sid in pairs:
            found = [row[0] for row in db.execute(SQL, {'root': 0, 'sid': sid})]
            assert found == expected[sid], (label, sid)
            assert 1 in found and 2 in found and 3 not in found and 0 not in found
        # Versions 0, 1, 2 are initially available. Raise the lower bound to 2
        # and then move the exclusive upper bound to 2 to exercise both limits.
        for lo, hi, expected_ids in [(2, 3, {2}), (0, 2, {1})]:
            db.execute('UPDATE advisory SET lo=?, hi=? WHERE package_id=0', (lo, hi))
            checked = {row[0] for row in db.execute(SQL, {'root': 0, 'sid': 1})}
            assert checked & {0, 1, 2, 3} == expected_ids
            db.rollback()
        for sid in keys:
            db.execute(SQL, {'root': 0, 'sid': sid}).fetchall()
        result['groups'][label] = {'insert_and_commit_ms': round(write_ms, 3),
                                   'file_bytes': path.stat().st_size, 'query_plan': plan}
    specs = keys * 5
    random.Random(SEED + 1).shuffle(specs)
    for i, sid in enumerate(specs):
        for label in ('ABC'[i % 3:] + 'ABC'[:i % 3]):
            db = dbs[label]
            start = perf_counter_ns()
            rows = db.execute(SQL, {'root': 0, 'sid': sid}).fetchall()
            elapsed = perf_counter_ns() - start
            assert len(rows) == len(expected[sid])
            samples[label].append(elapsed / 1e6)
    for label, times in samples.items():
        result['groups'][label].update(samples=len(times), median_ms=round(statistics.median(times), 3),
                                       p95_ms=round(sorted(times)[math.ceil(.95 * len(times)) - 1], 3))
        dbs[label].close()
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', type=Path, help='optional path for JSON output')
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix='sqlite_course_') as folder:
        text = json.dumps(bench(folder), indent=2)
    if args.out:
        args.out.write_text(text + '\n', encoding='utf-8')
    print(text)


if __name__ == '__main__':
    main()
