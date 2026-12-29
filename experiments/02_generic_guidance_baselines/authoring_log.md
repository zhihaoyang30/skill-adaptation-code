# Authoring log for `strong_generic`

| Item | Value |
|---|---|
| Date | 2026-12-29 |
| Model | Claude Fable 5.2 (`claude-fable-5-2`) |
| Session | a new agent session of Claude Code, opened for this request |
| Messages sent | one |
| Tool calls and files read by the session | none |

The model is not a rewriter or an executor in any study of this folder.

## Message sent

One line, followed by the request of the protocol:

> Reply with plain text only. Do not use any tools and do not read any files.
>
> You are writing instructions for an editor. The editor receives a skill document (a Markdown file that is placed in a coding agent's context before the agent starts a task), the task instruction, and a description of the agent's tools. Sometimes the editor also receives a log of the agent's previous attempt and the output of the tests. The agent is a small, weak model. The editor must rewrite the skill so that this agent completes the task. Write the guidance section for the editor: general, concrete advice on how to rewrite a skill for a weak agent. Use a short introduction followed by a numbered list. Write between 340 and 400 words. Do not mention any benchmark, dataset or specific task.

## Response, unedited

```text
You are rewriting a skill document for a small model that follows instructions literally, loses track of long text, and rarely recovers from its own mistakes. Assume it will read the skill once, act on the first thing that looks actionable, and stop as soon as something appears to work. Your rewrite should leave it as few decisions as possible.

1. Start from the task, not the existing skill. Work out what a finished, correct result looks like (which files, where, in what format) and state it at the top of the skill.

2. Give one path. Where the original skill offers alternatives, choose the one that fits the task and the agent's tools, and delete the rest. A weak agent shown three options often mixes them.

3. Write the procedure as numbered steps in execution order. Each step contains one action and says what the agent should see afterwards.

4. Replace descriptions with exact text. Give full commands, file paths, function signatures and output formats that can be copied. If a value depends on the task, state where the agent reads it from.

5. Use only the tools the agent has. Check every command against the tool description, and remove anything that needs a missing program, network access or interactive input.

6. Cut whatever the task does not need: background, history, optional features, general advice. Every extra paragraph pushes the useful instructions further from the agent's attention.

7. If you have a log of a previous attempt, find the first point where it went wrong and what the agent believed at that moment. Add an instruction that prevents that specific mistake, placed at the step where it occurred, not in a list of warnings at the end.

8. Keep what already worked. If the earlier attempt got parts right, leave those instructions alone and change only what caused the failure.

9. Read the test output for what is actually checked. Exact names, formats, edge cases and numerical tolerances that the tests reveal belong in the skill as explicit requirements. Do not write expected answers into the skill; describe how to produce them.

10. Add a verification step before the agent finishes: a command to run and the output that means success. Say what to do when the check fails; the agent must not stop until it passes.

---
Note for the coordinator (not part of the guidance): the text above is 378 words without the list numbers and 388 with them. The last sentence of item 9 (no expected answers in the skill) is my addition to stop the editor leaking test answers; delete it if the experimental design does not want that constraint.
```

## What went into the prompt

The text above the horizontal rule is stored in `generic_guidance.md`. `build_prompts.py` puts it into `prompts/strong_generic.md` under the heading `## How to rewrite`. It has 388 words by `wc -w`, which counts the ten list numbers. No list item was cut and no word was changed.

The note below the rule is addressed to the requester and was left out. The note offers to delete the last sentence of item 9. The sentence was kept, because the protocol allows no edit.

## Differences from the protocol

1. One line came before the request. It told the session not to use tools and not to read files.
2. The session ran inside an agent tool with the default system prompt of that tool. It was not a bare API call. The session received the message above and nothing else from the requester: no paper, no meta-skill, no failure analysis, no file.
3. The note at the end of the response was dropped.

For a stricter reading of the protocol, send the request alone through a bare API call to a frontier model of another provider, replace `generic_guidance.md` with the first response, run `build_prompts.py`, and record the new session in this file. This is allowed until the first run of the study and not after it.

## Hashes

```text
cb87b848ffe510adfa15bbf9b01cb192bb99912443ae3ec54f32e753d1714375  prompts/strong_generic.md  626 words
8c5f78fdc03b56da14dbebb6453ed6e5dc36a5d9b9d40e7e5a4e72935f6fe271  prompts/rules_only.md  226 words
51bea190030b27734f25ed1854434b52fdcb05d59e82c866ef156bbb63e72d67  prompts/meta_skill.md  598 words
```
