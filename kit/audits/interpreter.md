# Python interpreter for the audits

Every skill that runs an audit first finds a working Python interpreter. Do this once per session
and reuse the result.

1. Try the candidates in this order: `python`, then `py -3` (Windows only), then `python3`.
2. Validate each candidate by **executing** `<candidate> --version` with its output captured and a
   timeout of about 10 seconds. A candidate is valid only when the command exits 0 and prints
   `Python 3.<minor>` with a minor version of 9 or more (`Python 3.9.0` and newer). `Python 2.7.18`
   or `Python 3.8.10` is not valid: try the next candidate. Never accept a candidate just because it
   exists on `PATH`: the Microsoft Store stub (`python.exe` or `python3.exe` under `WindowsApps`)
   prints nothing, exits non-zero (9009) or opens the Store, and can block when attached to a
   console, so a timeout counts as a failure.
3. Use the first candidate that succeeds for every audit in the session, by that name and never by
   its full path: the permissions of the kit name `python` and `python3`.
4. If no candidate succeeds, every audit is `SKIPPED (no Python)`. Say so in the report and fall
   back to the project's own build, test and lint commands recorded in `.redevkit/memory/tech.md`.

An agent runs each candidate as a command of its own (`python --version`, then the next one): a loop
stops at a permission prompt. Snippets for a script, not for an agent, are in `README.md` beside
this file, under the heading Interpreter detection protocol.
