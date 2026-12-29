# 02 · Generic guidance baselines

Status: protocol only. Not run yet.

## Question

The meta-skill is compared with a one-sentence request in one-shot adaptation and with a contract-only prompt in self-evolution. Both baselines are much shorter than the meta-skill and contain no advice on how to rewrite. A gain over them could come from the four-class diagnosis, or from the fact that the rewriter received any long and careful guide.

This study adds two arms that separate these explanations.

## What the meta-skill contains

`prompts/meta_skill.md` has 598 words in three parts:

| Part | Words | Also in `no_meta_baseline.md` |
|---|---:|---|
| Frontmatter, title and role framing | 103 | yes |
| "First locate the break, then fix that": the four failure classes and their prescriptions | 372 | no |
| "Rules" and the pointer to the output contract | 123 | only the two hard rules |

`no_meta_baseline.md` has 160 words and `one_sentence_rewrite.md` has 86.

## New arms

### `rules_only`

The meta-skill with the diagnosis section removed. Copy `prompts/meta_skill.md` to `prompts/rules_only.md`, delete everything from the heading `## First locate the break, then fix that` up to the line before `## Rules`, and change the frontmatter `name` and `description`. Nothing else changes.

This arm is built mechanically, so its quality does not depend on who wrote it. It shows how much of the gain the general rules already give.

### `strong_generic`

The meta-skill with the diagnosis section replaced by generic rewriting advice of the same length. The role framing, the Rules section and the contract pointer stay word for word.

The replacement text must not come from anyone who knows the failure analysis. It is written once, by a model, from a fixed request:

1. Open a fresh session with a frontier model that is not used as rewriter or executor in the study. Give it no other context.
2. Send this request and nothing else:

   > You are writing instructions for an editor. The editor receives a skill document (a Markdown file that is placed in a coding agent's context before the agent starts a task), the task instruction, and a description of the agent's tools. Sometimes the editor also receives a log of the agent's previous attempt and the output of the tests. The agent is a small, weak model. The editor must rewrite the skill so that this agent completes the task. Write the guidance section for the editor: general, concrete advice on how to rewrite a skill for a weak agent. Use a short introduction followed by a numbered list. Write between 340 and 400 words. Do not mention any benchmark, dataset or specific task.

3. Take the first response. If it is longer than 400 words, cut whole list items from the end until it fits. Make no other edit.
4. Put the text under a heading `## How to rewrite` in place of the diagnosis section and save the file as `prompts/strong_generic.md`. The whole file must have between 540 and 660 words, which is within 10% of the meta-skill.
5. Save the request, the model name and version, the date and the unedited response in `experiments/02_generic_guidance_baselines/authoring_log.md`.
6. Commit both files, with the SHA-256 of the prompt in the log, before any run. The prompt is not revised after results are seen.

A frontier model may well give advice that overlaps with the four prescriptions, such as stating the task scope or adding a verification step. That is the point of the comparison. If generic advice does as well as the diagnosis, the paper should say so.

## Code changes

Each new arm needs three small edits:

- add the prompt file under `prompts/`;
- add the arm to `ARMS` in `evolution/rewrite.py`, for example `"strong_generic": "strong_generic.md"`;
- add the arm name to the `choices` of `--arms` in `run.py`.

For a later release, also add the files to `FILES` in `tools/package.py`, to the table in `prompts/README.md`, and regenerate `MANIFEST.sha256.json`. Run `python -m pytest -q tests` after the edits.

## Part A: one-shot adaptation

- Tasks: the 103 selected pairs.
- Rewriter: Kimi-K3.
- Executors: Qwen3.6-flash, Gemma-4-E4B, Qwen3.5-9B.
- Arms: `original`, `one_sentence`, `no_meta`, `rules_only`, `strong_generic`, `meta`, all in the same invocation.

Cost: `103 * (1 + 5) = 618` executions per executor, 1,854 for three, and `103 * 5 * 3 = 1,545` rewriter calls. As in study 01, each executor gets its own rewrites.

```bash
for EXECUTOR in qwen36_flash gemma4_e4b qwen35_9b; do
  mkdir -p "runs/generic_adapt/$EXECUTOR"
  python run.py list --suite selected | while IFS=/ read -r BENCH TASK; do
    python run.py adapt --suite selected --benchmark "$BENCH" --task "$TASK" \
      --executor "$EXECUTOR" --rewriter kimi_k3 \
      --arms one_sentence no_meta rules_only strong_generic meta \
      --out "runs/generic_adapt/$EXECUTOR/$BENCH--$TASK" < /dev/null \
      || echo "$BENCH/$TASK" >> "runs/generic_adapt/$EXECUTOR.failed"
  done
done
python run.py summarize --runs runs/generic_adapt --out runs/generic_adapt_summary
```

Run a smoke test first with `--limit 2` per benchmark, as in study 01.

`adapt` executes the arms in the order given. To spread serving drift across arms, reverse the order of `--arms` for every second task, or shuffle it per task with a recorded seed.

## Part B: self-evolution

In one-shot adaptation the rewriter has no trajectory, so the four classes work as a checklist. In self-evolution the rewriter reads the previous attempt, which is the setting the diagnosis was written for. The generic guide is therefore also tested there.

- Tasks: the 103 selected pairs.
- Executor: Qwen3.6-flash, which also rewrites. Add Qwen3.5-9B if the budget allows.
- Arms: `meta`, `no_meta`, `strong_generic`, five rounds.

Cost per executor: `103 * (1 + 3) * 6 = 2,472` executions and `103 * 3 * 5 = 1,545` rewriter calls.

```bash
python run.py evolve --suite selected --benchmark "$BENCH" --task "$TASK" \
  --executor qwen36_flash --arms meta no_meta strong_generic --rounds 5 \
  --out "runs/generic_evolve/qwen36_flash/$BENCH--$TASK"
```

inside the same per-task loop as above.

## Analysis

Statistics as defined in [`../00_statistics`](../00_statistics/README.md), pooled over the executors of each part.

| ID | Part | Contrast | What it tests |
|---|---|---|---|
| G1 | A | `meta` minus `strong_generic` | diagnosis against generic advice of equal length |
| G2 | A | `meta` minus `rules_only` | what the diagnosis section adds to the rules |
| G3 | A | `strong_generic` minus `no_meta` | whether detailed guidance of any kind helps |
| G4 | B | `meta` minus `strong_generic`, round 5 | G1 when the rewriter sees the previous attempt |

Also report every arm's gain over `original`, per executor and pooled, the rewrite log of table 4 in study 00 for each arm, and the length of the rewritten skills. A generic guide may produce longer skills, and length alone can change a weak executor's score.

## Reading the result

| Outcome | Reading |
|---|---|
| G1 and G4 above 0, intervals exclude 0 | The four-class diagnosis adds to generic guidance. The current claim stands, with `strong_generic` as the reference baseline. |
| G1 covers 0, G4 above 0 | The diagnosis matters when there is a trajectory to diagnose. The one-shot claim is about guided rewriting in general, the self-evolution claim about the diagnosis. |
| G1 and G4 cover 0, G3 above 0 | Detailed guidance helps and the four classes are not shown to be needed. The contribution is then the failure analysis and the finding that adaptation helps weak executors, and the paper says this. |
| G2 covers 0 | The Rules section carries the gain. Report it and name the rules that matter. |

The table is fixed before the run. A result that does not fit a row is reported as it is.

## Before running

- [ ] `rules_only.md` and `strong_generic.md` committed with their hashes, `authoring_log.md` committed.
- [ ] Word count of `strong_generic.md` between 540 and 660.
- [ ] Tests pass after the code edits.
- [ ] Smoke test on all three benchmarks with all five rewritten arms.
