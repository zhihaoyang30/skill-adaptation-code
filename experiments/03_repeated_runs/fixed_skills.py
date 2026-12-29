#!/usr/bin/env python3
"""Execute fixed skill bundles several times (study 03, part B).

For each task this runs the original skill and the bundles that an earlier
self-evolution run stored for the given arms and round. No rewriter is called.
Run from the repository root:

  python experiments/03_repeated_runs/fixed_skills.py --source runs/SELF_EVOLUTION \\
      --executor qwen35_9b --arms meta no_meta --round 5 --repeats 3 \\
      --out runs/fixed_skills/qwen35_9b

Add --check-only to verify every bundle against the stored run without executing
anything. That needs no model access and no Docker.

Output: <out>/<benchmark>/<task>/history.json with one row per trial. The rows
have the fields of evolution/pipeline.py, mode "fixed", the round the bundle was
taken from, and a `repeat` number. experiments/00_statistics/paired_stats.py
reads them and pairs the arms inside each repeat.
"""
import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

import data_index  # noqa: E402
from core import credential, load_config, model_spec, read_json, redact, tree_hash, write_json  # noqa: E402


def stored_runs(source):
    """{(benchmark, task): [run folders]} for every history.json under the stored run."""
    if not Path(source).is_dir():
        raise ValueError(f"No such folder: {source}")
    found = {}
    for path in sorted(Path(source).rglob("history.json")):
        found.setdefault((path.parent.parent.name, path.parent.name), []).append(path.parent)
    return found


def locate(runs, pair, executor, arms, number):
    """The stored bundle and its hash for each arm of one task, checked against the stored run."""
    name = f"{pair['benchmark']}/{pair['task']}"
    folders = runs.get((pair["benchmark"], pair["task"]), [])
    if len(folders) != 1:
        raise ValueError(f"{name}: expected one stored run folder, found {len(folders)}")
    rows = read_json(folders[0] / "history.json")
    found = {"original": {r.get("skill_sha256") for r in rows if r.get("arm") == "original"}}
    for arm in arms:
        step = folders[0] / arm / f"r{number}"
        if not (step / "skills").is_dir() or not (step / "rewrite.json").is_file():
            raise ValueError(f"{name}: no round-{number} bundle of arm {arm} in {folders[0]}")
        trials = [r for r in rows if r.get("arm") == arm and r.get("round") == number]
        if len(trials) != 1 or trials[0].get("executor") != executor:
            raise ValueError(f"{name}: the stored run has no single round-{number} trial of arm {arm} by {executor}")
        digest = tree_hash(step / "skills")
        if {digest} != {read_json(step / "rewrite.json").get("skill_sha256"), trials[0].get("skill_sha256")}:
            raise ValueError(f"{name}: the round-{number} bundle of arm {arm} differs from its recorded hash")
        found[arm] = (step / "skills", digest)
    return found


def plan(config, selected, source, executor, arms, number, problems=None):
    """[(pair, {arm: (bundle, sha256)})] with `original` first, after every check that needs no execution.

    With a `problems` list, a task that fails a check is recorded there and skipped.
    """
    runs = stored_runs(source)
    tasks = []
    for pair in selected:
        try:
            original = data_index.skills(data_index.resolve(config, pair), pair["benchmark"])
            stored = locate(runs, pair, executor, arms, number)
            digest = tree_hash(original)
            if stored.pop("original") != {digest}:
                raise ValueError(f"{pair['benchmark']}/{pair['task']}: the stored run did not start from "
                                 "the original skill that is on disk now")
        except ValueError as exc:
            if problems is None:
                raise
            problems.append(str(exc))
            continue
        tasks.append((pair, {"original": (original, digest), **stored}))
    return tasks


def execute(config, pair, executor, out, bundles, number, repeats, run_trial):
    """Run every bundle `repeats` times, back to back, reversing the order on every second repeat."""
    out = Path(out).resolve()
    if out.exists():
        raise ValueError(f"Output already exists: {out}")
    out.mkdir(parents=True)
    history = []
    for repeat in range(repeats):
        for arm in (list(bundles) if repeat % 2 == 0 else list(reversed(bundles))):
            bundle, digest = bundles[arm]
            path = out / arm / f"k{repeat}" / "trial"
            result = run_trial(config, pair, executor, path, bundle)
            if result.get("skill_sha256") != digest or tree_hash(bundle) != digest:
                raise RuntimeError(f"The bundle of arm {arm} changed during the run: {pair['task']}")
            history.append({**result, "arm": arm, "round": number, "mode": "fixed", "repeat": repeat,
                            "trial": path.relative_to(out).as_posix()})
            write_json(out / "history.json", history)
    return history


def parser():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--config", type=Path, default=Path("configs/local.json"))
    ap.add_argument("--suite", default="selected", help="selected, screening, upstream, or an index JSON path")
    ap.add_argument("--benchmark", choices=["skillsbench", "docops", "tessl"])
    ap.add_argument("--task", help="Upstream task ID")
    ap.add_argument("--limit", type=int)
    ap.add_argument("--source", type=Path, required=True, help="Folder of the self-evolution run that holds the bundles")
    ap.add_argument("--executor", required=True, help="Configured model profile that executes the bundles")
    ap.add_argument("--source-executor", help="Profile name in the stored run, if it differs from --executor")
    ap.add_argument("--arms", nargs="+", default=["meta", "no_meta"], help="Arms of the stored run to execute")
    ap.add_argument("--round", type=int, default=5, help="Round whose bundles are executed")
    ap.add_argument("--repeats", type=int, default=3)
    ap.add_argument("--out", type=Path)
    ap.add_argument("--check-only", action="store_true", help="Verify the bundles and stop")
    return ap


def main(argv=None, run_trial=None):
    args = parser().parse_args(argv)
    config = load_config(args.config)
    if "original" in args.arms or len(set(args.arms)) != len(args.arms):
        raise ValueError("Name each evolved arm once; the original skill is always run")
    if args.repeats < 1 or args.round < 1:
        raise ValueError("repeats and round must be positive")
    if not args.check_only and not args.out:
        raise ValueError("Give --out or --check-only")
    selected = data_index.pairs(config, args.suite, args.benchmark, args.task)
    if args.limit is not None:
        if args.limit < 1:
            raise ValueError("limit must be positive")
        selected = selected[:args.limit]
    data_index.check(config, selected)
    problems = [] if args.check_only else None
    tasks = plan(config, selected, args.source, args.source_executor or args.executor, args.arms, args.round,
                 problems)
    for problem in problems or []:
        print(problem, flush=True)
    if problems:
        raise ValueError(f"{len(problems)} of {len(selected)} tasks cannot be run")
    print(f"{len(tasks)} tasks, {len(args.arms) + 1} skills, {args.repeats} repeats: "
          f"{len(tasks) * (len(args.arms) + 1) * args.repeats} executions; all bundles match their recorded hashes",
          flush=True)
    if args.check_only:
        return tasks
    profiles = [args.executor] + ([config["judge"]] if any(p["benchmark"] == "tessl" for p in selected) else [])
    for profile in profiles:
        credential(model_spec(config, profile))
    if args.out.exists():
        raise ValueError("Choose a new output directory; existing runs are never overwritten")
    if run_trial is None:
        from harnesses.runner import run_trial
    args.out.mkdir(parents=True)
    write_json(args.out / "selection.json", {"pairs": selected})
    # Configuration stores environment-variable names, never key values.
    write_json(args.out / "config.json", config)
    write_json(args.out / "source.json", {
        "source": str(args.source), "round": args.round, "repeats": args.repeats,
        "bundles": [{"benchmark": pair["benchmark"], "task": pair["task"],
                     "skill_sha256": {arm: digest for arm, (_, digest) in bundles.items()}}
                    for pair, bundles in tasks]})
    for pair, bundles in tasks:
        print(f"fixed: {pair['benchmark']}/{pair['task']}", flush=True)
        execute(config, pair, args.executor, args.out / pair["benchmark"] / pair["task"], bundles,
                args.round, args.repeats, run_trial)
    return tasks


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        # No traceback that might include an HTTP request with credentials.
        try:
            cfg = load_config(parser().parse_known_args()[0].config)
        except Exception:
            cfg = {}
        print("Error: " + redact(str(exc), cfg), file=sys.stderr)
        sys.exit(1)
