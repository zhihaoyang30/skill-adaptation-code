# Prompts

Reusable system prompts and the shared rewrite contract:

| file | role |
|---|---|
| `meta_skill.md` | **The meta-skill S.** Four rubric-derived failure classes (EXE / CTX / IF / REF) ordered by execution depth, an earliest-breakpoint rule, and one local prescription per class. Used as the *system* message of every meta-arm rewrite. |
| `no_meta_baseline.md` | The contract-only baseline S is measured against: identical role framing and hard rules, zero rewrite guidance. |
| `one_sentence_rewrite.md` | The one-sentence instruction arm ("This skill document is not friendly to a weak model. Rewrite it."). |
| `rules_only.md` | The meta-skill without its diagnosis section: role framing and the Rules section only. Built by `experiments/02_generic_guidance_baselines/build_prompts.py`. |
| `strong_generic.md` | The meta-skill with the diagnosis section replaced by generic rewriting advice of about the same length. Same builder; the advice and how it was written are in `experiments/02_generic_guidance_baselines/`. |
| `output_contract.md` | The FILE / NO_CHANGE output contract appended to every arm's user message. |
| `failure_capsule.md` | The deterministic evidence format the rewriter sees in self-evolution. |

All guidance prompts share the same hard rules (same `name:` in the
frontmatter, no pasted answers, NO_CHANGE escape hatch) so the arms differ in
guidance only.
