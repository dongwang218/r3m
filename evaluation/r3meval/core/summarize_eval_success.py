#!/usr/bin/env python3
"""
summarize_eval_success.py

Given a single root directory, this script loops through its immediate subdirectories
(e.g. 12080787_0) and finds files that end with `log.out` in each subdir.
For every log.out file it extracts:
  - `embedding: <name>` (first occurrence in the file)
  - all `eval_success <integer>` occurrences and takes the maximum for that file
  - whether the file contains a line with `Step 19999` (indicating finished experiment)

Then it aggregates across files grouped by embedding:
  - average of the per-file max eval_success values (only for finished files)
  - total count of files for that embedding
  - number of finished files

Prints a simple table to stdout. Usage:

  python summarize_eval_success.py /path/to/root_dir

"""
from __future__ import annotations
import os
import re
import sys
import argparse
from collections import defaultdict
from typing import Optional, Tuple, Dict, List

EMBED_RE = re.compile(r"^\s*embedding:\s*(\S.*\S|\S)\s*$", re.IGNORECASE)
EVAL_SUCCESS_RE = re.compile(r"eval_success\s+(-?\d+)")
STEP_DONE_RE = re.compile(r"Step\s+(-?\d+)")

def parse_log_file(path: str) -> Tuple[Optional[str], Optional[int], bool]:
    """Return (embedding, max_eval_success, finished) for the given file."""
    embedding: Optional[str] = None
    max_eval: Optional[int] = None
    finished: bool = False
    max_step: int = -1
    
    try:
        with open(path, "r", encoding="utf-8", errors="ignore") as f:
            for line in f:
                for mstep in STEP_DONE_RE.finditer(line):
                    try:
                        val = int(mstep.group(1))
                        if val > max_step:
                            max_step = val
                    except ValueError:
                        continue
                if not finished and STEP_DONE_RE.search(line):
                    finished = True
                if embedding is None:
                    m = EMBED_RE.search(line)
                    if m:
                        embedding = m.group(1).strip()
                for m2 in EVAL_SUCCESS_RE.finditer(line):
                    try:
                        val = int(m2.group(1))
                    except ValueError:
                        continue
                    if max_eval is None or val > max_eval:
                        max_eval = val
    except Exception as e:
        print(f"WARNING: failed to read {path}: {e}", file=sys.stderr)

    finished = max_step > 1900
    return embedding, max_eval, finished


def summarize_root(root: str) -> Dict[str, Dict[str, List[int]]]:
    """Walk immediate subdirectories of root and collect per-file max eval_success grouped by embedding."""
    root = os.path.abspath(root)
    if not os.path.isdir(root):
        raise ValueError(f"Not a directory: {root}")

    results: Dict[str, Dict[str, List[int]]] = defaultdict(lambda: {"finished": [], "all": [], "not_finished": []})
    missing_info_count = 0

    for entry in sorted(os.listdir(root)):
        sub = os.path.join(root, entry)
        if not os.path.isdir(sub):
            continue

        # find files in subdir that end with log.out
        log_files = [f for f in os.listdir(sub) if f.endswith("log.out")]
        if not log_files:
            continue

        for lf in sorted(log_files):
            path = os.path.join(sub, lf)
            embedding, max_eval, finished = parse_log_file(path)
            if embedding is None or max_eval is None:
                missing_info_count += 1
                print(f"SKIP: {path} (embedding={embedding}, max_eval={max_eval})", file=sys.stderr)
                continue
            results[embedding]["all"].append(max_eval)
            if finished:
                results[embedding]["finished"].append(max_eval)
            else:
                results[embedding]["not_finished"].append(lf)

    if missing_info_count:
        print(f"NOTE: skipped {missing_info_count} files missing embedding or eval_success", file=sys.stderr)

    return results


def print_summary(results: Dict[str, Dict[str, List[int]]]):
    print(f"{'embedding':50s} {'avg_max_eval_success':>20s} {'num_finished':>15s} {'total_count':>15s}")
    print("-" * 110)
    rows = []
    for emb, data in results.items():
        finished_vals = data["finished"]
        all_vals = data["all"]
        avg = sum(all_vals) / len(all_vals) if all_vals else 0.0
        not_finished = data["not_finished"]
        rows.append((avg, emb, len(finished_vals), len(data["all"]), (not_finished[0] if not_finished else "")))
    for avg, emb, num_finished, total_count, example in sorted(rows, key=lambda x: (-x[0], x[1])):
        print(f"{emb:50s} {avg:20.2f} {num_finished:15d} {total_count:15d} {example}")


def main(argv=None):
    p = argparse.ArgumentParser(description="Summarize max eval_success per embedding from subdir log.out files")
    p.add_argument("root_dir", help="Root directory that contains experiment subdirectories")
    args = p.parse_args(argv)

    results = summarize_root(args.root_dir)
    if not results:
        print("No valid entries found.")
        return

    print_summary(results)


if __name__ == '__main__':
    main()
