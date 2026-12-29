# Follow-up experiments

This folder holds the protocols for five follow-up studies of the meta-skill. Each subfolder has one README with the question, the design, the cost in model calls, the commands, and how the result will be read. The protocols were written before the runs. The folder also holds the statistics script, the two baseline prompts of study 02 with their build script, and the driver for part B of study 03. No study has been run and no result is included.

| Folder | Question | New executions |
|---|---|---:|
| [`00_statistics`](00_statistics/README.md) | How much uncertainty is there in the numbers already reported? | 0 |
| [`01_heldout_tasks`](01_heldout_tasks/README.md) | Does the frozen meta-skill help on tasks that took no part in building it? | 2,070 |
| [`02_generic_guidance_baselines`](02_generic_guidance_baselines/README.md) | Does the gain come from the four-class diagnosis, or would any long rewriting guide give it? | 1,854 + 2,472 |
| [`03_repeated_runs`](03_repeated_runs/README.md) | Do the gains hold across independent runs? | 2,472 + 1,854 + 3,708 |
| [`04_trace_revision_baseline`](04_trace_revision_baseline/README.md) | How does the meta-skill compare with SkillRevise at the same budget? | 5,562 |

An execution is one rollout of an executor on one task. Each README lists rewriter calls separately and gives the formula behind its count.

## Order

1. `00_statistics` needs no model call and defines the statistics every other study reports.
2. `02_generic_guidance_baselines` is the cheapest new run. It freezes the `strong_generic` prompt that studies 01 and 03 reuse, and its one-shot run is the first replicate of study 03.
3. `01_heldout_tasks` can start as soon as its task index is committed. It does not depend on study 02 unless the `strong_generic` arm is added.
4. `03_repeated_runs`, part A, adds two replicates to the run of study 02.
5. `04_trace_revision_baseline` needs the most engineering and can run in parallel with the others.

## What each study needs before it starts

Every run needs the setup of the main README first: Docker, Python 3.12 or later, the requirements, a `configs/local.json` with the profiles below and their API keys in the environment, `python run.py fetch`, and `python run.py doctor`.

| Study | Part | Code and prompts in place | Still needed before the run |
|---|---|---|---|
| 00 | statistics | yes | the per-task results of the published runs, as run folders or as the flat tables of that README. No model call. |
| 01 | A, one-shot | yes | `heldout.json` generated with the script in that README and committed, after the provenance check |
| 01 | B, self-evolution | yes | `headroom.json`, which needs the screening scores of the published runs |
| 02 | A and B | yes | a decision on the authoring session of `strong_generic`, then the smoke test |
| 03 | A, one-shot replicates | yes | nothing; with `strong_generic` it reuses the run of study 02 as replicate 1 |
| 03 | B, fixed skills | yes | the stored round-5 bundles of both executors, in the layout this repository writes |
| 03 | C, chain replicates | yes | nothing |
| 04 | all | no | the method card filled from the SkillRevise paper, then the new arm |

The checks for the files in this folder and the tests of the repository run without a model and without Docker:

```bash
python -m pytest -q experiments tests
```

## Conventions used in all five

### Model profiles

The commands assume a `configs/local.json` with these profile names. Any names work if they are used consistently.

| Profile | Model in the paper | Role |
|---|---|---|
| `qwen36_flash`, `gemma4_e4b`, `qwen35_9b` | Qwen3.6-flash, Gemma-4-E4B, Qwen3.5-9B | weak executors |
| `qwen35_27b`, `gemma4_26b`, `qwen35_plus`, `kimi_k25` | Qwen3.5-27B, Gemma-4-26B, Qwen3.5-plus, Kimi-K2.5 | additional executors in self-evolution |
| `kimi_k3` | Kimi-K3 | one-shot rewriter |
| `judge` | the Tessl judge of the published runs | Tessl scoring |

Use the same served model versions, harness versions and judge as the published runs, and write them into the notes of every run. If a version is no longer available, say so in the notes and rerun the affected baseline in the same window.

### Scores and controls

Rewards are stored in [0, 1]. Tables report them times 100, as points.

Every comparison uses the `original` arm that `adapt` and `evolve` run in the same invocation as the rewritten arms. Scores from different time windows are never compared directly.

### Frozen files

The prompts and the gate are fixed before a study starts. Record `shasum -a 256` of every prompt in the run notes. The published meta-skill is

```text
51bea190030b27734f25ed1854434b52fdcb05d59e82c866ef156bbb63e72d67  prompts/meta_skill.md
```

The two baseline prompts added for study 02 are

```text
8c5f78fdc03b56da14dbebb6453ed6e5dc36a5d9b9d40e7e5a4e72935f6fe271  prompts/rules_only.md
cb87b848ffe510adfa15bbf9b01cb192bb99912443ae3ec54f32e753d1714375  prompts/strong_generic.md
```

If the published runs used a meta-skill with a different hash, decide which text is the frozen one before starting, use it everywhere, and state the choice in the write-up. No prompt is edited after the first result of a study is seen.

### Running

`run.py` refuses to write into an existing directory and stops at the first unscored trial. For long runs, start one invocation per task so that an infrastructure error costs one task:

```bash
mkdir -p runs/NAME
python run.py list --suite SUITE | while IFS=/ read -r BENCH TASK; do
  python run.py SUBCOMMAND --suite SUITE --benchmark "$BENCH" --task "$TASK" \
    OPTIONS --out "runs/NAME/$BENCH--$TASK" < /dev/null \
    || echo "$BENCH/$TASK" >> runs/NAME.failed
done
```

Before rerunning a failed task, move its directory out of `runs/NAME/`. `summarize` reads every `history.json` under the folder it is given and rejects duplicate task cells.

A cell that is still unscored after two reruns is dropped for every arm of that task and executor. Report how many cells were dropped, and repeat the main table with those cells scored 0 as a sensitivity check.

### Statistics

All studies report the quantities defined in [`00_statistics`](00_statistics/README.md): task-level paired differences, a bootstrap confidence interval over tasks, and win/tie/loss counts. `run.py summarize` gives per-benchmark means and paired gains only, so the pooled estimates and intervals come from `00_statistics/paired_stats.py`.

### What to commit

`runs/` is ignored by git. Commit task indexes, new prompts and authoring logs before the run that uses them. Commit result tables only when they are meant to be public.
