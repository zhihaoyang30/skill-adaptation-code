# 02 · Generic guidance baselines

Status: both prompts are written and registered as arms, and checked without model calls. Not run yet.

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

The meta-skill with the diagnosis section removed. `prompts/rules_only.md` is `prompts/meta_skill.md` without everything from the heading `## First locate the break, then fix that` up to the line before `## Rules`, and with its own frontmatter `name` and `description`. Nothing else differs.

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

### The text in this repository

The advice was written on 2026-12-29 and is in [`generic_guidance.md`](generic_guidance.md): an introduction and ten items, 388 words. [`authoring_log.md`](authoring_log.md) has the model, the message sent and the unedited response. Three things differ from the steps above, and the log lists them: one line preceded the request, the session ran inside an agent tool with that tool's system prompt, and a closing note to the requester was dropped. Decide before the first run whether this is acceptable. If it is not, the log says how to replace the text.

Two properties of the text matter for the analysis:

- Item 9 tells the editor to turn what the test output shows into explicit requirements. In self-evolution this can put more tokens from the verifier output into the skill. Report G4 a second time with `--drop-visible-tokens`.
- Items 2 and 6 ask the editor to delete alternatives and background. The Rules section, which is the same in every arm, allows cuts only of what the agent cannot act on. The text was not edited to remove this conflict.

## Files and code

| File | Content |
|---|---|
| `prompts/rules_only.md` | the `rules_only` prompt, 226 words |
| `prompts/strong_generic.md` | the `strong_generic` prompt, 626 words; the meta-skill has 598 |
| [`generic_guidance.md`](generic_guidance.md) | the generic advice |
| [`authoring_log.md`](authoring_log.md) | how the advice was written, and the prompt hashes |
| [`build_prompts.py`](build_prompts.py) | builds both prompts from `prompts/meta_skill.md` and `generic_guidance.md`; with `--check` it compares the build with the files on disk |
| [`test_prompts.py`](test_prompts.py) | six checks |

```text
8c5f78fdc03b56da14dbebb6453ed6e5dc36a5d9b9d40e7e5a4e72935f6fe271  prompts/rules_only.md
cb87b848ffe510adfa15bbf9b01cb192bb99912443ae3ec54f32e753d1714375  prompts/strong_generic.md
```

Both arms are in `ARMS` in `evolution/rewrite.py`, in the `--arms` choices of `run.py`, and in the release list of `tools/package.py`. `MANIFEST.sha256.json` in the repository root still describes the published release and is written anew when the next release is built.

The checks need the requirements of the repository:

```bash
python -m pytest -q experiments/02_generic_guidance_baselines tests
```

They confirm that `rules_only` equals the meta-skill minus the diagnosis section, that `strong_generic` differs from the meta-skill only in that section and in the frontmatter, that neither file names a failure class, that the hashes in the log are current, and that `rewrite` sends the prompt of the arm as the system message.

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

```bash
python experiments/00_statistics/paired_stats.py contrast --runs runs/generic_adapt --mode adapt \
  --contrast meta:strong_generic meta:rules_only strong_generic:no_meta \
             meta:original strong_generic:original rules_only:original no_meta:original one_sentence:original \
  --set weak=qwen36_flash,gemma4_e4b,qwen35_9b --by-benchmark --out runs/generic_adapt_stats

python experiments/00_statistics/paired_stats.py contrast --runs runs/generic_evolve --mode evolve \
  --contrast meta:strong_generic meta:no_meta strong_generic:no_meta \
  --out runs/generic_evolve_stats

python experiments/00_statistics/paired_stats.py rewrites --runs runs/generic_evolve --out runs/generic_evolve_rewrites
```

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

- [x] `rules_only.md` and `strong_generic.md` committed with their hashes, `authoring_log.md` committed.
- [x] Word count of `strong_generic.md` between 540 and 660: 626.
- [x] Tests pass after the code edits.
- [ ] The authoring session accepted as it is, or the text replaced and the log updated.
- [ ] Smoke test on all three benchmarks with all five rewritten arms.
