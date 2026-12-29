# 04 · Comparison with SkillRevise

Status: protocol only. Not run yet.

## Question

Both baselines in the paper are prompts written for the paper. SkillRevise (Liu et al., "SkillRevise: Improving LLM-Authored Agent Skills via Trace-Conditioned Skill Revision", arXiv:2606.01139) is a published method that revises a skill from execution traces. The self-evolution loop gives the rewriter the same kind of input. With the same executor, the same evidence, the same number of rounds and the same gate, does the `meta` arm end above SkillRevise?

## Scope

- Setting: self-evolution only. A method that conditions on a trace has no input in one-shot adaptation, where no rollout has taken place. Confirm this against the SkillRevise paper before writing it into the text.
- MASA (Yu et al., "Skill is Not One-Size-Fits-All: Model-Aware Skill Alignment for LLM Agents", arXiv:2605.30723) is included only if it can produce a rewritten skill under the matching rules below without training a model and without data beyond the evidence of the previous trial. If it cannot, the paper gives the reason in one sentence and discusses it as related work.

The method details below are not copied from either paper. They have to be filled in from the sources first.

## Step 1: method card

Before any code, write `experiments/04_trace_revision_baseline/method_card.md` from the SkillRevise paper and from its official code, if released:

- what the method reads (trace format, test feedback, task text, tool descriptions);
- how many model calls one revision takes, and the prompt of each call, word for word;
- whether it generates several candidates, keeps the best skill so far or rolls back, and which signal decides;
- which model does the revising in the original experiments;
- all hyperparameters;
- the arXiv version or the commit hash that was used.

List every point where this study departs from the published method, with the reason. The card is committed before the run.

## Step 2: matching rules

1. Tasks and executors. The 103 selected pairs. Qwen3.6-flash, Gemma-4-E4B and Qwen3.5-9B.
2. Reviser. The executor revises its own skill, as in the `meta` and `no_meta` arms. A stronger separate reviser is a different experiment, because the one-shot results show that the rewriter's strength changes the outcome.
3. Evidence. Only what `evolution/evidence.py` builds from the previous trial directory, or the same raw files in the format SkillRevise expects. No hidden test, no reference solution, no rubric, no extra rollout.
4. Rounds. Five rounds starting from the original skill, one execution of the current bundle per round, with the `original` control every round.
5. Model calls. If one revision takes several calls, allow them. Log the number of rewriter calls and the input and output tokens for every arm and report them next to the scores.
6. Selection. If the method chooses among candidates or keeps the best skill so far, it may use only rewards that the loop has already observed. The score reported for a round is always a new execution of the bundle the method holds at that round. A reward that was used to choose a bundle is never reported as that bundle's score.
7. Gate and contract. Every revision passes through `apply()` in `evolution/rewrite.py`, so the path, frontmatter, length and leakage checks are the same for all arms. A rejected revision keeps the previous bundle.
8. Same window. `meta`, the SkillRevise arm and the `original` control run in the same `evolve` invocation.

## Step 3: implementation

- Add an arm named `skillrevise`. `evolution/pipeline.py` calls `rewrite(config, task, benchmark, executor, arm, source, destination, last_trial)` for every arm, so the new method is dispatched inside `rewrite()` in `evolution/rewrite.py`. A single-prompt method only needs an entry in `ARMS`. A multi-call method needs its own function that returns the final reply and then goes through the existing `parse()` and `apply()`.
- Keep the SkillRevise prompts in their own files under `prompts/`, unchanged from the source apart from the output contract.
- Add the call and token counts to `rewrite.json`.
- Add the arm name to the `choices` of `--arms` in `run.py`.
- Add a test next to `test_evolution_uses_previous_bundle_and_self_model_even_after_zero` in `tests/test_protocol.py` that checks the new arm receives the previous bundle and the previous trial.

## Step 4: fidelity checks

- If the official code is released, run it on a few examples from its own setting and compare with the paper. If not, a second person checks the prompts in `method_card.md` against the paper.
- Pilot on 21 pairs, the first seven of each benchmark in index order (`--benchmark NAME --limit 7`), with Qwen3.6-flash and the arms `meta`, `no_meta` and `skillrevise`. A faithful implementation of a published revision method should not end clearly below the contract-only prompt. If it does, look for an implementation error before the full run. Fixes at this stage can only help the baseline.

The pilot results are not part of the reported comparison.

## Step 5: full run

Cost: `103 * (1 + 2) * 6 = 1,854` executions per executor, 5,562 for three. Rewriter calls: 515 per executor for `meta`, and 515 times the calls per revision for `skillrevise`.

```bash
for EXECUTOR in qwen36_flash gemma4_e4b qwen35_9b; do
  mkdir -p "runs/skillrevise_evolve/$EXECUTOR"
  python run.py list --suite selected | while IFS=/ read -r BENCH TASK; do
    python run.py evolve --suite selected --benchmark "$BENCH" --task "$TASK" \
      --executor "$EXECUTOR" --arms meta skillrevise --rounds 5 \
      --out "runs/skillrevise_evolve/$EXECUTOR/$BENCH--$TASK" < /dev/null \
      || echo "$BENCH/$TASK" >> "runs/skillrevise_evolve/$EXECUTOR.failed"
  done
done
python run.py summarize --runs runs/skillrevise_evolve --out runs/skillrevise_evolve_summary
```

If the budget allows, repeat with the four additional executors of the self-evolution table.

## Analysis

Statistics as defined in [`../00_statistics`](../00_statistics/README.md), pooled over the three weak executors.

| ID | Contrast | Round |
|---|---|---|
| T1 | `meta` minus `skillrevise` | 5 |
| T2 | each arm minus `original` | 1 to 5, as curves |

Also report, per arm: the rewrite log and the verifier-visible token counts of study 00, the length of the skills, and the rewriter calls and tokens per task.

## Reading the result

- T1 above 0 with an interval that excludes 0: the meta-skill does better than a published trace-conditioned method at the same number of rounds. State the token cost of both.
- T1 covers 0: the two are not separated. The paper can say that a fixed prompt matches SkillRevise in self-evolution and, unlike it, also applies when no trace exists. Whether that last part is true depends on the scope check above.
- T1 below 0: report it. The contribution is then the failure analysis and one-shot adaptation, and SkillRevise is the stronger choice once traces are available.

## Before running

- [ ] `method_card.md` committed, with the source version and the list of departures.
- [ ] Scope statements about one-shot adaptation and about MASA checked against the papers.
- [ ] Tests pass with the new arm.
- [ ] Pilot done and its outcome noted.
- [ ] Prompt hashes of all arms recorded.
