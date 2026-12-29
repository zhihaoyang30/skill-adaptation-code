# 03 · Repeated runs

Status: protocol, plus the driver for part B, which is checked with a stub in place of the executor. Not run yet.

## Question

Every published cell comes from one rewrite and one execution. Two things can move a score between runs: the rewriter may produce a different skill, and the executor may act differently on the same skill. How much do the one-shot gain and the self-evolution gap change when the whole pipeline is repeated, and how much of that change comes from each source?

## Design

Three parts, each isolating one source.

| Part | What is repeated | What stays fixed | Answers |
|---|---|---|---|
| A | rewrite and execution, one-shot | tasks, prompts, models | Is the one-shot gain stable across independent runs? |
| B | execution only | the round-5 skills of an existing self-evolution run | How much does a score move when the skill does not change? |
| C | the whole five-round chain | tasks, prompts, model | Does the round-by-round pattern repeat? |

Sampling settings are the ones of the published runs. Do not set a fixed seed that makes replicates identical. Record the `parameters` of every model profile in the run notes.

## Part A: one-shot replicates

- Tasks: the 103 selected pairs.
- Rewriter: Kimi-K3. Executors: Qwen3.6-flash, Gemma-4-E4B, Qwen3.5-9B.
- Arms: `original`, `one_sentence`, `strong_generic`, `meta`.
- Three replicates. The run of study 02, part A, is replicate 1, since it contains these arms. This study adds replicates 2 and 3.

Cost of the two new replicates: `2 * 103 * (1 + 3) * 3 = 2,472` executions and `2 * 103 * 3 * 3 = 1,854` rewriter calls.

```bash
for REP in 2 3; do
  for EXECUTOR in qwen36_flash gemma4_e4b qwen35_9b; do
    mkdir -p "runs/repeat_adapt/rep$REP/$EXECUTOR"
    python run.py list --suite selected | while IFS=/ read -r BENCH TASK; do
      python run.py adapt --suite selected --benchmark "$BENCH" --task "$TASK" \
        --executor "$EXECUTOR" --rewriter kimi_k3 \
        --arms one_sentence strong_generic meta \
        --out "runs/repeat_adapt/rep$REP/$EXECUTOR/$BENCH--$TASK" < /dev/null \
        || echo "$BENCH/$TASK" >> "runs/repeat_adapt/rep$REP/$EXECUTOR.failed"
    done
  done
  python run.py summarize --runs "runs/repeat_adapt/rep$REP" --out "runs/repeat_adapt/summary_rep$REP"
done
```

`summarize` rejects duplicate task cells, so each replicate is summarized on its own.

If study 02 has not been run, use the arms `one_sentence` and `meta` and run all three replicates here: `3 * 103 * (1 + 2) * 3 = 2,781` executions.

## Part B: fixed skills, repeated execution

- Skills: for each task, the original skill and the round-5 skills of the `meta` and `no_meta` arms from the existing self-evolution runs.
- Executors: Qwen3.5-9B and Qwen3.5-27B, each on its own round-5 skills.
- Three executions per skill.

Cost: `103 * 3 * 3 = 927` executions per executor, 1,854 for two. No rewriter call.

`run.py` has no option to execute a given bundle. [`fixed_skills.py`](fixed_skills.py) does it through `harnesses.runner.run_trial`.

First verify the stored bundles. This needs no model access and no Docker, and it lists every task that cannot be run:

```bash
python experiments/03_repeated_runs/fixed_skills.py --suite selected \
  --source runs/SELF_EVOLUTION_qwen35_9b --executor qwen35_9b --arms meta no_meta --round 5 --check-only
```

Then run, one invocation per task as in the other studies:

```bash
for EXECUTOR in qwen35_9b qwen35_27b; do
  mkdir -p "runs/fixed_skills/$EXECUTOR"
  python run.py list --suite selected | while IFS=/ read -r BENCH TASK; do
    python experiments/03_repeated_runs/fixed_skills.py --suite selected --benchmark "$BENCH" --task "$TASK" \
      --source "runs/SELF_EVOLUTION_$EXECUTOR" --executor "$EXECUTOR" \
      --arms meta no_meta --round 5 --repeats 3 \
      --out "runs/fixed_skills/$EXECUTOR/$BENCH--$TASK" < /dev/null \
      || echo "$BENCH/$TASK" >> "runs/fixed_skills/$EXECUTOR.failed"
  done
done
```

`--source` is the folder of the stored self-evolution run of that executor. Replace the two folder names with the real ones.

What the driver does:

- It finds the run folder of each task under `--source` and takes the bundle at `<benchmark>/<task>/<arm>/r5/skills`.
- Before any execution it checks three things for every task: the hash of each bundle equals the hash in the `rewrite.json` beside it and the hash of the round-5 trial in `history.json`; that trial was made by `--executor`; and the original skill on disk has the hash the stored run started from. If the stored run used another profile name for the same model, give it with `--source-executor`.
- Within a task it runs the original skill and the two evolved bundles back to back, and reverses the order on every second repeat, as `evaluate --repeats` does for its two conditions.
- After each trial it checks again that the bundle has not changed.
- It writes `<out>/<benchmark>/<task>/history.json` with one row per trial: the fields of the other runs, mode `fixed`, round 5, and `repeat`. Trials are in `<arm>/k<repeat>/trial`. `source.json` lists the hashes that were executed.

Like `run.py`, it refuses an existing output folder and stops at the first unscored trial.

Two limits. The stored run must have the layout this repository writes, with `rewrite.json` files. Runs made with other code need to be brought into that layout first, or the chains of part C can be the source for Qwen3.6-flash. `run.py summarize` rejects the output, because every cell appears three times; use the statistics script.

`python experiments/03_repeated_runs/test_fixed_skills.py` runs nine checks on a small stored run. One of them builds the stored run with `evolution/pipeline.py` and `evolution/rewrite.py` and is skipped if the requirements of the repository are not installed.

## Part C: self-evolution chain replicates

- Executor and rewriter: Qwen3.6-flash. Add a second weak executor if the budget allows.
- Arms: `meta` and `no_meta`, five rounds, with the `original` control every round.
- Two new chains, each started from the original skills.

Cost per chain: `103 * (1 + 2) * 6 = 1,854` executions and `103 * 2 * 5 = 1,030` rewriter calls. Two chains: 3,708 executions.

```bash
for REP in 2 3; do
  mkdir -p "runs/repeat_evolve/rep$REP"
  python run.py list --suite selected | while IFS=/ read -r BENCH TASK; do
    python run.py evolve --suite selected --benchmark "$BENCH" --task "$TASK" \
      --executor qwen36_flash --arms meta no_meta --rounds 5 \
      --out "runs/repeat_evolve/rep$REP/$BENCH--$TASK" < /dev/null \
      || echo "$BENCH/$TASK" >> "runs/repeat_evolve/rep$REP.failed"
  done
  python run.py summarize --runs "runs/repeat_evolve/rep$REP" --out "runs/repeat_evolve/summary_rep$REP"
done
```

The existing run of this executor is chain 1 only if it used the same prompt hashes, model version and harness. Otherwise run three new chains.

## Analysis

Statistics as defined in [`../00_statistics`](../00_statistics/README.md).

Part A. For each contrast (`meta` minus `original`, `meta` minus `one_sentence`, `meta` minus `strong_generic`):

- the pooled estimate of each replicate, and their mean and standard deviation across the three replicates;
- one interval from the bootstrap over tasks, with the three replicates averaged inside each task first;
- the number of replicates in which the estimate is positive.

Part B. For each executor:

- the standard deviation of a single cell across its three executions, averaged over tasks, per skill;
- the contrast `meta` minus `no_meta` with repeats averaged inside each task, and its interval;
- the same contrast computed from each single repeat, to show how far one execution can move it.

```bash
python experiments/00_statistics/paired_stats.py contrast --runs runs/fixed_skills --mode fixed \
  --contrast meta:no_meta meta:original no_meta:original \
  --set qwen35_9b=qwen35_9b --set qwen35_27b=qwen35_27b \
  --each-replicate --out runs/fixed_skills_stats
```

`contrasts.csv` has the second item, `replicates.csv` the third and `spread.csv` the first. For part A, give the three replicate folders to `--runs` with the same option.

Part C. For each chain, the gap `meta` minus `no_meta` at rounds 1 to 5. Report the per-round mean and range across chains and plot the chains as separate lines. State for each round how many chains have a positive gap.

Parts A and B together separate the two sources. The spread of the one-shot gain across replicates in part A contains both rewriting and execution variance. The spread across repeats in part B contains execution variance only.

## Reading the result

- The one-shot claim holds if the contrast `meta` minus `original` is positive in all three replicates and the interval from the averaged replicates excludes 0.
- The round-5 self-evolution claim for an executor holds if the gap with repeats averaged in part B excludes 0. If it does not, the paper reports the gap with its interval and makes no claim about its sign for that executor.
- A claim about the shape of the curve across rounds, such as one arm leading early and the other late, needs the same ordering in all chains of part C. Otherwise the paper reports round 5 only.

## Before running

- [ ] Prompt hashes equal those of the runs being replicated.
- [ ] Model, harness and judge versions recorded for every replicate.
- [ ] For part B, `fixed_skills.py --check-only` passes for both executors.
- [ ] A separate output root for every replicate.
