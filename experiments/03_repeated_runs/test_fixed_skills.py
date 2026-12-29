"""Checks for fixed_skills.py on a small stored run, with the executor replaced by a stub.

Run from the repository root:

  python experiments/03_repeated_runs/test_fixed_skills.py
  python -m pytest -q experiments/03_repeated_runs
"""
import contextlib
import io
import json
import math
import os
import shutil
import sys
from pathlib import Path
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parents[1]), str(HERE), str(HERE.parent / "00_statistics")]

import fixed_skills as fs  # noqa: E402
import paired_stats as ps  # noqa: E402
from core import tree_hash, write_json  # noqa: E402

KEYS = {"FIXED_SKILLS_TEST_EXECUTOR": "x", "FIXED_SKILLS_TEST_JUDGE": "y"}


def skill(folder, text):
    (folder / "demo").mkdir(parents=True)
    (folder / "demo" / "SKILL.md").write_text(f"---\nname: demo\ndescription: Demo\n---\n{text}\n")
    return folder


def stored_run(root, benchmark="skillsbench", task="t1", executor="weak", number=5):
    """Upstream skill, stored self-evolution run and configuration for one task."""
    place = "skills" if benchmark == "tessl" else "environment/skills"
    original = skill(root / "upstream" / task / place, "original text")
    folder = root / "stored" / f"{benchmark}--{task}" / benchmark / task
    row = {"benchmark": benchmark, "task": task, "executor": executor, "mode": "evolve", "status": "scored",
           "reward": 0.0}
    rows = [{**row, "arm": "original", "round": n, "skill_sha256": tree_hash(original)} for n in range(number + 1)]
    for arm in ("meta", "no_meta"):
        bundle = skill(folder / arm / f"r{number}" / "skills", f"{arm} text")
        write_json(bundle.parent / "rewrite.json", {"status": "accepted", "skill_sha256": tree_hash(bundle)})
        rows.append({**row, "arm": arm, "round": number, "skill_sha256": tree_hash(bundle)})
    write_json(folder / "history.json", rows)
    write_json(root / "config.json", {
        "judge": "judge",
        "models": {"weak": {"model": "weak-model", "api_key_env": "FIXED_SKILLS_TEST_EXECUTOR"},
                   "other": {"model": "other-model", "api_key_env": "FIXED_SKILLS_TEST_EXECUTOR"},
                   "judge": {"model": "judge-model", "api_key_env": "FIXED_SKILLS_TEST_JUDGE"}}})
    return {"benchmark": benchmark, "task": task}, original, folder


def stub(calls, rewards=None, tamper=None):
    def run_trial(config, pair, executor, out, skill_bundle=None, no_skill=False):
        out = Path(out)
        out.mkdir(parents=True)                                     # fails if a trial folder is reused
        arm, repeat = out.parent.parent.name, int(out.parent.name[1:])
        calls.append((arm, repeat))
        digest = tree_hash(skill_bundle)
        if tamper == (arm, repeat):
            (Path(skill_bundle) / "demo" / "SKILL.md").write_text("changed by the trial\n")
        return {**pair, "executor": executor, "model": config["models"][executor]["model"],
                "condition": "with_skill", "skill_sha256": digest, "status": "scored",
                "reward": (rewards or {}).get(arm, [0.0] * 9)[repeat]}
    return run_trial


def launch(root, pair, original, *options, calls=None, environ=KEYS, **stub_options):
    """Run the driver on one task with the upstream index replaced by the task in `root`."""
    calls = [] if calls is None else calls
    task = original.parents[1] if pair["benchmark"] != "tessl" else original.parent
    with patch.object(fs.data_index, "pairs", return_value=[pair]), \
         patch.object(fs.data_index, "check", return_value=[]), \
         patch.object(fs.data_index, "resolve", return_value=task), \
         patch.dict(os.environ, environ, clear=True), contextlib.redirect_stdout(io.StringIO()) as printed:
        try:
            fs.main(["--config", str(root / "config.json"), "--source", str(root / "stored"), *options],
                    run_trial=stub(calls, **stub_options))
        finally:
            launch.printed = printed.getvalue()
    return calls


def refused(root, pair, original, *options, message, error=ValueError, **more):
    calls = []
    try:
        launch(root, pair, original, *options, calls=calls, **more)
    except error as exc:
        assert message in str(exc), str(exc)
        return calls
    raise AssertionError(f"not refused: {message}")


def test_runs_every_bundle_in_alternating_order(tmp_path):
    pair, original, folder = stored_run(tmp_path)
    before = {arm: tree_hash(folder / arm / "r5" / "skills") for arm in ("meta", "no_meta")}
    out = tmp_path / "out"
    calls = launch(tmp_path, pair, original, "--executor", "weak", "--out", str(out))
    assert calls == [("original", 0), ("meta", 0), ("no_meta", 0),
                     ("no_meta", 1), ("meta", 1), ("original", 1),
                     ("original", 2), ("meta", 2), ("no_meta", 2)]
    rows = json.loads((out / "skillsbench" / "t1" / "history.json").read_text())
    assert [(r["arm"], r["repeat"]) for r in rows] == calls
    assert {(r["mode"], r["round"], r["executor"], r["status"]) for r in rows} == {("fixed", 5, "weak", "scored")}
    assert len({r["trial"] for r in rows}) == 9 and all((out / "skillsbench" / "t1" / r["trial"]).is_dir() for r in rows)
    hashes = {r["arm"]: r["skill_sha256"] for r in rows}
    assert hashes == {"original": tree_hash(original), **before}
    assert json.loads((out / "source.json").read_text())["bundles"] == [{**pair, "skill_sha256": hashes}]
    assert (out / "selection.json").is_file() and (out / "config.json").is_file()
    assert "1 tasks, 3 skills, 3 repeats: 9 executions" in launch.printed
    refused(tmp_path, pair, original, "--executor", "weak", "--out", str(out), message="existing runs are never")


def test_output_is_read_by_the_statistics_script(tmp_path):
    pair, original, _ = stored_run(tmp_path)
    rewards = {"original": [0.0, 0.0, 0.0], "meta": [1.0, 0.0, 1.0], "no_meta": [0.0, 0.0, 1.0]}
    launch(tmp_path, pair, original, "--executor", "weak", "--out", str(tmp_path / "out"), rewards=rewards)
    with contextlib.redirect_stdout(io.StringIO()):
        outputs = ps.main(["contrast", "--runs", str(tmp_path / "out"), "--resamples", "50",
                           "--contrast", "meta:no_meta", "meta:original"])
    rows = {r["contrast"]: r for r in outputs["contrasts.csv"]}
    assert {r["round"] for r in rows.values()} == {5} and {r["n_tasks"] for r in rows.values()} == {1}
    assert math.isclose(rows["meta:no_meta"]["estimate"], 100 / 3, abs_tol=1e-3)     # (1 + 0 + 0) / 3
    assert math.isclose(rows["meta:original"]["estimate"], 200 / 3, abs_tol=1e-3)    # (1 + 0 + 1) / 3


def test_check_only_needs_no_credentials_and_writes_nothing(tmp_path):
    pair, original, folder = stored_run(tmp_path)
    assert launch(tmp_path, pair, original, "--executor", "weak", "--check-only", environ={}) == []
    assert "all bundles match" in launch.printed and not (tmp_path / "out").exists()
    refused(tmp_path, pair, original, "--executor", "weak", "--out", str(tmp_path / "out"), environ={},
            message="Set FIXED_SKILLS_TEST_EXECUTOR")
    (folder / "meta" / "r5" / "skills" / "demo" / "SKILL.md").write_text("edited after the run\n")
    refused(tmp_path, pair, original, "--executor", "weak", "--check-only", message="1 of 1 tasks cannot be run")
    assert "bundle of arm meta differs from its recorded hash" in launch.printed
    assert not (tmp_path / "out").exists()


def test_refuses_a_bundle_that_differs_from_its_record(tmp_path):
    pair, original, folder = stored_run(tmp_path)
    run = ("--executor", "weak", "--out", str(tmp_path / "out"))
    record = folder / "no_meta" / "r5" / "rewrite.json"
    write_json(record, {**json.loads(record.read_text()), "skill_sha256": "0" * 64})
    assert refused(tmp_path, pair, original, *run, message="arm no_meta differs from its recorded hash") == []
    shutil.rmtree(folder / "no_meta" / "r5" / "skills")
    assert refused(tmp_path, pair, original, *run, message="no round-5 bundle of arm no_meta") == []
    assert refused(tmp_path, pair, original, *run, "--arms", "meta", "original", message="Name each evolved arm") == []
    assert not (tmp_path / "out").exists()


def test_refuses_another_executor_unless_it_is_named(tmp_path):
    pair, original, _ = stored_run(tmp_path)
    out = tmp_path / "out"
    assert refused(tmp_path, pair, original, "--executor", "other", "--out", str(out),
                   message="no single round-5 trial of arm meta by other") == []
    calls = launch(tmp_path, pair, original, "--executor", "other", "--source-executor", "weak", "--out", str(out),
                   "--repeats", "1", "--arms", "meta")
    assert calls == [("original", 0), ("meta", 0)]
    assert {r["executor"] for r in json.loads((out / "skillsbench" / "t1" / "history.json").read_text())} == {"other"}


def test_refuses_a_changed_original_and_an_ambiguous_source(tmp_path):
    pair, original, folder = stored_run(tmp_path)
    run = ("--executor", "weak", "--out", str(tmp_path / "out"))
    shutil.copytree(folder, tmp_path / "stored" / "copy" / "skillsbench" / "t1")
    assert refused(tmp_path, pair, original, *run, message="expected one stored run folder, found 2") == []
    shutil.rmtree(tmp_path / "stored" / "copy")
    (original / "demo" / "SKILL.md").write_text("a newer upstream skill\n")
    assert refused(tmp_path, pair, original, *run, message="did not start from the original skill") == []
    shutil.rmtree(tmp_path / "stored")
    assert refused(tmp_path, pair, original, *run, message="No such folder") == []


def test_stops_when_a_trial_changes_the_bundle(tmp_path):
    pair, original, _ = stored_run(tmp_path)
    out = tmp_path / "out"
    calls = refused(tmp_path, pair, original, "--executor", "weak", "--out", str(out), tamper=("meta", 1),
                    error=RuntimeError, message="bundle of arm meta changed during the run")
    assert calls[-1] == ("meta", 1) and len(calls) == 5
    rows = json.loads((out / "skillsbench" / "t1" / "history.json").read_text())
    assert [(r["arm"], r["repeat"]) for r in rows] == calls[:-1]    # the trial on the changed bundle is not recorded


def test_tessl_tasks_need_the_judge_credential(tmp_path):
    pair, original, _ = stored_run(tmp_path, benchmark="tessl")
    run = ("--executor", "weak", "--repeats", "1", "--out", str(tmp_path / "out"))
    assert refused(tmp_path, pair, original, *run, environ={"FIXED_SKILLS_TEST_EXECUTOR": "x"},
                   message="Set FIXED_SKILLS_TEST_JUDGE") == []
    assert len(launch(tmp_path, pair, original, *run)) == 3


def test_reads_a_run_made_by_the_pipeline(tmp_path):
    """The stored run is written by evolution/pipeline.py and evolution/rewrite.py, with the model calls stubbed."""
    try:
        from evolution import pipeline, rewrite
    except ImportError:
        print("skipped: needs the requirements of the repository")
        return
    pair, original, folder = stored_run(tmp_path)
    shutil.rmtree(folder)
    edits = []

    def chat(spec, system, user):
        edits.append(len(edits))
        return f"<<<FILE path=demo/SKILL.md>>>\n---\nname: demo\ndescription: Demo\n---\nedit {len(edits)}\n<<<END>>>"

    def trial(config, pair, executor, out, skill_bundle=None, no_skill=False):
        Path(out).mkdir(parents=True)
        return {**pair, "executor": executor, "model": "weak-model", "condition": "with_skill",
                "skill_sha256": tree_hash(skill_bundle), "status": "scored", "reward": 0.0}

    with patch.object(pipeline, "resolve", return_value=original.parents[1]), patch.object(pipeline, "run_trial", trial), \
         patch.object(rewrite, "chat", chat), patch.object(rewrite, "user_message", return_value="user"), \
         patch.object(rewrite, "model_spec", return_value={}):
        history = pipeline.run({}, pair, "weak", folder, "evolve", ["meta", "no_meta"], rounds=2)
    evolved = {r["arm"]: r["skill_sha256"] for r in history if r["round"] == 2}
    assert len(edits) == 4 and len(set(evolved.values())) == 3      # the stub edits were accepted
    out = tmp_path / "out"
    calls = launch(tmp_path, pair, original, "--executor", "weak", "--round", "2", "--repeats", "2", "--out", str(out))
    assert len(calls) == 6
    rows = json.loads((out / "skillsbench" / "t1" / "history.json").read_text())
    assert all(r["skill_sha256"] == evolved[r["arm"]] and r["round"] == 2 for r in rows)
    refused(tmp_path, pair, original, "--executor", "weak", "--out", str(tmp_path / "other"),
            message="no round-5 bundle of arm meta")


if __name__ == "__main__":
    import tempfile
    for name, check in sorted(globals().items()):
        if name.startswith("test_"):
            with tempfile.TemporaryDirectory() as folder:
                check(Path(folder))
            print("ok", name)
