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
