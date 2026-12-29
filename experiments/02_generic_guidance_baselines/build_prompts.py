#!/usr/bin/env python3
"""Build the two baseline prompts of study 02 from the meta-skill.

rules_only      the meta-skill without its diagnosis section
strong_generic  the meta-skill with that section replaced by generic_guidance.md

The frontmatter name and description are the only other change. Run from the
repository root:

  python experiments/02_generic_guidance_baselines/build_prompts.py           write prompts/*.md
  python experiments/02_generic_guidance_baselines/build_prompts.py --check   compare with the files on disk
"""
import argparse
import hashlib
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
PROMPTS = HERE.parents[1] / "prompts"
SECTION = "## First locate the break, then fix that\n"
RULES = "## Rules\n"
HEADING = "## How to rewrite\n"
HEADERS = {
    "rules_only": ("skill-adaptation-rules-only",
                   "Rules-only arm: role framing and rewriting rules, with no rewrite guidance, "
                   "for adapting a skill to a weaker executor."),
    "strong_generic": ("skill-adaptation-generic",
                       "Generic-guidance arm: general advice on rewriting a skill for a weak agent, "
                       "with the same role framing and rules, for adapting a skill to a weaker executor."),
}


def words(text):
    return len(text.split())


def split(meta):
    """The meta-skill as frontmatter, role framing, diagnosis section, and the rest."""
    front = re.match(r"\A---\n.*?\n---\n", meta, re.S)
    if not front or meta.count(SECTION) != 1 or meta.count(RULES) != 1:
        raise ValueError("The meta-skill needs frontmatter, one diagnosis heading and one Rules heading")
    start, end = meta.index(SECTION), meta.index(RULES)
    if not front.end() <= start < end:
        raise ValueError("The diagnosis section must come before the Rules section")
    return meta[:front.end()], meta[front.end():start], meta[start:end], meta[end:]


def build(meta, guidance):
    _, framing, _, rest = split(meta)
    guidance = guidance.strip()
    if words(guidance) > 400:
        raise ValueError(f"The guidance has {words(guidance)} words; the limit is 400")
    out = {}
    for arm, (name, description) in HEADERS.items():
        middle = HEADING + "\n" + guidance + "\n\n" if arm == "strong_generic" else ""
        out[arm] = f'---\nname: {name}\ndescription: "{description}"\n---\n' + framing + middle + rest
    if not 540 <= words(out["strong_generic"]) <= 660:
        raise ValueError(f"strong_generic has {words(out['strong_generic'])} words; the range is 540 to 660")
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--check", action="store_true", help="Write nothing; fail if a prompt on disk differs")
    args = ap.parse_args(argv)
    built = build((PROMPTS / "meta_skill.md").read_text(encoding="utf-8"),
                  (HERE / "generic_guidance.md").read_text(encoding="utf-8"))
    stale = []
    for arm, text in built.items():
        path = PROMPTS / f"{arm}.md"
        if args.check:
            if not path.is_file() or path.read_text(encoding="utf-8") != text:
                stale.append(path.name)
        else:
            path.write_text(text, encoding="utf-8")
        print(f"{hashlib.sha256(text.encode()).hexdigest()}  prompts/{path.name}  {words(text)} words")
    if stale:
        raise ValueError("Differs from the build: " + ", ".join(stale))
    return built


if __name__ == "__main__":
    try:
        main()
    except ValueError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        sys.exit(1)
