# Subagent limit of the session

How many subagents may run at once in this session. The user decides it once, before the
work starts. The commands new, plan, create, enhance, test, debug and verify settle it here; the
others obey it.

## Settle it

After the preconditions and before step 1. The first line that applies wins:

1. **The input sets it**, as `--max-subagents <n>` or in words about subagents: use it, ask nothing. It
   is never part of the description or the symptom.
2. **This session already has a limit:** keep it, ask nothing. A new conversation has none.
3. **The user can answer**, also in `--auto`: ask the question below. No recommendation
   answers it for them.
4. **Nobody can answer** ({{#claude}}`claude -p`, `codex exec`{{/claude}}{{#codex}}`claude -p`, `codex exec`{{/codex}}{{#both}}, {{/both}}{{#antigravity}}`agy -p`{{/antigravity}}): use 3.

Only a whole number from 1 is valid; say so in one line when it is not. A wrong flag counts as no
flag; a wrong answer is asked once more, and then it is 3. A lower limit in the constitution wins:
it replaces the options above it, and when it is 1 ask nothing.

## The question

It is about the session: it does not count toward the 5 questions of the command.
Ask it alone, in the user's language:

> How many subagents may work at the same time in this session? More subagents are faster and use your
> usage limit faster. It is a ceiling: the work often needs fewer.

- **Up to 3 (Recommended):** the balance the kit uses by default.
- **1 at a time:** the slowest, with the steadiest use.
- **Up to 6:** the fastest with many independent tasks; the limit can run out sooner.

Never promise a cost, a time or that the usage limit will be enough: you cannot read
it.{{#claude}} The user sees it with `/usage`.{{/claude}}

Then print, in the user's language: `🤖 Subagents: up to N at once in this session.`

## Apply it

- It caps subagents, over every "in parallel" and "in one message" of the kit. Other tool calls still
  go together.
- Count each subagent that started and has not returned, in the background and continued ones too.
  Start another only while the count is below N; the rest waits.
{{#antigravity}}
- On Antigravity only this count caps them.
{{/antigravity}}
- It changes how many run together, never what is done: same tasks, personas, tests and gates, and
  no task moves inline because of it. Never start one to fill N.
- With 1: no parallel batch, no tests of the next story ahead, one brief for the planner.
- The user may change N at any time, from the next delegation on.
- When the runtime refuses one while others run, wait for one to return.
- When the user asks to stop, start nothing new, let the running ones return, record what they
  finished as the command does and name the command that resumes.
- In an `--auto` chain, pass `--max-subagents N` to the next command.
- Keep N in a compaction summary. If it was lost, this comes before "Settle it": in an `--auto` chain,
  or with nobody to answer, use 1; otherwise ask again.
- Say N, where it came from and the most that ran at once in the final answer. Never write them to
  memory or to an artifact: they are of this person and session.
