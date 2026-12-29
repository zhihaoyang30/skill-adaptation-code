#!/usr/bin/env python3
"""Paired statistics for adaptation and self-evolution runs.

Implements the definitions in experiments/00_statistics/README.md: task-level
paired differences, a bootstrap interval over tasks resampled inside each
benchmark, win/tie/loss counts, an executor sign count, and the rewrite log.
Standard library only. Run from the repository root:

  python experiments/00_statistics/paired_stats.py contrast --runs RUN [RUN ...] \\
      --mode evolve --contrast meta:no_meta --set weak=a,b,c --out runs/stats/evolve
  python experiments/00_statistics/paired_stats.py rewrites --runs RUN --out runs/stats/rewrites

Several --runs folders are treated as replicates of the same design, and so are
rows of one folder that carry different `repeat` numbers. Differences are taken
inside a replicate and then averaged.
"""
import argparse
import csv
import json
import math
import random
import re
import statistics
import sys
from collections import Counter, defaultdict
from pathlib import Path

TIE = 1e-9
CELL_FIELDS = ["benchmark", "task", "executor", "mode", "arm", "round", "replicate", "reward"]


def reward(value, where):
    value = float(value)
    if not math.isfinite(value) or not 0 <= value <= 1:
        raise ValueError(f"Reward outside [0, 1] in {where}")
    return value


def load_cells(runs=(), tables=()):
    """cells[(mode, benchmark, task, executor, arm, round)][replicate] = reward."""
    cells = defaultdict(dict)

    def add(key, replicate, value, where):
        if replicate in cells[key]:
            raise ValueError(f"Duplicate cell in {where}: {key}")
        cells[key][replicate] = reward(value, where)

    for index, root in enumerate(runs):
        histories = sorted(Path(root).rglob("history.json"))
        if not histories:
            raise ValueError(f"No history.json under {root}")
        for path in histories:
            for row in json.loads(path.read_text(encoding="utf-8")):
                if row.get("status") == "scored" and row.get("reward") is not None:
                    key = (row["mode"], row["benchmark"], row["task"], row["executor"], row["arm"], int(row["round"]))
                    add(key, ("run", index, row.get("repeat", 0)), row["reward"], root)
    for index, table in enumerate(tables):
        with open(table, newline="", encoding="utf-8") as stream:
            reader = csv.DictReader(stream)
            if set(CELL_FIELDS) - set(reader.fieldnames or []):
                raise ValueError(f"{table} needs the columns {', '.join(CELL_FIELDS)}")
            for row in reader:
                if row["reward"] == "":
                    continue
                key = (row["mode"], row["benchmark"], row["task"], row["executor"], row["arm"], int(row["round"]))
                add(key, ("table", index, row["replicate"]), row["reward"], table)
    if not cells:
        raise ValueError("No scored cell found")
    return cells


def differences(cells, mode, arm, versus, number, executors, tasks, zero_fill=False, dropped=frozenset()):
    """d[(benchmark, task)][executor]: mean over replicates of r(arm) - r(versus).

    A replicate counts for an executor only if both arms were run in it at this
    round. With zero_fill, a cell missing from such a replicate scores 0.
    """
    present = defaultdict(lambda: defaultdict(set))
    for (m, _, _, executor, a, n), by_replicate in cells.items():
        if m == mode and n == number and a in (arm, versus):
            present[executor][a].update(by_replicate)
    out = {}
    for benchmark, task in sorted(tasks):
        out[(benchmark, task)] = per = {}
        for executor in executors:
            if (benchmark, task, executor) in dropped:
                continue
            left = cells.get((mode, benchmark, task, executor, arm, number), {})
            right = cells.get((mode, benchmark, task, executor, versus, number), {})
            if zero_fill:
                shared = present[executor][arm] & present[executor][versus]
                values = [left.get(k, 0.0) - right.get(k, 0.0) for k in shared]
            else:
                values = [left[k] - right[k] for k in left.keys() & right.keys()]
            if values:
                per[executor] = statistics.fmean(values)
    return out


def pooled(diffs, executors):
    """D(i) for tasks that have a difference for every executor, and the tasks left out."""
    values, left_out = {}, {}
    for key, per in diffs.items():
        missing = [e for e in executors if e not in per]
        if missing:
            left_out[key] = missing
        else:
            values[key] = statistics.fmean(per[e] for e in executors)
    return values, left_out


def percentile(ordered, q):
    position = (len(ordered) - 1) * q / 100
    low = math.floor(position)
    high = math.ceil(position)
    return ordered[low] + (ordered[high] - ordered[low]) * (position - low)


def bootstrap(values, resamples=10000, seed=0):
    """95% percentile interval of the task mean, resampling tasks inside each benchmark."""
    strata = defaultdict(list)
    for (benchmark, _), value in sorted(values.items()):
        strata[benchmark].append(value)
    groups = [strata[b] for b in sorted(strata)]
    total = sum(len(g) for g in groups)
    rng = random.Random(seed)
    means = sorted(sum(sum(rng.choices(g, k=len(g))) for g in groups) / total for _ in range(resamples))
    return percentile(means, 2.5), percentile(means, 97.5)


def sign_test(means):
    """Executors with a positive mean, and the exact two-sided binomial p-value (zero means dropped)."""
    signs = [m for m in means if abs(m) > TIE]
    positive = sum(m > 0 for m in signs)
    n = len(signs)
    if not n:
        return positive, 1.0

    def tail(first, last):
        return sum(math.comb(n, j) for j in range(first, last + 1)) / 2 ** n

    return positive, min(1.0, 2 * min(tail(0, positive), tail(positive, n)))


def points(value):
    return round(100 * value, 3)


def contrast_tables(cells, mode, contrasts, rounds, sets, tasks, by_benchmark=False, zero_fill=False,
                    dropped=None, resamples=10000, seed=0):
    """Rows for the pooled table, the per-executor table and the list of tasks left out."""
    everyone = sorted({e for members in sets.values() for e in members})
    benchmarks = sorted({b for b, _ in tasks})
    scopes = ["ALL"] + (benchmarks if by_benchmark else [])
    summary, per_executor, left = [], [], []
    for arm, versus in contrasts:
        label = f"{arm}:{versus}"
        gone = (dropped or {}).get((arm, versus), frozenset())
        for number in rounds:
            diffs = differences(cells, mode, arm, versus, number, everyone, tasks, zero_fill, gone)
            for scope in scopes:
                inside = {k: v for k, v in diffs.items() if scope in ("ALL", k[0])}
                means = {}
                for executor in everyone:
                    d = [per[executor] for per in inside.values() if executor in per]
                    means[executor] = statistics.fmean(d) if d else None
                    per_executor.append({
                        "mode": mode, "round": number, "contrast": label, "executor": executor, "benchmark": scope,
                        "n_tasks": len(d), "mean_diff": points(means[executor]) if d else "",
                        "wins": sum(x > TIE for x in d), "ties": sum(abs(x) <= TIE for x in d),
                        "losses": sum(x < -TIE for x in d)})
                for name, members in sets.items():
                    values, left_out = pooled(inside, members)
                    row = {"mode": mode, "round": number, "contrast": label, "set": name, "benchmark": scope,
                           "n_tasks": len(values), "n_left_out": len(left_out), "estimate": "", "ci_low": "",
                           "ci_high": "", "executors_positive": "", "executors_total": len(members), "sign_p": ""}
                    if values:
                        low, high = bootstrap(values, resamples, seed)
                        positive, p = sign_test([means[e] for e in members if means[e] is not None])
                        row.update(estimate=points(statistics.fmean(values.values())), ci_low=points(low),
                                   ci_high=points(high), executors_positive=positive, sign_p=round(p, 4))
                    summary.append(row)
                    if scope == "ALL":
                        left += [{"mode": mode, "round": number, "contrast": label, "set": name, "benchmark": b,
                                  "task": t, "missing_executors": " ".join(missing)}
                                 for (b, t), missing in sorted(left_out.items())]
    return summary, per_executor, left


def replicate_tables(cells, mode, contrasts, rounds, sets, tasks, *options):
    """The pooled table from one replicate at a time, and the spread of single cells across replicates."""
    replicates = sorted({r for by in cells.values() for r in by}, key=lambda r: (r[0], r[1], str(r[2])))
    each = []
    for replicate in replicates:
        kind, index, inner = replicate
        label = f"run{index + 1}.repeat{inner}" if kind == "run" else f"table{index + 1}.{inner}"
        single = {key: {replicate: by[replicate]} for key, by in cells.items() if replicate in by}
        summary = contrast_tables(single, mode, contrasts, rounds, sets, tasks, *options)[0]
        each += [{"replicate": label, **row} for row in summary if row["n_tasks"]]
    groups = defaultdict(list)
    for (m, benchmark, task, executor, arm, number), by in cells.items():
        if m == mode and number in rounds and (benchmark, task) in tasks and len(by) > 1:
            groups[(number, executor, arm)].append(list(by.values()))
    spread = [{"mode": mode, "round": number, "executor": executor, "arm": arm, "n_tasks": len(values),
               "mean": points(statistics.fmean(statistics.fmean(v) for v in values)),
               "sd_within_task": points(statistics.fmean(statistics.stdev(v) for v in values))}
              for (number, executor, arm), values in sorted(groups.items())]
    return each, spread


def reason_group(reason):
    head = re.sub(r"'[^']*'|\"[^\"]*\"", " ", str(reason).split(":")[0])
    words = re.sub(r"[^A-Za-z ]+", " ", head).split()
    return " ".join(words[:3]).lower() or "unspecified"


def skill_chars(bundle):
    if not bundle.is_dir():
        return None
    return sum(len(p.read_text(encoding="utf-8", errors="replace")) for p in sorted(bundle.rglob("SKILL.md")))


def load_rewrites(runs=(), tables=(), cells=None):
    """One row per rewrite. Layout of this repository: <task>/<arm>/r<N>/rewrite.json beside <task>/history.json."""
    rows = []
    for root in runs:
        for path in sorted(Path(root).rglob("rewrite.json")):
            step, arm_dir, task_dir = path.parent, path.parent.parent, path.parent.parent.parent
            history = task_dir / "history.json"
            if not re.fullmatch(r"r\d+", step.name) or not history.is_file():
                continue
            trials = json.loads(history.read_text(encoding="utf-8"))
            if not trials:
                continue
            info = json.loads(path.read_text(encoding="utf-8"))
            number = int(step.name[1:])
            arm = info.get("arm", arm_dir.name)
            files = info.get("files", [])
            accepted = info["status"] == "accepted"
            rows.append({
                "benchmark": trials[0]["benchmark"], "task": trials[0]["task"], "executor": trials[0]["executor"],
                "mode": trials[0]["mode"], "arm": arm, "round": number, "status": info["status"],
                "changed": bool(info.get("changed")), "format_repairs": int(info.get("format_repairs", 0)),
                "visible_tokens": sum(int(f.get("visible_token_count", 0)) for f in files) if accepted else 0,
                "previous_reward": next((t.get("reward") for t in trials
                                         if t["arm"] == arm and int(t["round"]) == number - 1), None),
                "reasons": [reason_group(f.get("reason", "")) for f in files if not f.get("accepted")],
                "chars_before": skill_chars(arm_dir / f"r{number - 1}" / "skills"),
                "chars_after": skill_chars(step / "skills")})
    for table in tables:
        with open(table, newline="", encoding="utf-8") as stream:
            for row in csv.DictReader(stream):
                number = int(row["round"])
                before = (cells or {}).get((row["mode"], row["benchmark"], row["task"], row["executor"],
                                            row["arm"], number - 1), {})
                rows.append({
                    "benchmark": row["benchmark"], "task": row["task"], "executor": row["executor"],
                    "mode": row["mode"], "arm": row["arm"], "round": number, "status": row["status"],
                    "changed": row["changed"].strip().lower() in ("1", "true", "yes"),
                    "format_repairs": int(row["format_repairs"] or 0),
                    "visible_tokens": int(row["visible_tokens"] or 0) if row["status"] == "accepted" else 0,
                    "previous_reward": statistics.fmean(before.values()) if before else None, "reasons": [],
                    "chars_before": int(row["chars_before"]) if row.get("chars_before") else None,
                    "chars_after": int(row["chars_after"]) if row.get("chars_after") else None})
    return rows


def visible_token_cells(rewrites, mode, arms):
    """(benchmark, task, executor) for which one of the arms accepted a rewrite containing shown test tokens."""
    return frozenset((r["benchmark"], r["task"], r["executor"]) for r in rewrites
                     if r["mode"] == mode and r["arm"] in arms and r["visible_tokens"] > 0)


def rewrite_tables(rewrites):
    groups = defaultdict(list)
    for row in rewrites:
        groups[(row["mode"], row["arm"], row["round"])].append(row)
    table, reasons = [], []
    for (mode, arm, number), rows in sorted(groups.items()):
        status = Counter(r["status"] for r in rows)
        passed = [r for r in rows if r["previous_reward"] is not None and r["previous_reward"] >= 1 - TIE]
        failed = [r for r in rows if r["previous_reward"] is not None and r["previous_reward"] < 1 - TIE]
        sized = [r for r in rows if r["chars_before"] is not None and r["chars_after"] is not None]
        table.append({
            "mode": mode, "arm": arm, "round": number, "rewrites": len(rows),
            "accepted": status["accepted"], "rejected": status["rejected"], "no_change": status["no_change"],
            "invalid_format": status["invalid_format"],
            "format_repairs": sum(r["format_repairs"] > 0 for r in rows), "changed": sum(r["changed"] for r in rows),
            "accepted_with_visible_tokens": sum(r["visible_tokens"] > 0 for r in rows),
            "visible_tokens": sum(r["visible_tokens"] for r in rows),
            "after_pass": len(passed), "no_change_after_pass": sum(r["status"] == "no_change" for r in passed),
            "after_fail": len(failed), "no_change_after_fail": sum(r["status"] == "no_change" for r in failed),
            "sized": len(sized),
            "mean_chars_before": round(statistics.fmean(r["chars_before"] for r in sized), 1) if sized else "",
            "mean_chars_after": round(statistics.fmean(r["chars_after"] for r in sized), 1) if sized else ""})
        for reason, count in sorted(Counter(x for r in rows for x in r["reasons"]).items()):
            reasons.append({"mode": mode, "arm": arm, "round": number, "reason": reason, "files": count})
    return table, reasons


def write_csv(path, rows):
    if rows:
        with open(path, "w", newline="", encoding="utf-8") as stream:
            writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
            writer.writeheader()
            writer.writerows(rows)


def show(rows, columns):
    if not rows:
        return
    widths = [max(len(str(c)), *(len(str(r[c])) for r in rows)) for c in columns]
    for line in [dict(zip(columns, columns))] + rows:
        print("  ".join(str(line[c]).ljust(w) for c, w in zip(columns, widths)))


def parser():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = ap.add_subparsers(dest="command", required=True)
    for name in ("contrast", "rewrites"):
        p = commands.add_parser(name)
        p.add_argument("--runs", nargs="+", default=[], type=Path, help="Run folders; each one is a replicate")
        p.add_argument("--cells", nargs="+", default=[], type=Path, help="Flat cells.csv files")
        p.add_argument("--rewrites", nargs="+", default=[], type=Path, help="Flat rewrites.csv files")
        p.add_argument("--out", type=Path, help="New folder for the CSV tables")
    p = commands.choices["contrast"]
    p.add_argument("--mode", choices=["adapt", "evolve", "fixed"], help="Needed when the input holds several modes")
    p.add_argument("--contrast", nargs="+", required=True, metavar="ARM:VERSUS", help="For example meta:no_meta")
    p.add_argument("--rounds", nargs="+", type=int, help="Default: every round present")
    p.add_argument("--set", action="append", default=[], metavar="NAME=EXECUTOR,EXECUTOR",
                   help="Pooling set; repeat for several. Default: all executors present")
    p.add_argument("--tasks", type=Path, help="Index JSON; restricts the tasks and defines the design for --zero-fill")
    p.add_argument("--by-benchmark", action="store_true")
    p.add_argument("--zero-fill", action="store_true", help="Score missing cells 0 (sensitivity check)")
    p.add_argument("--drop-visible-tokens", action="store_true",
                   help="Drop task-executor cells where an arm of the contrast accepted shown test tokens")
    p.add_argument("--each-replicate", action="store_true",
                   help="Also give the pooled table of every single replicate and the spread of cells across them")
    p.add_argument("--resamples", type=int, default=10000)
    p.add_argument("--seed", type=int, default=0)
    return ap


def main(argv=None):
    args = parser().parse_args(argv)
    if args.out and args.out.exists():
        raise ValueError("Choose a new output folder")
    settings = {k: [str(x) for x in v] if isinstance(v, list) else (str(v) if isinstance(v, Path) else v)
                for k, v in vars(args).items()}
    if args.command == "rewrites":
        if not args.runs and not args.rewrites:
            raise ValueError("Give --runs or --rewrites")
        cells = load_cells((), args.cells) if args.cells else None
        table, reasons = rewrite_tables(load_rewrites(args.runs, args.rewrites, cells))
        if not table:
            raise ValueError("No rewrite record found")
        show(table, ["mode", "arm", "round", "rewrites", "accepted", "rejected", "no_change", "invalid_format",
                     "format_repairs", "accepted_with_visible_tokens", "mean_chars_before", "mean_chars_after"])
        outputs = {"rewrites.csv": table, "rejections.csv": reasons}
    else:
        if not args.runs and not args.cells:
            raise ValueError("Give --runs or --cells")
        cells = load_cells(args.runs, args.cells)
        modes = sorted({k[0] for k in cells})
        mode = args.mode or (modes[0] if len(modes) == 1 else None)
        if mode not in modes:
            raise ValueError(f"Choose --mode from {modes}")
        contrasts = []
        for text in args.contrast:
            arm, _, versus = text.partition(":")
            if not arm or not versus or arm == versus:
                raise ValueError(f"Write contrasts as ARM:VERSUS, got {text}")
            contrasts.append((arm, versus))
        known = sorted({k[3] for k in cells if k[0] == mode})
        sets = {}
        for text in args.set:
            name, _, members = text.partition("=")
            sets[name] = [m for m in members.split(",") if m]
            if not name or not sets[name] or set(sets[name]) - set(known):
                raise ValueError(f"Bad pooling set {text}; executors in the data: {known}")
        sets = sets or {"all": known}
        arms = {k[4] for k in cells if k[0] == mode}
        for arm, versus in contrasts:
            if {arm, versus} - arms:
                raise ValueError(f"Arms in the data: {sorted(arms)}")
        rounds = args.rounds or sorted({k[5] for k in cells if k[0] == mode})
        if args.tasks:
            tasks = {(p["benchmark"], p["task"]) for p in json.loads(args.tasks.read_text(encoding="utf-8"))["pairs"]}
        else:
            tasks = {(k[1], k[2]) for k in cells if k[0] == mode}
        dropped = None
        if args.drop_visible_tokens:
            rewrites = load_rewrites(args.runs, args.rewrites)
            if not rewrites:
                raise ValueError("--drop-visible-tokens needs rewrite records")
            dropped = {c: visible_token_cells(rewrites, mode, c) for c in contrasts}
            settings["dropped_task_executor_cells"] = {f"{a}:{b}": len(v) for (a, b), v in dropped.items()}
        settings.update(mode=mode, rounds=rounds, sets=sets, tasks_in_design=len(tasks))
        summary, per_executor, left = contrast_tables(
            cells, mode, contrasts, rounds, sets, tasks, args.by_benchmark, args.zero_fill, dropped,
            args.resamples, args.seed)
        show(summary, ["round", "contrast", "set", "benchmark", "n_tasks", "n_left_out", "estimate", "ci_low",
                       "ci_high", "executors_positive", "executors_total", "sign_p"])
        outputs = {"contrasts.csv": summary, "executors.csv": per_executor, "left_out.csv": left}
        if args.each_replicate:
            each, spread = replicate_tables(cells, mode, contrasts, rounds, sets, tasks, args.by_benchmark,
                                            args.zero_fill, dropped, args.resamples, args.seed)
            show(each, ["replicate", "round", "contrast", "set", "benchmark", "n_tasks", "estimate", "ci_low", "ci_high"])
            outputs.update({"replicates.csv": each, "spread.csv": spread})
    if args.out:
        args.out.mkdir(parents=True)
        for name, rows in outputs.items():
            write_csv(args.out / name, rows)
        (args.out / "settings.json").write_text(json.dumps(settings, indent=2) + "\n", encoding="utf-8")
    return outputs


if __name__ == "__main__":
    try:
        main()
    except ValueError as exc:
        print("Error: " + str(exc), file=sys.stderr)
        sys.exit(1)
