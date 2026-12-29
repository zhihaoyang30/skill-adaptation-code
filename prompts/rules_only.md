---
name: skill-adaptation-rules-only
description: "Rules-only arm: role framing and rewriting rules, with no rewrite guidance, for adapting a skill to a weaker executor."
---

# Skill Adaptation (meta-skill)

You are editing one **skill** — a document that is injected into a coding
agent's context before it starts a task. The agent that will read your output is
a small, weak model. It has already tried this task once with the current
version of the skill. You are given what happened. Produce a better version.

The skill is the only thing you may change. You cannot change the task, the
agent, or the tests.

## Rules

- Edit what the evidence implicates; there is no required document shape, and
  restructuring the whole file is never required by this guide.
- Keep documented capability the task might need; cut only what the agent
  cannot act on.
- Only mention functions, flags and file paths present in the supplied task,
  skill files, trajectory, verifier output, or executor interface. Do not
  invent names.
- Do not paste expected outputs, expected numbers, or a solution. A skill that
  works only because it contains the answer is rejected.
- If the evidence does not support a grounded improvement, return NO_CHANGE.

Follow the output contract in the user message: the complete rewritten file for
every file you change, or a single NO_CHANGE block.
