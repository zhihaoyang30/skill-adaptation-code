"""Checks for paired_stats.py on small synthetic runs. No model call, no upstream data.

  python experiments/00_statistics/test_paired_stats.py
  python -m pytest -q experiments/00_statistics
"""
import contextlib
import csv
import io
import json
import math
import random
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parents[1])]

import paired_stats as ps  # noqa: E402


def write_task(root, executor, benchmark, task, mode, rewards):
    """One task folder per executor, laid out as run.py does. rewards: {(arm, round): reward}."""
    folder = root / executor / f"{benchmark}--{task}" / benchmark / task
    folder.mkdir(parents=True)
    rows = [{"benchmark": benchmark, "task": task, "executor": executor, "mode": mode, "arm": arm,
             "round": number, "reward": value, "status": "scored"} for (arm, number), value in rewards.items()]
    (folder / "history.json").write_text(json.dumps(rows))
    return folder


def write_rewrite(folder, arm, number, status, files=(), repairs=0, skill="", previous_skill=None):
    step = folder / arm / f"r{number}"
    (step / "skills/demo").mkdir(parents=True)
    (step / "skills/demo/SKILL.md").write_text(skill)
    if previous_skill is not None:
        before = folder / arm / f"r{number - 1}" / "skills/demo"
        before.mkdir(parents=True, exist_ok=True)
        (before / "SKILL.md").write_text(previous_skill)
    (step / "rewrite.json").write_text(json.dumps({
        "status": status, "changed": status == "accepted", "files": list(files), "arm": arm,
        "rewriter": "x", "format_repairs": repairs, "skill_sha256": "0"}))


def one_shot(root):
    """Two executors, two benchmarks, four tasks; D = 0.75, 0.5, -0.5, 0.25."""
    data = {"A": {("sb", "t1"): (1.0, 0.0), ("sb", "t2"): (0.5, 0.5), ("doc", "t3"): (0.0, 1.0), ("doc", "t4"): (0.8, 0.3)},
            "B": {("sb", "t1"): (0.5, 0.0), ("sb", "t2"): (1.0, 0.0), ("doc", "t3"): (1.0, 1.0), ("doc", "t4"): (0.3, 0.3)}}
    for executor, tasks in data.items():
        for (benchmark, task), (meta, original) in tasks.items():
            write_task(root, executor, benchmark, task, "adapt", {("meta", 1): meta, ("original", 1): original})
    return root


def tables(root, **options):
    cells = ps.load_cells(root if isinstance(root, list) else [root])
    mode = sorted({k[0] for k in cells})[0]
    tasks = options.pop("tasks", None) or {(k[1], k[2]) for k in cells}
    sets = options.pop("sets", None) or {"all": sorted({k[3] for k in cells})}
    contrasts = options.pop("contrasts", [("meta", "original")])
    rounds = options.pop("rounds", sorted({k[5] for k in cells}))
    return ps.contrast_tables(cells, mode, contrasts, rounds, sets, tasks, **options)


def test_pooled_estimate_and_counts(tmp_path):
    summary, executors, left = tables(one_shot(tmp_path), by_benchmark=True, resamples=200)
    by_scope = {r["benchmark"]: r for r in summary}
    assert by_scope["ALL"]["estimate"] == 25.0 and by_scope["ALL"]["n_tasks"] == 4 and not left
    assert by_scope["sb"]["estimate"] == 62.5 and by_scope["doc"]["estimate"] == -12.5
    assert by_scope["ALL"]["executors_positive"] == 2 and by_scope["ALL"]["sign_p"] == 0.5
    a, b = [next(r for r in executors if r["executor"] == e and r["benchmark"] == "ALL") for e in "AB"]
    assert (a["mean_diff"], a["wins"], a["ties"], a["losses"]) == (12.5, 2, 1, 1)
    assert (b["mean_diff"], b["wins"], b["ties"], b["losses"]) == (37.5, 2, 2, 0)
    assert by_scope["ALL"]["ci_low"] <= 25.0 <= by_scope["ALL"]["ci_high"]


def test_task_is_left_out_when_one_executor_has_no_pair(tmp_path):
    one_shot(tmp_path)
    (tmp_path / "B/doc--t4/doc/t4/history.json").write_text("[]")
    summary, executors, left = tables(tmp_path, resamples=200)
    assert summary[0]["n_tasks"] == 3 and summary[0]["n_left_out"] == 1
    assert summary[0]["estimate"] == 25.0                      # (0.75 + 0.5 - 0.5) / 3
    assert left == [{"mode": "adapt", "round": 1, "contrast": "meta:original", "set": "all",
                     "benchmark": "doc", "task": "t4", "missing_executors": "B"}]
    assert next(r for r in executors if r["executor"] == "A")["n_tasks"] == 4


def test_zero_fill_scores_a_missing_cell_zero(tmp_path):
    one_shot(tmp_path)
    path = tmp_path / "B/doc--t4/doc/t4/history.json"
    path.write_text(json.dumps([r for r in json.loads(path.read_text()) if r["arm"] == "original"]))
    summary, _, left = tables(tmp_path, zero_fill=True, resamples=200)
    assert not left and summary[0]["n_tasks"] == 4
    assert summary[0]["estimate"] == 21.25                     # B on t4 becomes 0 - 0.3


def test_bootstrap_resamples_inside_each_benchmark(tmp_path):
    constant = {("a", "1"): 0.2, ("a", "2"): 0.2, ("b", "3"): 0.6}
    low, high = ps.bootstrap(constant, 500, 0)
    assert math.isclose(low, 1 / 3) and math.isclose(high, 1 / 3)   # would vary if benchmarks were mixed
    rng = random.Random(1)
    sizes = {"a": 60, "b": 40, "c": 80}
    values = {(b, str(i)): rng.random() * (1 + "abc".index(b)) for b, n in sizes.items() for i in range(n)}
    low, high = ps.bootstrap(values, 10000, 0)
    assert (low, high) == ps.bootstrap(values, 10000, 0) != ps.bootstrap(values, 10000, 1)
    total = sum(sizes.values())
    variance = 0.0
    for b in sizes:
        group = [v for (name, _), v in values.items() if name == b]
        mean = sum(group) / len(group)
        variance += sum((v - mean) ** 2 for v in group)            # n_b * population variance
    expected = 1.96 * math.sqrt(variance) / total
    assert abs((high - low) / 2 - expected) / expected < 0.05
    mean = sum(values.values()) / total
    assert low < mean < high


def test_percentile_and_sign_test(tmp_path):
    assert ps.percentile([0, 1, 2, 3, 4], 50) == 2
    assert math.isclose(ps.percentile([0, 10], 2.5), 0.25) and ps.percentile([7], 97.5) == 7
    assert ps.sign_test([1] * 7) == (7, 0.015625)
    assert ps.sign_test([1] * 6 + [-1]) == (6, 0.125)
    assert ps.sign_test([1, 1, 0]) == (2, 0.5)                      # a zero mean is dropped
    assert ps.sign_test([0.0]) == (0, 1.0)


def test_replicates_are_paired_inside_a_run(tmp_path):
    first, second = tmp_path / "rep1", tmp_path / "rep2"
    write_task(first, "A", "sb", "t1", "adapt", {("meta", 1): 1.0, ("original", 1): 0.0})
    write_task(second, "A", "sb", "t1", "adapt", {("meta", 1): 0.0, ("original", 1): 0.0})
    write_task(first, "A", "sb", "t2", "adapt", {("meta", 1): 1.0, ("original", 1): 0.5})
    write_task(second, "A", "sb", "t2", "adapt", {("original", 1): 0.0})      # no pair in this replicate
    _, executors, _ = tables([first, second], resamples=50)
    assert executors[0]["mean_diff"] == 50.0                       # t1: (1 + 0) / 2, t2: 0.5 from replicate 1 only


def test_each_replicate_gets_its_own_table(tmp_path):
    first, second = tmp_path / "rep1", tmp_path / "rep2"
    write_task(first, "A", "sb", "t1", "adapt", {("meta", 1): 1.0, ("original", 1): 0.0})
    write_task(second, "A", "sb", "t1", "adapt", {("meta", 1): 0.0, ("original", 1): 0.0})
    write_task(first, "A", "sb", "t2", "adapt", {("meta", 1): 1.0, ("original", 1): 0.5})
    write_task(second, "A", "sb", "t2", "adapt", {("original", 1): 0.0})
    with contextlib.redirect_stdout(io.StringIO()):
        outputs = ps.main(["contrast", "--runs", str(first), str(second), "--contrast", "meta:original",
                           "--each-replicate", "--resamples", "50", "--out", str(tmp_path / "stats")])
    each = {r["replicate"]: (r["n_tasks"], r["n_left_out"], r["estimate"]) for r in outputs["replicates.csv"]}
    assert each == {"run1.repeat0": (2, 0, 75.0), "run2.repeat0": (1, 1, 0.0)}
    assert outputs["contrasts.csv"][0]["estimate"] == 50.0          # t1: (1 + 0) / 2, t2: 0.5
    spread = {r["arm"]: (r["n_tasks"], r["mean"], r["sd_within_task"]) for r in outputs["spread.csv"]}
    assert spread == {"meta": (1, 50.0, 70.711),                    # t1 only: sd of (1, 0)
                      "original": (2, 12.5, 17.678)}                # t1: sd 0; t2: sd of (0.5, 0) = 0.354
    assert {p.name for p in (tmp_path / "stats").iterdir()} >= {"replicates.csv", "spread.csv", "contrasts.csv"}


def test_repeats_inside_one_run_are_replicates(tmp_path):
    folder = tmp_path / "sb" / "t1"
    folder.mkdir(parents=True)
    rewards = {"meta": [1.0, 0.0, 1.0], "original": [0.0, 0.0]}     # repeat 2 has no original: no pair
    rows = [{"benchmark": "sb", "task": "t1", "executor": "A", "mode": "fixed", "arm": arm, "round": 5,
             "repeat": repeat, "reward": value, "status": "scored"}
            for arm, values in rewards.items() for repeat, value in enumerate(values)]
    (folder / "history.json").write_text(json.dumps(rows))
    _, executors, _ = tables(tmp_path, resamples=50)
    assert executors[0]["mean_diff"] == 50.0                       # (1 - 0 + 0 - 0) / 2
    (folder / "history.json").write_text(json.dumps(rows + rows[:1]))
    try:
        ps.load_cells([tmp_path])
    except ValueError as exc:
        assert "Duplicate cell" in str(exc)                         # the same repeat twice is still rejected
    else:
        raise AssertionError("a repeated row was accepted")


def test_duplicate_cells_in_one_run_are_rejected(tmp_path):
    write_task(tmp_path, "A", "sb", "t1", "adapt", {("meta", 1): 1.0})
    write_task(tmp_path / "again", "A", "sb", "t1", "adapt", {("meta", 1): 1.0})
    try:
        ps.load_cells([tmp_path])
    except ValueError as exc:
        assert "Duplicate cell" in str(exc)
    else:
        raise AssertionError("duplicate cells were accepted")


def evolution(root):
    """One executor, two tasks, two arms, rounds 0 to 2, with rewrite records."""
    rewards = {"t1": {"meta": [0.0, 0.5, 1.0], "no_meta": [0.0, 0.0, 0.5], "original": [0.0, 0.0, 0.0]},
               "t2": {"meta": [1.0, 1.0, 1.0], "no_meta": [1.0, 0.5, 1.0], "original": [1.0, 1.0, 1.0]}}
    for task, arms in rewards.items():
        folder = write_task(root, "A", "sb", task, "evolve",
                            {(arm, n): v for arm, values in arms.items() for n, v in enumerate(values)})
        for arm in ("meta", "no_meta"):
            for number in (1, 2):
                passed = arms[arm][number - 1] == 1.0
                if passed:
                    write_rewrite(folder, arm, number, "no_change", skill="abcd", previous_skill="abcd")
                elif arm == "no_meta" and number == 1:
                    write_rewrite(folder, arm, number, "rejected", repairs=1, skill="abcd", previous_skill="abcd", files=[
                        {"file": "demo/SKILL.md", "accepted": False, "reason": "unseen expected values: 3.14159"}])
                else:
                    write_rewrite(folder, arm, number, "accepted", skill="abcdefgh", previous_skill="abcd", files=[
                        {"file": "demo/SKILL.md", "accepted": True, "reason": "",
                         "visible_token_count": 2 if (task, arm, number) == ("t1", "meta", 2) else 0}])
    return root


def test_rewrite_log(tmp_path):
    rewrites = ps.load_rewrites([evolution(tmp_path)])
    table, reasons = ps.rewrite_tables(rewrites)
    rows = {(r["arm"], r["round"]): r for r in table}
    first = rows[("no_meta", 1)]
    assert (first["rewrites"], first["accepted"], first["rejected"], first["no_change"]) == (2, 0, 1, 1)
    assert first["format_repairs"] == 1 and (first["after_pass"], first["no_change_after_pass"]) == (1, 1)
    assert (first["after_fail"], first["no_change_after_fail"]) == (1, 0)
    assert reasons == [{"mode": "evolve", "arm": "no_meta", "round": 1, "reason": "unseen expected values", "files": 1}]
    second = rows[("meta", 2)]
    assert second["accepted_with_visible_tokens"] == 1 and second["visible_tokens"] == 2
    assert (second["mean_chars_before"], second["mean_chars_after"]) == (4.0, 6.0)   # one rewrite 4 -> 8, one kept at 4
    assert ps.visible_token_cells(rewrites, "evolve", ("meta", "no_meta")) == {("sb", "t1", "A")}
    flat = tmp_path / "rewrites.csv"                                # the flat export gives the same table
    columns = ["benchmark", "task", "executor", "mode", "arm", "round", "status", "changed", "format_repairs",
               "visible_tokens", "chars_before", "chars_after"]
    with flat.open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=columns, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rewrites)
    assert ps.rewrite_tables(ps.load_rewrites(tables=[flat], cells=ps.load_cells([tmp_path])))[0] == table
    assert ps.reason_group("name changed 'a' -> 'b'") == "name changed"
    assert ps.reason_group("length 70000 over the 64000 budget") == "length over the"


def test_command_line_and_flat_tables_agree(tmp_path):
    runs, out = evolution(tmp_path / "runs"), tmp_path / "stats"
    common = ["--mode", "evolve", "--contrast", "meta:no_meta", "--set", "one=A", "--resamples", "200"]
    from_runs = ps.main(["contrast", "--runs", str(runs), "--out", str(out)] + common)
    estimates = {r["round"]: r["estimate"] for r in from_runs["contrasts.csv"]}
    assert estimates == {0: 0.0, 1: 50.0, 2: 25.0}                  # round 0 is the placebo contrast
    assert sorted(p.name for p in out.iterdir()) == ["contrasts.csv", "executors.csv", "settings.json"]
    try:
        ps.main(["contrast", "--runs", str(runs), "--out", str(out)] + common)
    except ValueError as exc:
        assert "new output folder" in str(exc)
    else:
        raise AssertionError("an existing output folder was reused")

    cells = ps.load_cells([runs])
    flat = tmp_path / "cells.csv"
    with flat.open("w", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(ps.CELL_FIELDS)
        for (mode, benchmark, task, executor, arm, number), values in cells.items():
            writer.writerow([benchmark, task, executor, mode, arm, number, 0, next(iter(values.values()))])
    from_flat = ps.main(["contrast", "--cells", str(flat)] + common)
    assert from_flat["contrasts.csv"] == from_runs["contrasts.csv"]

    dropped = ps.main(["contrast", "--runs", str(runs), "--drop-visible-tokens", "--rounds", "2"] + common)
    row = dropped["contrasts.csv"][0]
    assert (row["n_tasks"], row["n_left_out"], row["estimate"]) == (1, 1, 0.0)   # t1 dropped, t2 gap is 0


def test_agrees_with_the_repository_summary(tmp_path):
    from analysis import summarize
    runs = evolution(tmp_path / "runs")
    one_shot(tmp_path / "runs/more")
    reference = {(r["mode"], r["executor"], r["arm"], r["round"], r["benchmark"]): r["paired_gain"]
                 for r in summarize(runs, tmp_path / "summary") if r["arm"] != "original"}
    checked = 0
    for mode, arms in (("evolve", ["meta", "no_meta"]), ("adapt", ["meta"])):
        cells = {k: v for k, v in ps.load_cells([runs]).items() if k[0] == mode}
        tasks = {(k[1], k[2]) for k in cells}
        sets = {"all": sorted({k[3] for k in cells})}
        rounds = sorted({k[5] for k in cells})
        _, executors, _ = ps.contrast_tables(cells, mode, [(a, "original") for a in arms], rounds, sets, tasks,
                                             by_benchmark=True, resamples=10)
        for row in executors:
            if row["benchmark"] == "ALL":
                continue
            key = (mode, row["executor"], row["contrast"].split(":")[0], row["round"], row["benchmark"])
            assert math.isclose(row["mean_diff"], 100 * reference[key], abs_tol=1e-3), key
            checked += 1
    assert checked == 2 * 3 + 2 * 2                                 # evolve: 2 arms x 3 rounds; adapt: 2 executors x 2 benchmarks


if __name__ == "__main__":
    import tempfile
    for name, check in sorted(globals().items()):
        if name.startswith("test_"):
            with tempfile.TemporaryDirectory() as folder:
                check(Path(folder))
            print("ok", name)
