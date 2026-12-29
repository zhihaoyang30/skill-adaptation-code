# 01 · Held-out tasks

Status: protocol only. Not run yet.

## Question

The 103 pairs were used three times: to select skill-sensitive pairs, to analyse weak-model failures, and to evaluate the meta-skill that came out of that analysis. Does the meta-skill, frozen as published, still help weak executors on tasks that took no part in any of these steps?

## Task pool

`data/screening.json` has 607 tasks and `data/selected.json` has 103 of them. The remaining 504 tasks are 55 from SkillsBench, 154 from DocOps and 295 from Tessl.

A held-out task can still use a skill that the 103 pairs use. Matching by skill name:

| Benchmark | Remaining tasks | No skill shared with the 103 | At least one skill shared |
|---|---:|---:|---:|
| SkillsBench | 55 | 37 | 18 |
| DocOps | 154 | 0 | 154 |
| Tessl | 295 | 261 | 34 |
| Total | 504 | 298 | 206 |

Every DocOps task uses the same four skill documents (`doc`, `pdf`, `pptx`, `xlsx`), so DocOps can test new tasks but not new skills. Matching by name is conservative for SkillsBench, where two tasks may carry different files under the same skill name.

The study therefore reports two strata. `new_skill` tasks share no skill name with the 103 pairs. `seen_skill` tasks share at least one.

## Before sampling: provenance check

List every task whose trajectories were read while the failure classes were defined or while the meta-skill was drafted, including drafts that were later discarded. All of them are excluded, together with the 103 pairs.

One thing to resolve here: the meta-skill printed in the paper's appendix refers to 602 measured model-task cells. 602 equals 86 times 7, which suggests an earlier pool of 86 pairs run by the seven models. That reading is a guess. Find the tasks behind the 602 cells and exclude any that lie outside the 103 pairs.

Write the extra exclusions, if any, to `experiments/01_heldout_tasks/excluded.json` as a list of `[benchmark, task]` pairs.

## Held-out set

230 tasks:

- SkillsBench: all 55 remaining tasks (37 `new_skill`, 18 `seen_skill`);
- Tessl: 100 tasks from 100 different skills, all `new_skill`. Tessl has several tasks per skill, and 150 unseen skills are available. One task per skill gives the widest skill coverage;
- DocOps: 75 of the 154 remaining tasks, all `seen_skill`.

The `new_skill` stratum has 137 tasks and the `seen_skill` stratum has 93.

Tasks are ordered by a SHA-256 hash of a fixed seed string and the task name, so the choice does not depend on a random number generator or a Python version. Run this from the repository root:

```bash
python - experiments/01_heldout_tasks/heldout.json <<'EOF'
import collections, hashlib, json, sys

SEED = "heldout-v1"
QUOTA = {"docops": 75, "tessl": 100}          # SkillsBench: every remaining task
out_path = sys.argv[1] if len(sys.argv) > 1 else "experiments/01_heldout_tasks/heldout.json"
excluded = set(map(tuple, json.load(open(sys.argv[2])))) if len(sys.argv) > 2 else set()

def order(*parts):
    return hashlib.sha256("|".join((SEED, *parts)).encode()).hexdigest()

selected = json.load(open("data/selected.json"))["pairs"]
screening = json.load(open("data/screening.json"))["pairs"]
used = {(p["benchmark"], p["task"]) for p in selected} | excluded
seen_skills = {(p["benchmark"], s) for p in selected for s in p["skills"]}
pool = [p for p in screening if (p["benchmark"], p["task"]) not in used]

def stratum(p):
    names = {(p["benchmark"], s) for s in p["skills"]}
    return "seen_skill" if names & seen_skills else "new_skill"

chosen = [p for p in pool if p["benchmark"] == "skillsbench"]
docops = sorted((p for p in pool if p["benchmark"] == "docops"), key=lambda p: order("docops", p["task"]))
chosen += docops[:QUOTA["docops"]]
by_skill = collections.defaultdict(list)       # Tessl: one task per skill, new skills only
for p in pool:
    if p["benchmark"] == "tessl" and stratum(p) == "new_skill":
        by_skill[tuple(p["skills"])].append(p)
skills = sorted(by_skill, key=lambda s: order("tessl-skill", *s))[:QUOTA["tessl"]]
chosen += [min(by_skill[s], key=lambda p: order("tessl", p["task"])) for s in skills]

chosen.sort(key=lambda p: (p["benchmark"], p["task"]))
index = {"schema_version": 1, "description": "Held-out tasks, disjoint from data/selected.json.", "pairs": chosen}
text = json.dumps(index, indent=2, ensure_ascii=False) + "\n"
open(out_path, "w", encoding="utf-8").write(text)
count = collections.Counter((p["benchmark"], stratum(p)) for p in chosen)
print(len(chosen), "tasks;", dict(sorted(count.items())))
print("sha256", hashlib.sha256(text.encode()).hexdigest())
EOF
```

With no exclusions the script prints 230 tasks and

```text
sha256 fc804379840a03ff1822ea4424a49b46c810a9321a6f3a31d2801501befda960
```

With exclusions, pass the file as a second argument (`python - experiments/01_heldout_tasks/heldout.json experiments/01_heldout_tasks/excluded.json`). The excluded tasks drop out and the next tasks in the same order take their place. Commit `heldout.json`, and `excluded.json` if there is one, before the first run.

To enlarge the set later, raise the two quotas. The order is fixed, so the current tasks stay in.

### Why 230 and not fewer

The half-width of a 95% interval on a pooled paired difference is about `1.96 * SD / sqrt(n)`, where `SD` is the standard deviation of the task-level differences `D(i)`. In points:

| Tasks | SD 0.20 | SD 0.25 | SD 0.30 |
|---:|---:|---:|---:|
| 60 | 5.1 | 6.3 | 7.6 |
| 103 | 3.9 | 4.8 | 5.8 |
| 137 | 3.3 | 4.2 | 5.0 |
| 230 | 2.6 | 3.2 | 3.9 |
| 504 | 1.7 | 2.2 | 2.6 |

The three SD values are planning values. Replace them with the SD measured in study 00. Gains on unselected tasks are likely to be smaller than on the 103 pairs, because many of these tasks leave a weak executor no room to improve, so a set of 60 tasks could not separate a real gain of a few points from zero.

## Headroom subset

The selection rule in `screening/select_pairs.py` keeps a pair only if the weak tier's mean with-skill score is below 0.80. The same cut defines the tasks on which a rewrite can help: a held-out task is a `headroom` task if the weak tier's mean with-skill score in the original 607-task screening run is below 0.80.

The cut uses the old screening scores, not the scores of this study. A cut on the new baseline would select tasks that happened to score low in that run, and their scores would rise on a rerun whatever the skill.

Write the list to `experiments/01_heldout_tasks/headroom.json` and commit it before the first run.

## Part A: one-shot adaptation

- Rewriter: Kimi-K3.
- Executors: Qwen3.6-flash, Gemma-4-E4B, Qwen3.5-9B.
- Arms: `original`, `one_sentence`, `meta`. Add `strong_generic` once study 02 has frozen it.
- No trajectory or verifier output is shown to the rewriter.

`adapt` rewrites inside each invocation, so each executor gets its own rewrite of every skill. The published one-shot table used one rewrite per skill for all executors. Independent rewrites average over rewriting variance and need no code change. State the difference in the write-up.

Cost with two rewritten arms: `230 * (1 + 2)` executions per executor, 2,070 for three executors, and `230 * 2 * 3 = 1,380` rewriter calls. A third arm adds 690 executions and 690 rewriter calls.

Smoke test on two tasks per benchmark:

```bash
SUITE=experiments/01_heldout_tasks/heldout.json
python run.py data-check --suite "$SUITE" > /dev/null && echo "index resolves"
for BENCH in skillsbench docops tessl; do
  python run.py adapt --suite "$SUITE" --benchmark "$BENCH" --limit 2 \
    --executor qwen36_flash --rewriter kimi_k3 --arms meta one_sentence \
    --out "runs/heldout_smoke/$BENCH"
done
```

Check that each task folder has a `history.json` with three scored rows and that both `rewrite.json` files have a status. Then the full run, one task per invocation:

```bash
SUITE=experiments/01_heldout_tasks/heldout.json
for EXECUTOR in qwen36_flash gemma4_e4b qwen35_9b; do
  mkdir -p "runs/heldout_adapt/$EXECUTOR"
  python run.py list --suite "$SUITE" | while IFS=/ read -r BENCH TASK; do
    python run.py adapt --suite "$SUITE" --benchmark "$BENCH" --task "$TASK" \
      --executor "$EXECUTOR" --rewriter kimi_k3 --arms meta one_sentence \
      --out "runs/heldout_adapt/$EXECUTOR/$BENCH--$TASK" < /dev/null \
      || echo "$BENCH/$TASK" >> "runs/heldout_adapt/$EXECUTOR.failed"
  done
done
python run.py summarize --runs runs/heldout_adapt --out runs/heldout_adapt_summary
```

Failed tasks are listed in the `.failed` files. Move their folders out of `runs/heldout_adapt/` before rerunning them and before `summarize`, as described in the [conventions](../README.md#running).

## Part B: self-evolution

- Executors: Qwen3.6-flash and Qwen3.5-9B. Each rewrites its own skill.
- Arms: `meta` and `no_meta`, five rounds, with the `original` control rerun every round.
- Tasks: the `headroom` subset first. Extend to all 230 tasks if the budget allows.

Cost per executor: `H * (1 + 2) * 6 = 18 * H` executions and `10 * H` rewriter calls for `H` tasks. All 230 tasks would cost 4,140 executions per executor.

```bash
SUITE=experiments/01_heldout_tasks/headroom.json
for EXECUTOR in qwen36_flash qwen35_9b; do
  mkdir -p "runs/heldout_evolve/$EXECUTOR"
  python run.py list --suite "$SUITE" | while IFS=/ read -r BENCH TASK; do
    python run.py evolve --suite "$SUITE" --benchmark "$BENCH" --task "$TASK" \
      --executor "$EXECUTOR" --arms meta no_meta --rounds 5 \
      --out "runs/heldout_evolve/$EXECUTOR/$BENCH--$TASK" < /dev/null \
      || echo "$BENCH/$TASK" >> "runs/heldout_evolve/$EXECUTOR.failed"
  done
done
python run.py summarize --runs runs/heldout_evolve --out runs/heldout_evolve_summary
```

`headroom.json` must have the same format as `heldout.json`: a `pairs` list whose rows are copied from the index.

## Analysis

Statistics as defined in [`../00_statistics`](../00_statistics/README.md), pooled over the executors of each part.

| ID | Part | Contrast | Tasks | What it tests |
|---|---|---|---|---|
| H1 | A | `meta` minus `original` | `headroom` | benefit where a weak executor has room to improve |
| H2 | A | `meta` minus `original` | all 230 | no harm on unselected tasks |
| H3 | A | `meta` minus `one_sentence` | `headroom` | guidance against a bare request |
| H4 | B | `meta` minus `no_meta`, round 5 | `headroom` | the self-evolution gap on new tasks |

Report H1 to H4 again inside the `new_skill` and `seen_skill` strata and inside each benchmark, with task counts. These breakdowns are descriptive.

Report the size of the `headroom` subset and its split by benchmark and stratum before any score.

## Reading the result

- H1 with an interval above 0 supports the claim that the frozen meta-skill transfers to new tasks. If the `new_skill` stratum agrees in sign and size, it also transfers to new skills.
- H2 supports "does not hurt" if the lower end of its interval is above -2 points. The margin is fixed here, before the run.
- If H1 covers 0, the paper's claims are limited to skill-sensitive pairs, and the write-up says that the gain was not reproduced on unselected tasks.
- H4 is read the same way as H1, for self-evolution.

## Before running

- [ ] Provenance check done, `excluded.json` written if needed.
- [ ] `heldout.json` and `headroom.json` committed, with their hashes in the run notes.
- [ ] Hash of `prompts/meta_skill.md` recorded. The file is not edited during this study.
- [ ] Model, harness and judge versions recorded.
- [ ] Smoke test passed on all three benchmarks.
