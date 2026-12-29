"""Checks for the two baseline prompts of study 02 and for their registration.

Needs the requirements of the repository. Run from the repository root:

  python -m pytest -q experiments/02_generic_guidance_baselines
"""
import contextlib
import hashlib
import inspect
import io
import re
import sys
from pathlib import Path
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path[:0] = [str(ROOT), str(HERE)]

import build_prompts  # noqa: E402
import run as command_line  # noqa: E402
from evolution import rewrite as rewriting  # noqa: E402

PROMPTS = ROOT / "prompts"
SECTION = "## First locate the break, then fix that"
CLASS_NAMES = re.compile(r"\b(EXE|CTX|IF|REF)\b|four classes|earliest")


def read(name):
    return (PROMPTS / name).read_text(encoding="utf-8")


def guidance():
    return (HERE / "generic_guidance.md").read_text(encoding="utf-8").strip()


def test_prompts_on_disk_equal_the_build():
    with contextlib.redirect_stdout(io.StringIO()):
        built = build_prompts.main(["--check"])
    assert sorted(built) == ["rules_only", "strong_generic"]


def test_rules_only_is_the_meta_skill_without_the_diagnosis():
    meta, rules = read("meta_skill.md").splitlines(), read("rules_only.md").splitlines()
    start, end = meta.index(SECTION), meta.index("## Rules")
    assert meta[0] == meta[3] == rules[0] == rules[3] == "---"      # frontmatter: lines 0 to 3
    assert rules[4:] == meta[4:start] + meta[end:]                  # the rest, minus the section
    assert CLASS_NAMES.search("\n".join(meta[start:end]))           # the pattern finds the diagnosis
    assert not CLASS_NAMES.search("\n".join(rules))


def test_strong_generic_replaces_only_the_diagnosis():
    meta, strong = read("meta_skill.md").splitlines(), read("strong_generic.md").splitlines()
    start, end = meta.index(SECTION), meta.index("## Rules")
    middle = ["## How to rewrite", ""] + guidance().splitlines() + [""]
    assert strong[4:] == meta[4:start] + middle + meta[end:]
    assert not CLASS_NAMES.search("\n".join(strong))
    assert not re.search(r"skillsbench|docops|tessl|benchmark|dataset", guidance(), re.I)
    words = [len(read(name).split()) for name in ("meta_skill.md", "strong_generic.md")]
    assert len(guidance().split()) <= 400
    assert 540 <= words[1] <= 660 and abs(words[1] - words[0]) <= 0.1 * words[0]


def test_log_holds_the_text_and_the_hashes():
    log = (HERE / "authoring_log.md").read_text(encoding="utf-8")
    assert guidance() in log
    for name in ("strong_generic.md", "rules_only.md", "meta_skill.md"):
        assert f"{hashlib.sha256((PROMPTS / name).read_bytes()).hexdigest()}  prompts/{name}" in log


def test_every_arm_has_a_prompt_and_a_command_line_name():
    assert sorted(rewriting.ARMS) == ["meta", "no_meta", "one_sentence", "rules_only", "strong_generic"]
    names = [re.match(r"---\nname: (\S+)\ndescription: \S", read(name))[1] for name in rewriting.ARMS.values()]
    assert len(set(names)) == len(names)
    for command in ("adapt", "evolve", "rewrite"):
        args = command_line.parser().parse_args([command, "--out", "x", "--arms", *rewriting.ARMS])
        assert args.arms == list(rewriting.ARMS)
        try:
            with contextlib.redirect_stderr(io.StringIO()):
                command_line.parser().parse_args([command, "--out", "x", "--arms", "unknown"])
        except SystemExit:
            continue
        raise AssertionError("an unknown arm was accepted")


def test_rewrite_sends_the_prompt_of_the_arm(tmp_path):
    source = tmp_path / "bundle"
    (source / "example").mkdir(parents=True)
    (source / "example" / "SKILL.md").write_text("---\nname: example\ndescription: Example skill\n---\nOriginal.\n")
    for arm in ("rules_only", "strong_generic"):
        sent = []

        def chat(spec, system, user):
            sent.append(system)
            return "<<<NO_CHANGE>>>\n<<<END_NO_CHANGE>>>"

        target = tmp_path / arm / "r1" / "skills"
        with patch.object(rewriting, "chat", chat), patch.object(rewriting, "user_message", return_value="user"), \
             patch.object(rewriting, "model_spec", return_value={}), \
             patch.object(rewriting, "secret_tokens", return_value=set()):
            result = rewriting.rewrite({}, tmp_path, "skillsbench", "rewriter", arm, source, target)
        assert sent == [read(f"{arm}.md")]
        assert (result["arm"], result["status"], result["changed"]) == (arm, "no_change", False)
        assert (target.parent / "rewrite.json").is_file() and (target / "example" / "SKILL.md").is_file()


if __name__ == "__main__":
    import tempfile
    for name, check in sorted(globals().items()):
        if name.startswith("test_"):
            with tempfile.TemporaryDirectory() as folder:
                check(*([Path(folder)] if inspect.signature(check).parameters else []))
            print("ok", name)
