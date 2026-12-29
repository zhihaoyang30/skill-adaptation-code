# 00 · Statistics for the existing runs

Status: the script is in this folder and has been checked on synthetic runs only. It has not been run on the real runs. No model call is needed.

## Question

The published tables give one mean per cell. How wide are the intervals around the one-shot gains and around the gap between the two self-evolution arms? What do the rewrite logs say about how each arm produced its skills?

The definitions below are also the reporting standard for studies 01 to 04.

## Inputs

The run directories behind the two main results:

- one-shot adaptation: four strong rewriters and the weak self-rewrite, three weak executors, 103 pairs, plus the one-sentence arm with Kimi-K3;
- self-evolution: seven executors, arms `meta` and `no_meta`, rounds 0 to 5, with the original-skill control.

Runs made with this repository already have the needed files. Each task folder has a `history.json` with one row per trial (`benchmark`, `task`, `executor`, `mode`, `arm`, `round`, `reward`, `status`). Each rewritten bundle has a `rewrite.json` beside it (`status`, `changed`, `format_repairs`, and per file `accepted`, `reason`, `visible_token_count`).

Runs made with an earlier layout are first exported to two flat files with the same content:

```text
cells.csv     benchmark,task,executor,mode,arm,round,replicate,reward
rewrites.csv  benchmark,task,executor,mode,arm,round,status,changed,format_repairs,visible_tokens,chars_before,chars_after
```

## Definitions

Let `r(i, e, a, t)` be the reward of task `i`, executor `e`, arm `a`, round `t`. Only scored cells count.

For a contrast between arms `a` and `b` at round `t`:

```text
d(i, e) = r(i, e, a, t) - r(i, e, b, t)        defined when both cells are scored
D(i)    = mean of d(i, e) over the executors e in the pooling set E
estimate = 100 * mean of D(i) over tasks        in points
```

A task enters the pooled estimate only if `d(i, e)` is defined for every executor in `E`.

With replicates, `d(i, e)` is computed inside each replicate and then averaged over the replicates in which both cells are scored. Arms are compared only inside the same run.

Confidence interval: resample tasks with replacement inside each benchmark, so that the three benchmark counts stay fixed, 10,000 times with seed 0, and take the 2.5th and 97.5th percentiles of the resampled estimate. The task is the resampling unit because several executors and several rounds share the same task.

Win/tie/loss for one executor: the number of tasks with `d > 0`, `|d| <= 1e-9`, and `d < 0`.

Executor count: the number of executors in `E` whose mean `d` over tasks is positive. An exact two-sided binomial p-value may be added, with executors whose mean is exactly 0 left out. With seven executors it cannot go below 0.0156 (7 of 7), and 6 of 7 gives 0.125. Report the count itself.

## Primary contrasts

These four are fixed before computing anything. Every other number in this study is descriptive.

| ID | Setting | Contrast | Pooling set |
|---|---|---|---|
| P1 | one-shot, rewriter Kimi-K3 | `meta` minus `original` | three weak executors |
| P2 | one-shot, rewriter Kimi-K3 | `meta` minus `one_sentence` | three weak executors |
| P3 | self-evolution, round 5 | `meta` minus `no_meta` | three weak executors |
| P4 | self-evolution, round 5 | `meta` minus `no_meta` | all seven executors |

## Tables to produce

1. One-shot. For each rewriter: the gain over `original` per executor with win/tie/loss, and the pooled gain with its interval. For Kimi-K3 also P2.
2. Self-evolution by round. For rounds 0 to 5: the gap `meta` minus `no_meta` per executor, pooled over the three weak executors, over the four additional executors, and over all seven, each with its interval and the executor count. Add the gain of each arm over the same-round `original` control.
3. Per benchmark. P1 to P4 again inside SkillsBench, DocOps and Tessl. State next to each table that pooled rows weight tasks equally (32, 32 and 39 pairs).
4. Rewrite log. For each arm and round, from `rewrite.json`: the number of rewrites with status `accepted`, `rejected`, `no_change` and `invalid_format`; the number that needed a format repair; the reasons for rejection, grouped by their first words; the share of `no_change` after a passed attempt and after a failed one.
5. Skill length. Characters in the `SKILL.md` files before and after rewriting, by arm and round.

## Two checks on the self-evolution gap

Round-0 placebo. In `evolve`, round 0 executes the unchanged original bundle once as `original` and once for each arm. The contrast `meta` minus `no_meta` at round 0 therefore compares two executions of the same skill. Compute it exactly like P3 and P4. Its interval should cover 0, and its width shows how large a gap execution noise alone produces. If the existing runs did not execute round 0 separately for each arm, say so and skip this check.

Verifier-visible tokens. The gate accepts a token from the hidden tests when the rewriter was shown it, which in practice means it appeared in the trajectory digest or the verifier output, and counts it in `visible_token_count`. Report, per arm and round, how many accepted rewrites have a count above 0. Then recompute P3 and P4 after dropping every task and executor for which either arm accepted such a rewrite in any round. If the gap is carried by those tasks, the difference between the two contrasts will show it.

## Script

`paired_stats.py` computes everything above. It uses the standard library only. Run it from the repository root. Each `--runs` folder is one replicate and may hold several executors. Rows of one folder that carry different `repeat` numbers, as [`../03_repeated_runs/fixed_skills.py`](../03_repeated_runs/fixed_skills.py) writes them, are replicates too. Each invocation writes to a new folder.

One-shot, one run folder per rewriter (tables 1 and 3):

```bash
python experiments/00_statistics/paired_stats.py contrast \
  --runs runs/ONE_SHOT_KIMI_K3 --mode adapt \
  --contrast meta:original meta:one_sentence \
  --set weak=qwen36_flash,gemma4_e4b,qwen35_9b \
  --by-benchmark --out runs/stats_existing/one_shot_kimi_k3
```

Self-evolution, every round, round 0 being the placebo (tables 2 and 3):

```bash
python experiments/00_statistics/paired_stats.py contrast \
  --runs runs/SELF_EVOLUTION --mode evolve \
  --contrast meta:no_meta meta:original no_meta:original \
  --set weak=qwen36_flash,gemma4_e4b,qwen35_9b \
  --set additional=qwen35_27b,gemma4_26b,qwen35_plus,kimi_k25 \
  --set all=qwen36_flash,gemma4_e4b,qwen35_9b,qwen35_27b,gemma4_26b,qwen35_plus,kimi_k25 \
  --by-benchmark --out runs/stats_existing/evolve
```

Rewrite log and skill length (tables 4 and 5):

```bash
python experiments/00_statistics/paired_stats.py rewrites \
  --runs runs/SELF_EVOLUTION --out runs/stats_existing/rewrites
```

Options for the other checks:

| Option | Use |
|---|---|
| `--drop-visible-tokens` | the verifier-visible token check; drops the affected task and executor cells |
| `--tasks INDEX.json` | restrict to the tasks of an index, such as the headroom subset of study 01 |
| `--zero-fill` | score missing cells 0, as the sensitivity check for dropped cells; give `--tasks` so that tasks with no result at all are counted |
| `--rounds 5` | only some rounds |
| `--each-replicate` | also the pooled table of every single replicate, and the spread of single cells across replicates |
| `--cells cells.csv`, `--rewrites rewrites.csv` | read the flat exports in place of run folders |
| `--resamples`, `--seed` | default 10,000 and 0 |

Output of `contrast`:

| File | Content |
|---|---|
| `contrasts.csv` | one row per contrast, round, pooling set and benchmark: tasks used, tasks left out, estimate and interval in points, executor count and p-value |
| `executors.csv` | per executor: tasks, mean difference in points, wins, ties, losses |
| `left_out.csv` | tasks left out of a pooled estimate and the executors without a pair; written only if there are any |
| `settings.json` | arguments, rounds and pooling sets used, seed, number of resamples |

With `--each-replicate`, `replicates.csv` has the rows of `contrasts.csv` computed from one replicate at a time, and `spread.csv` has, per executor, arm and round, the mean reward and the sample standard deviation of a cell across replicates, averaged over the tasks with at least two replicates.

Output of `rewrites`: `rewrites.csv` with the counts per arm and round, and `rejections.csv` with the grouped reasons.

Two limits. Skill length counts the characters of `SKILL.md` files only. In one-shot runs the original bundle is not stored in the run folder, so the length columns stay empty there; use the flat export if they are needed.

`python experiments/00_statistics/test_paired_stats.py` runs twelve checks on small synthetic runs. They cover the estimate, the stratified bootstrap, the counts, replicates and repeats, missing cells, the rewrite log, the flat exports, and agreement with `analysis.summarize` on per-benchmark gains.

## Before reporting

- The number of scored cells matches the design. Missing cells are listed by task and executor.
- The means recomputed from the per-task cells reproduce the published cells. A difference is resolved before any interval is reported.
- Every number is in points.
