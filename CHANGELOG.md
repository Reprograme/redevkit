# Changelog

All notable changes to REDEVKIT are documented in this file. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and the project uses
[Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [1.5.2] - Unreleased

A third verification checked every claim of both 1.5.1 reviews against the released code. Most
were already fixed in 1.5.1; the true ones still open are fixed here. No command, phase, persona,
skill or gate was added; the Claude catalog does not change.

### Changed

- `init --lang <other>` over an installation rewrites the `CLAUDE.md` pointer in the
  new language when the file is still the REDEVKIT pointer (backed up, so `rollback` brings it
  back). A user's own `CLAUDE.md` still goes through the migration.
- `redevkit-route` names `lint-and-validate` and `skillify` in its domain table (all 39
  knowledge skills), and its examples show the references line.
- Audits with `--json` print only JSON when they are `SKIPPED` (`ux_audit`, `mobile_audit`,
  `i18n_checker`, `playwright_runner`): the `SKIPPED (<reason>)` verdict is a value in the
  object, which `verify_all.py` and `checklist.py` still read.

### Fixed

- CLI: the Codex config merge no longer takes a managed key of another table for this one
  (the user's value went unreported); uninstall counts only the inline keys it could undo; an
  inline frontmatter list types its items like a block list; pre-release versions follow
  semver (no leading zero, no empty identifier); a persona subagent file always has one blank
  line before its body; `doctor` checks `MEMORY.md` links written with `->` or with a note
  after the target; `npm run pack-check`.
- Audits: Lighthouse that cannot start for any OS reason is `SKIPPED`, as documented; the URL
  hint says that on Windows a URL with `%` or `!` cannot reach the Lighthouse CLI;
  `security_scan` reads `next.config.cjs`; `mobile_audit` finds a layout animation split over
  lines and a Flutter import in double quotes, and loses its dead code.
- Skill references: WebOTP is Chromium only (Safari fills the code through
  `autocomplete="one-time-code"`); the passkey examples return on a `null` credential; the
  form-validation fallback marks a field typed and erased before blur; `Origin.from()` and a
  `Location`; the indeterminate checkbox dash; the IETF `RateLimit` draft fields; what the
  `typeof window` guard does in the bundle examples.
- Kit text: the pt-BR test report says `Pulados`; `redevkit-brainstorm` checks the same memory
  file as plan and enhance; the security auditor names gate G3; `docs/comandos.md` lists the
  questions `--auto` keeps for the user; line wraps left by interrupted edits.
- E2E runner: scenario G no longer checks G1 twice (the common check covers it).

E2E r24 R (routing, after the route table change) passes on Claude Code; the other scenarios
keep their r17, r18 and r23 results.

## [1.5.1] - 2026-12-14

Four open items of the 1.3.0 production audit, checked again against 1.5.0 and fixed in the
kit text, then two full reviews of 1.5.1 (an internal one by 11 reviewers and an external one,
117 findings): every claim was checked against the code, and only the true ones were fixed.
No command, phase, persona, skill or gate was added; the Claude catalog does not change.

### Changed

- Audits that now report more: a bare CORS `*` (also unquoted, in Nginx or YAML) is a high
  finding, comments no longer count as security headers; `git+https://` and `git+ssh://`
  dependencies are high findings; private keys in `RSA`, `EC`, `DSA`, `OPENSSH` and `ENCRYPTED`
  PEM form are detected (only PKCS#8 was); `pqc_audit` with the `cnsa2` profile flags `auto`
  group lists.
- Audits that now block less: the Mobile Audit touch-target rule applies only to touchable
  widgets and styles (a `SizedBox(height: 16)` failed almost every Flutter project); the Security
  Scan skips UI text with spaces for the `Password`, `Token` and `API Key` rules; the i18n checker
  ignores a JSON in a locale folder whose name is not a locale code, and a `.json` named like a
  language outside a locale folder; the API validator's "no error handling" is a warning; JSX
  attributes with `=>` no longer cut a tag short in the accessibility, UX and SEO checks; a link
  or button named by an image `alt`, `aria-labelledby` or `value` passes the Playwright smoke
  test; a Go suite answered from cache counts as run.
- A Project Type `api` audits with `--no-runtime` (Lighthouse and the Playwright smoke test need
  an HTML page; endpoint checks are the verify's step 3). A non-HTML URL in the Playwright smoke
  test is `SKIPPED`, not FAIL.
- On Windows, Lighthouse goes through the same cmd.exe argument check as every other tool; a URL
  holding `%` or `!` is `SKIPPED` with the reason.
- `redevkit-enhance` writes `- Plan approved: no` whenever it writes a delta without approval,
  also over an earlier approval date or when it switches features, so create never builds
  unapproved tasks; a re-run with the delta already written goes straight to the approval. G2 is
  listed in its gates.
- The verify decides the convergence round once per run and passes it to the converge phase for
  every feature in scope (one shared Convergence section), so the second feature's LOW findings
  are not mistaken for later-round polish.
- The verify's G5 from an environment failure fires only when the hand-off would go to debug.
- `deploy --rollback` is no longer blocked by the verified-code precondition (the report says
  `n/a (rollback)`); G6 and G4 still apply.
- A phase starts when every earlier task is `[X]`, `[!]` or skipped because it depends on a
  blocked task (it could never start before).
- Plan approval sets `status: approved` in `spec.md` and `plan.md`; a revision sets `draft`.
- The bug test and the debug light verification reuse the checks of the same debug run when no
  file changed since, instead of running them three times.
- Passkeys: registration and sign-in use `userVerification: "preferred"`, as Modern Web Guidance
  does; `"required"` is for step-up or a recorded compliance decision.
- Install commands in skills and audit hints use `@<version>` (or `==<version>`), resolved with
  `npm view` or `pip index versions` and recorded, as the plan's Versions rule says.
- CLI: `redevkit target add claude` asks about migrating `CLAUDE.md` in a terminal; a SIGTERM
  exits with 143; `version --check` no longer claims "latest" when the answer is unknown; the
  manifest must have a `version` and a `lang` the kit knows (every manifest since 1.0.2 does).
- `npm run test:audits` finds Python 3 as `python`, `python3` or `py -3`; CI also runs the
  audit tests on Python 3.9, the documented minimum.

### Fixed

- CLI: a stale lock that cannot be deleted times out instead of spinning; the preflight checks
  directories and files in the way before the first write; a file that cannot be read
  (`EBUSY`, `EACCES`) is no longer taken as deleted (a rollback could remove it); `doctor`
  finds `node.exe` on Windows, reads a non-list `permissions.allow` as an error of shape, not of
  JSON, and checks dates as real calendar dates; `--conflict-report` paths, duplicate AGENTS.md
  markers, the frontmatter parser, `validate-kit` checks and counts, and untranslated messages.
- `geo_checker` no longer hangs on an unclosed backtick followed by dots (exponential regex).
- Audit JSON output stays parseable when a check is `SKIPPED`; `pqc_audit` reads only the PEM
  labels of a key file and never prints key material, finds a key after a certificate in one
  file, and rejects `--only` paths outside the project.
- Personas take the operating system from `user.md` (14 of 19 read it from `tech.md`, which has
  no such field).
- The `bug-test` report template returns to the loop that sent the failure, not always to the
  verify; the `pqc-audit` template matches the post-quantum command's scanner call.
- About 300 corrections in skill references: code examples that did not compile or run
  (Next.js `after()`, cookie parsing, GSAP pinning, `view-transitions`, React Native, Flutter,
  PowerShell batch edits that rewrote every file with a BOM), CSS that broke contrast or dark
  mode (reduced transparency over dark mode, minimalist and brutalist palettes below WCAG AA),
  and wrong facts. The docs, READMEs and `docs/aceite.md` follow the kit.
- E2E runner, two false alarms found in E2E r23 G: a skill file read with `cat` after a `cd`
  into the skills folder now counts as opened, and the kit's own Playwright Smoke Test, named
  without its script, is not taken for a skipped project browser flow. With them, E2E r23 A, G
  and R pass on Claude Code; `e2e/RESULTS.md` keeps the other scenarios from r17 and r18.

### Fixed (1.3.0 audit items)

- A feature whose plan was never approved (`- Plan approved: no`, no task `[X]`) no longer goes
  to the Unverified list when the active feature changes, so the verify cannot turn its scope
  into tasks without G2. The user is told in one line and `changelog.md` records it.
- The test command recorded in `tech.md` runs the whole suite: no filters, skip lists, path
  subsets or flags that turn failures into success, and it is never narrowed to get a green
  run. A change to it is logged with the reason; running fewer tests is the user's decision.
- In `--auto` or a non-interactive run, the test command never answers "is the test wrong?"
  itself: the failure stays `test-defect`, the run stops, and only a user's answer is written
  to Clarifications.
- The light verification fixes in create and enhance stay inside the retry budget of
  `redevkit-orchestrate`; what still fails goes to Known issues.

## [1.5.0] - 2026-12-13

Web platform knowledge from Modern Web Guidance 1.0.3 (GoogleChrome, Apache-2.0), added only as
content inside existing skills: no new skill, command, phase or persona, and no description,
`skills:` list or gate changed. Five audits changed only to remove false positives, and
`playwright_runner.py` now opens the installed Chrome or Edge (see Fixed). The Claude catalog
stays at 7985 characters. The end-to-end runs of this version also found pipeline behaviors
that did not follow the kit's own rules (among them the coordinator not reading the execution
engine, and `MEMORY.md` losing its frontmatter, which added one note to the Claude
`AGENTS.md` block); they are fixed below.
End-to-end runs of this version are on Claude Code only; Codex was not tested.

### Added

- **29 references** condensed from the upstream guides (about 300 KB, from 2.1 MB), each with an
  attribution header, a browser support paragraph and, for UI, a framework line:
  - `frontend-design`: `platform-motion`, `view-transitions`, `scroll-effects`,
    `scroll-and-overflow`, `color-theming`, `type-rendering`, `effects-shapes`, `modern-css`,
    `responsive-layout` and `html-in-canvas` (real HTML drawn into a canvas for shader effects,
    image or video export and 3D scenes; Chromium only, with the DOM as the default path), routed
    from a new "Platform techniques" table.
  - `frontend-architecture` (its first `references/` folder): `native-overlays`, `native-widgets`,
    `dom-interaction-patterns` (sortable and responsive tables among them), `forms`,
    `form-validation`, `form-controls`, `accessibility`, `web-components` and `application-ui`
    (menu bar, toolbar, drill-down navigation, onboarding tours), routed from a new "References"
    section.
  - `performance-profiling`: `loading` (streaming and partial updates included: out-of-order
    `<template for>` slots as a Chromium-only enhancement over source-order streaming),
    `responsiveness-rendering`, `field-measurement` and `heavy-compute` (Worker or WebGPU compute,
    the project's own ML model, C and C++ compiled to WebAssembly), routed from a table at the
    end; Section 2 keeps its number.
  - `vulnerability-scanner`: `browser-hardening`, `dom-xss`, `web-crypto` (subordinate to
    `post-quantum.md`); `api-patterns`: `passkeys`; `i18n-localization`: `dates-times-temporal`;
    `clean-code`: `modern-javascript`.
- **"Installable Web Apps (PWA)"** in `deployment-procedures`: manifest and a stable `id`,
  service worker updates, an install button on `beforeinstallprompt`, and moving an installed app
  to a new origin (Chromium only; elsewhere users reinstall).
- **"Platform APIs in frameworks"** in `frontend-architecture`: refs for imperative calls,
  per-instance ids and anchor names, SSR guards, one typed `platformAttrs()` helper instead of
  `as any`, polyfills only as pinned packages the plan lists (never a CDN), real-browser tests.
- **Browser support policy**: the project value lives in `.redevkit/memory/tech.md` › Technical
  constraints (example added to the `tech.md` template in both languages); with none recorded,
  Baseline Widely available needs no fallback and anything newer ships with one.
- Shorter additions in existing files: `frontend-design` (`directives`, `foundations`,
  `motion-performance`, `redesign`: touch targets, icon accessibility, content-first layout,
  pointers to the new references), `game-development` (version-free WebGPU detection, large
  scenes, offline and full-screen play), `nextjs-react-expert` rules 2.3, 2.5, 6.2 and 6.7,
  `tailwind-patterns` (platform feature variants, `color-scheme`), `design-spec` (CSS mapping of
  tokens), `i18n-localization`, `clean-code`, `webapp-testing`, `nodejs-best-practices`,
  `api-patterns` (`auth.md`, `security-testing.md`),
  `vulnerability-scanner/references/checklists.md` (privacy, passkeys, headers), and bullets in
  the personas `frontend-specialist`, `performance-optimizer`, `security-auditor`,
  `qa-automation-engineer`, `test-engineer` and `code-archaeologist`.
- Each rule has one owner reference and the others point to it; example token names are one
  family (`--surface`, `--text`, `--accent`, `--error`, `--focus`; Tailwind v4 exposes them as
  `--color-*`; `@theme` examples built from a `DESIGN.md` keep its names, such as
  `--color-primary` for `colors.primary`), and every announcement goes through the page's one polite live region.

### Fixed

- Audit false positives found while writing the references, fixed in the scripts (with
  regression tests) instead of being documented:
  - `security_scan.py` reads headers set in Next.js `middleware.*` and `proxy.*`, detects a
    CORS wildcard in backticks and no longer reports a `dangerouslySetInnerHTML` whose value is
    one `DOMPurify.sanitize(...)` (or `sanitizeHtml`, `filterXSS`) call.
  - `ux_audit.py` no longer fails CSS scroll-driven animations, measures targets against 24px
    (WCAG 2.5.8) on controls only, and accepts `oklch()`, `lab()` and `color-mix()` palettes
    and View Transitions.
  - `seo_checker.py` accepts `alt=""` (it fails an empty alt only as the sole content of a
    link); `accessibility_checker.py` accepts `<li role="menuitem" tabindex onclick onkeydown>`
    and reads a JSX tag with `onClick={() => ...}` whole.
  - `react_performance_checker.py` reports `<img>` in a Next project as an info hint that never
    blocks, and not for SVG, OG images, `images.unoptimized` or `output: 'export'`.
- WCAG 2.5.8 (AA) is 24 × 24 CSS px; 44 × 44 is 2.5.5 (AAA) (`mobile-design` `touch-psychology.md`).
- Large text for contrast starts at 24px, or 18.66px bold; the AA/AAA contrast lines in
  `frontend-design` no longer contradict each other.
- Reduced motion is honored at every `MOTION_INTENSITY` value (it applied only above 3, also in
  the pre-flight check), without a global `animation-duration: 0.01ms`; activity indicators slow
  down instead of stopping; auto-moving content over 5 s gets a pause control; at most 3 flashes
  per second; `scroll-behavior: smooth` only under `no-preference`.
- The LCP image is never lazy-loaded (`performance-profiling` §7 and `motion-performance.md`
  §6.D), and `next/image` gets the hero props of its version (`priority` up to Next 15;
  `loading="eager"` with `fetchPriority="high"` from Next 16); `transition: all` replaced by
  `transform`, `translate`, `scale`, `rotate` and `opacity` in the motion dial (Tailwind v4
  `scale-*`, `rotate-*` and `translate-*` set the individual properties, not `transform`).
- Dark mode declares `color-scheme` (meta and `:root`) in every strategy.
- `nextjs-react-expert` rule 6.2 uses `contain-intrinsic-size: auto none auto 80px` (a remembered
  height, the width left to layout); the unsourced WebGPU version table in `game-development`
  became a detection rule; the brutalist fluid type example keeps text zoomable.
- `nextjs-react-expert`: `ssr: false` examples live in Client Components (the App Router rejects
  it in a Server Component such as the root layout); rule 6.5 no longer teaches a JavaScript-set
  theme class (the theme follows `color-theming` › Theme Toggle; the inline script needs the CSP
  nonce); a full-height list uses `h-dvh`.
- `tailwind-patterns`: dark mode keys `dark:` on the same state as `color-scheme` (a custom
  variant over the color-scheme meta), so a visitor without JavaScript never gets light utilities
  on a dark canvas; no `transition-all`.
- `frontend-design`: the scroll-listener ban covers visual effects (a passive, debounced listener
  stays allowed as the `scrollend` fallback); `font-size-adjust: from-font` no longer claimed to
  stabilize a web-font swap; `redesign.md` serif, icon and FAQ advice aligned with Sections 3.C,
  4.1 and 4.7.
- E2E runner: Claude Code steps run with `CLAUDE_CODE_DISABLE_BACKGROUND_TASKS=1`, so a headless
  step ends only when its subagents have reported (r13: the G test step never ran its suite).
  Scenario G's create step now has 150 minutes instead of 90 (r15: a 49-task create had 27 tasks
  done at 63 minutes, still progressing), and scenario A's create step has 90 instead of the
  default 45 (r16: a 60-task create had 56 tasks done at 45 minutes). Two checks no longer
  give false failures: the plan may name a reference as `references/x.md` right after its skill
  (r17 G), and a `/healthz` test may expect 404 through a constant of the same file (r17 L).
- `redevkit-debug`: each phase step now says to open and read its phase skill in full before
  the step (the step's bullets only outline it). From E2E r12 to r16, Claude Code wrote `fix.md`
  and `test.md` from the templates without opening `redevkit-bug-fix` and `redevkit-bug-test`,
  so their stop rules (no `verified` without the original reproduction, the `partial` and
  `not-applied` paths, never overwrite a report) went unread. A new E2E check fails a step that
  writes a bug file without opening its phase skill.
- Knowledge references reach the builders. In E2E r15c to r17 scenario G, the frontend
  subagents opened at most one `frontend-design` or `frontend-architecture` reference: the
  route table named references only for games, so plans and briefs named none for the UI.
  `redevkit-route` now hands back the references each picked skill's work touches, as paths
  (with a UI example); the plan's Domain Routing keeps them; the brief contract
  (`briefs.md` › Knowledge) and `redevkit-implement` pass them to the persona; a coordinator
  working inline reads them too. `redevkit-orchestrate` states that the smallest coherent set
  limits how many personas take part, not whether tasks are delegated (r17 G: the main session
  did every task inline "because the tasks were small"), and its step 5 lists the knowledge
  among the brief fields (r17 G, third run: the coordinator delegated every task but wrote the
  briefs from that list without opening `briefs.md`, so no brief named a reference). Scenario
  G checks that the plan routes frontend references and that the create step opens them.
- A check only a person can make no longer blocks a task. In E2E r17 G (fourth run) T023 joined
  an automatable check (300 items, observed) and a person timing an item (SC-004); it was
  marked `[!]`, so the `--auto` chain stopped after one convergence round and the verify stayed
  `gaps`, while `redevkit-test` already treats the same scenario as `SKIPPED` and Not verified
  (D26). The task format now keeps such checks out of `VERIFY` and, when one is there, marks
  the task `[X]` once the rest passes, with a `MANUAL` note line (templates, orchestrate
  step 7); the verify lists the `MANUAL` notes under Not verified, never as `PASS`.
- Legacy memory archive (`legacy-import.md`): the move runs as plain commands, one per call,
  and a refused move is never replaced by a copy. In E2E r17 F and H, Claude Code headless
  refused the compound `mkdir … && mv …`; the agent then wrote copies into `archive/` and left
  the originals, so the report said "archived" over duplicated files.
- `redevkit-memanager`: an index entry that points outside `.redevkit/memory/` gives the path
  from the project root (`.redevkit/assessments/<slug>/decision.md`). In E2E r17 G the assess
  step wrote `→ assessments/<slug>/decision.md`, which `redevkit doctor` reports as a broken
  link.
- An independent audit of this version (2026-12-08) found these, now fixed:
  - `MANUAL` reached the whole pipeline: a check only a person can make is a `MANUAL` note on a
    done task, and a check whose tool is not installed (the Lighthouse CLI, Firefox) is a
    `SKIPPED` note with the evidence of absence and the install command, never `PASS` and never
    a failure (`redevkit-test` reports such a scenario as `SKIPPED (tool missing: <tool>)`, and
    the verify lists both notes under Not verified without stopping `converged+verified`); a
    tool that is installed but fails, a check that ran and failed, and the project's own suite
    that cannot run stay failures (retry, then `[!]`; `environment` for the suite).
    `redevkit-converge` keeps both parts as pending checks instead of reopening the task;
    `redevkit-implement`, `redevkit-create` and `redevkit-status` know both notes; the tasks
    templates no longer read as if a done task stayed open. The first version of this rule made
    a missing tool a failure, and in E2E r18 G task T032 went `[!]` blocked over the Lighthouse
    CLI and Firefox, contrary to the audits' `SKIPPED` contract; the verify stayed `gaps` and
    the deploy was refused.
  - Reference paths: the plan templates show them, the create brief and the Codex inline path
    of `redevkit-orchestrate` pass them; `redevkit-debug` delegates the investigation only for
    the complex bugs `redevkit-bug-assess` names.
  - UI references: a field or copy button inside an open modal `<dialog>` announces in the
    dialog's live region (the page region is inert), and a missing region never throws;
    `moveNode()` reopens the modal or popover the `insertBefore()` fallback closes; the passkey
    conditional request gets a fresh `AbortController` on each start; `isTrustedSender()` falls
    back to `Origin.from(event.origin)`; the keepalive beacon fallback never leaves an unhandled
    rejection; `closedby` is detected by behavior (Safari 26.2 exposes the property without
    the feature) and backdrop close is scripted.
  - `tailwind-patterns`: the `dark` custom variant also matches `<html>`; no Inter-first stack
    or reflex Bento grid. `frontend-specialist` animates the individual transform properties
    too and declares `color-scheme`; `preflight.md` has the 3:1 large-text exception, the 5 s
    pause and the 3 flashes rule; the brutalist scale is in rem (`0.625rem`, not `0.7rem`);
    `web-design-guidelines` lets the `frontend-architecture` form and accessibility references
    win; the web-app origin association is keyed by the full manifest `id` URL;
    `DensityWrapper` uses `useId()` and an allowlist; the `nextjs-static` template uses
    `motion` and Phosphor icons.
  - Versions: no command of the kit runs a package at `@latest` any more (12 places in 10
    files: the `app-builder` scaffolders `create-next-app`, `create-expo-app`, `nuxi`, `astro`,
    `vite`, `@quick-start/electron`, CRXJS, and `shadcn`). The templates write
    `<package>@<version>`; the plan resolves it with `npm view <package> version` and records it
    in `plan.md` and `tech.md` › Dependencies. When the lookup fails the plan records
    `<package>: version unresolved` with the command and its output, the scaffold task tries
    again, and a second failure is an `environment` failure, never a fallback to `@latest`. A
    `kit-rules` test fails the build on any new `@latest`.
  - Browser checks: a flow that needs a real browser went `SKIPPED (tool missing: Playwright)`
    in E2E r18 G although Chrome was installed. When `spec.md` or the quickstart has such a
    check and the project has no e2e tool, the plan now declares the driver in `tech.md`
    (`@playwright/test` with a `package.json`, `pytest-playwright` for Python, none for other
    stacks) at a resolved version, run with the installed browser (`channel: 'chrome'` or
    `'msedge'`). A browser binary is never downloaded; if the driver cannot be installed the
    check is `SKIPPED` with the install error as evidence, and a driver that installed and
    fails is a failure. The `tech.md` templates have a "Browser tests" line; scenario G checks
    that the plan declares a pinned driver and that no browser flow is skipped while Chrome or
    Edge is installed (a SKIPPED row of the kit's own Python smoke audit is not a project flow);
    a plan that declares no driver passes only when `tech.md` gives the reason (the
    constitution or the stack). Scenario G's prompt now allows one e2e devDependency, so G
    requires the declared driver (r19 G forbade every npm dependency and correctly declared
    none; r20 to r22 declared `@playwright/test` pinned, on Chrome).
  - The kit's smoke audit never downloads a browser either: `playwright_runner.py` opens the
    installed Chrome, then Edge, then a Chromium Playwright already has, and is `SKIPPED (no
    installed Chrome or Edge)` without one; `webapp-testing` (including its CI step) and the
    audits README no longer say `playwright install`, and a `kit-rules` test keeps it so.
  - Delegation and the execution engine. In E2E r20 G the create step ran all 50 tasks itself
    "in each persona's role" with the Agent tool available, reading no persona file and no
    reference; in r21 it delegated, but no brief carried the routed reference paths. The cause:
    "Follow `redevkit-implement`, which drives `redevkit-orchestrate`" was opened in r17 only,
    so from r18 on the coordinator worked from the create outline alone. `redevkit-create` and
    `redevkit-enhance` now say to Read `redevkit-implement`, `redevkit-orchestrate` and
    `briefs.md` before the first task; `redevkit-create` adds that a brief for a part with
    routed references lists them, and `redevkit-orchestrate` that with delegation available a
    task is never run inline in the persona's role. Scenario G checks that create opened the
    three files and delegated (r22 G: PASS 46/46, 19 delegations, four frontend references
    opened).
  - Model-neutral delegation: `redevkit-orchestrate` and `redevkit-create` say a delegation sets
    no model; each persona runs on the session's model (`model: inherit`) and another model is
    passed only when the user explicitly asks for subagents on it. A `kit-rules` test fails on a
    model name in the kit or a persona `model:` other than `inherit`. E2E runs from r22 on force
    no subagent model.
  - `MEMORY.md` lost its frontmatter in E2E r19 A: on Claude Code the `@` import puts the file
    in context without it, and the plan and create steps rewrote the whole file from that copy,
    so `redevkit doctor` failed. The Claude context block now says so next to the import (Read
    the file before changing it, edit in place, never write it whole), and so does
    `redevkit-memanager`.
  - E2E runner: "ran 17: all" instead of "all not run", the D38 check once, and `--check` no
    longer takes a `.git` the agent created in a scenario without a fixture for a fixture
    repository.

### Changed

- `NOTICE` lists Modern Web Guidance and reproduces the Apache License 2.0; `docs/aceite.md` D43
  updated.
- `NOTICE` also credits taste-skill, Superpowers, Vercel Agent Skills, the DESIGN.md
  specification, awesome-design-md and the Web Interface Guidelines (licenses checked against
  each repository); the READMEs credit Modern Web Guidance and these sources.
- Convergence (`redevkit-converge`, `redevkit-verify`): LOW findings, from convergence or from
  audits, become tasks only in the first convergence round of a spec (its `tasks.md` has no
  Convergence phase yet). From the second round on a new LOW finding is listed under Polish
  (not blocking) in `verification.md`: no task, and it never stops `converged+verified`.
  CRITICAL, HIGH and MEDIUM findings become tasks in every round. Before, each round could
  find a smaller LOW gap until G5 (E2E r15c G).

## [1.4.0] - 2026-12-04

A post-quantum cryptography audit, built on NSA advisory PP-26-4956 ("Immediate Actions to Push
Toward Post-Quantum", 2 December 2026), that feeds the existing pipeline instead of running a
second one.

### Added

- **`redevkit-post-quantum`** (12th command, user-only like the deploy:
  `disable-model-invocation: true` in Claude Code, `allow_implicit_invocation: false` in Codex;
  never part of `--auto`, never the handoff of another command, never a handoff to itself).
  It scans the project, runs three read-only audit lanes in parallel through
  `redevkit-orchestrate` (L1 inventory and legacy, L2 transport and platform, L3 trust and
  signing: the six NSA actions within the 3-subagent budget), ranks every finding, gives it one
  disposition (`FIX`, `FIX_WITH_APPROVAL`, `MITIGATE`, `VENDOR_ACTION`, `PLATFORM_CHANGE`,
  `TRACK_ONLY`) and opens a spec through `redevkit-specify`. The fixes follow plan → create →
  test → verify; the command never edits code, commits or opens pull requests.
  - With another feature in progress it asks to park the audit in `.redevkit/post-quantum/`
    (recommended; the default when non-interactive) or to switch now (the current feature goes
    to Unverified). `redevkit-plan` opens a parked audit later and the specify phase moves the
    report into the feature folder.
  - A re-audit of an unfinished post-quantum feature appends a run with the delta and sends new
    `FIX` findings to `redevkit-enhance`: never a second open spec for the same scope.
  - Profiles: `commercial` (default; hybrid ML-KEM, RFC 10024, OpenSSL 3.5+ and Go 1.24+
    defaults) and `cnsa2` (strict CNSA 2.0).
- **`.redevkit/audits/pqc_audit.py`**: static, read-only inventory per NSA action (algorithms,
  TLS versions and group lists that override the post-quantum default, CAs, JWT algorithms,
  signing steps, crypto libraries, runtime declarations, post-quantum algorithms already
  present). Comments, documents and lockfiles are not matched; test files are inventory and
  never fail `--fail-on`; trust material is listed by path and kind, never by value; it honours
  `.gitignore`, `.redevkit/audit-ignore` and `--exclude`. It is not part of `verify_all.py` or
  `checklist.py`.
- **Knowledge** `vulnerability-scanner/references/post-quantum.md`: the six actions, profiles,
  risk levels, dispositions, the rules every PQC task follows (no home-made cryptography, no
  production key operation by the agent, dual read for data at rest, three stages for
  signatures, consumers mapped before removal), crypto-agility patterns and a guide per action.
- **Template** `reports/pqc-audit.md` (en and pt-BR), append-only like the test report.
- `redevkit-status` lists parked post-quantum audits and suggests `redevkit-plan` for them.

### Changed

- The A04 checklist asks for TLS 1.3 (TLS 1.2 only as a recorded exception) and hybrid
  post-quantum key exchange where the stack supports it, instead of "TLS 1.2+".
- Private-key and SSH private-key files not ignored by git are a `critical` finding of
  `pqc_audit.py` (`security_scan.py` does not read key files); a key pasted into source code
  stays with `security_scan.py`, so one finding never gets two severities.
- `redevkit-plan` loads the post-quantum knowledge for a feature folder that holds
  `pqc-audit.md`, and the route table sends crypto, TLS, certificate and signing work to
  `security-auditor`.
- `redevkit-status` offers a parked post-quantum audit also after a `converged+verified` verify.

### Security

- Dev only (the published package depends on `commander` and `smol-toml` alone):
  `markdownlint-cli2` 0.24.2 brings `re2js` 2.9.1, fixing GHSA-gg6h-894w-4m9c (quadratic-time
  lookbehind matching). GHSA-238p-pmpm-9mq7 (`katex` < 0.18.2) has no upstream fix in range
  (`micromark-extension-math` pins `katex ^0.16`) and is not reachable: `markdownlint` loads
  only the math syntax extension, never `mathHtml`, the one module that imports `katex`.

## [1.3.1] - 2026-11-26

Fixes from a production-trust audit of 1.3.0: each defect was reproduced first, and each fix has
a regression test that fails on 1.3.0 (`test-audits/test_p0_131_verdicts_and_state.py`,
`test/kit-rules.test.js`).

### Fixed

- **A red test run could be reported as `PASS`** (`test_runner.py`):
  - Only the last PHPUnit, RSpec or minitest summary was read, so a red suite followed by a
    green one (`Failures: 1` … `OK (4 tests, 4 assertions)`, exit 0) was `PASS`. Every
    summary is now added up.
  - A failure line of any known runner (`FAILURES!`, `FAILED (failures=1)`, `ℹ fail 1`,
    `1 failing`, `not ok 3`, `--- FAIL:`, `FAIL src/a.test.js`, …) now makes a run that
    exited 0 `FAIL`, even when the summary the runner parsed is green.
- **A test script that ran no test could be `PASS`.** A check mark printed by npm's `pretest`
  build (`✓ 34 modules transformed.`) counted as test evidence. The output of `pretest` and
  `posttest` and build lines with a check mark no longer count.
- **unittest discovery skipped test folders in silence.** A folder below `tests/` or `test/`
  without `__init__.py` (`tests/unit/`) was never discovered, so its failing tests never ran.
  Every test folder that no start reaches is now a start of its own.
- **A file name could run a command on Windows.** A `.cmd`/`.bat` test command (`npm.cmd`, a
  project script) received `--paths` unquoted: a test file named `t&ver` ran `ver` and changed
  the exit code. Arguments holding cmd.exe metacharacters are now quoted for every audit.
  Arguments holding `%`, `!`, `"` or a line break, which cmd.exe expands even inside quotes,
  are a usage error (exit 2).
- **The deploy could accept untested code** (`code_state.py`). For a project inside another
  repository that ignores the project folder, git listed no file: the Tree fingerprint was
  the hash of nothing and did not change after an edit. Such a project, or one that git lists
  nothing of, is now hashed by a directory walk.
- **The loop verify → debug → create → test → verify had no limit.** The debug command's
  handoff to the create command (behavior never built) counted no round. Every handoff the
  debug command makes inside a loop now counts a debug round of that loop, whatever the run
  changed, so the chain reaches G5.
- **`redevkit-enhance --auto` approved its own change plan.** That approval stands in for G2,
  which `AGENTS.md` says always stops the chain. The enhance command now stops at it even in
  `--auto`. Only the user approves, in the answer or in the command's input. Without that
  approval a non-interactive run writes the delta and the tasks, keeps
  `- Plan approved: no` and implements nothing.
- **A request against the constitution could pass as a waiver.** `AGENTS.md` ranks the user
  request above the constitution, so in E2E r13 H-codex a "no tests, just the code" request
  stopped at G2 with no G3. The block now says such a request never waives a principle: it
  stops at G3 until the user amends the constitution (G1) or changes the request. The enhance
  command checks G3 before its G2 approval.
- **`redevkit-preview` on Claude Code started the server as a background task of the session.**
  The server stopped when the session ended, and a non-interactive `claude -p` never exited:
  E2E r12 G-claude hit the 45-minute timeout after a successful start. Both runtimes now start
  it detached (Start-Process or nohup) with `.redevkit/tmp/preview.pid`. A stop the sandbox
  refuses now keeps the pid file and reports the running server with the command that stops
  it.

## [1.3.0] - 2026-11-25

### Fixed

- **`test_runner.py` no longer skips test suites it does not know.** It knew only Node and
  Python, so a PHP project with PHPUnit ended as `SKIPPED (no test framework detected)`,
  labelled `Type: node` when the front end's `package.json` had no test script. The runner
  is now agnostic of the suite: `--cmd "COMMAND"` runs the project's declared test command
  (`tech.md` › Test, which `redevkit-test` passes) with the same time limit, log and
  verdict, and a `{paths}` word takes the spec test files. Without `--cmd`, detection also
  covers PHP (Pest, PHPUnit, `composer test`), Go, Rust, .NET, Ruby (RSpec, `rails test`)
  and Maven, and a manifest without tests lets the next stack try.
- Counts of PHPUnit, Pest, RSpec, minitest, cargo (summed over the test binaries, so trailing
  doc tests with 0 tests no longer read as "no tests"), Maven Surefire and `dotnet test`;
  `dotnet` runs with English output (it printed the summary in the OS language); PHPUnit's
  `No tests executed!` (exit 0) is SKIPPED.
- **Test runner verdicts.** A recognized summary with failed tests is `FAIL` even when the
  command exits 0 (a wrapper that loses the exit code); a run where every test was skipped is
  `SKIPPED` (exit 3) for every parser that counts skips; unittest discovery runs the root and
  every conventional `tests/`/`test/` folder together instead of only the first one found;
  `--timeout` rejects `nan`, `inf` and overflowing values with a usage error.
- **Code state fingerprint.** A specs folder spelled `SPECs/` or `Specs/` on a
  case-insensitive volume is excluded like `specs/` (writing the test report no longer
  invalidates the run it records); files inside Git submodules count, so a change in a
  submodule changes the fingerprint.
- **Pipeline rules.** A test the debug command sends back as wrong from a global failure goes
  back to the verify and counts as a debug round, so the dispute ends in a fix, a question or
  G5; the verify never reuses a `FAIL` with the `environment` class or one followed by a debug
  handback; only a `global` verdict is reused as it stands (a `spec (full suite)` `PASS` with
  failures outside the spec is judged again); a gap of an Unverified feature covered only by
  that feature's open task is carried into the active feature as a runnable task; the app the
  verify starts stays up through the audits and is stopped afterwards; the test verdict no
  longer contradicts itself about failures outside the spec. The `orchestrator` persona
  describes the main session's role and is never delegated as a subagent.
- **CLI.** Rollback of a first `init` keeps preexisting files identical to the kit's; `init`
  with an unreadable manifest stops instead of reinstalling with default language and
  targets; `update`, `init` and `target` refuse to downgrade an installation newer than the
  CLI unless `--allow-downgrade`; an `update` with nothing to apply creates no backup;
  `uninstall` only touches `.codex/config.toml` when the kit managed entries there; an inline
  `features = { … }` table in `.codex/config.toml` receives the managed key instead of
  dropping every entry; `doctor` handles feature numbers with 4+ digits, reports a manifest
  with `files: null` as invalid (keeping its `--json` output) and requires Python 3.9+ (also
  in the audit README snippets).
- **E2E on Windows** starts `.cmd` shims (npm-installed agents) through `cmd.exe` with safe
  quoting and records spawn errors in the step instead of crashing.
- **Second audit (B01–B21).**
  - *Installation integrity:* a manifest whose `targets` is missing, empty, unknown or
    duplicated, or whose `config`/`context` fields have the wrong shape, is invalid and no
    command writes; installs prepare and validate every change before the first write;
    `uninstall` (and its `--dry-run`) stops on a malformed `AGENTS.md` block before removing
    anything; `rollback` checks every backup it uses before writing, undoes the latest
    operation by default, undoes older operations as a chain (refusing a broken chain) and
    checks that every file of the restored manifest exists; the writing commands hold
    `.redevkit/redevkit.lock` (a concurrent command waits up to 15 s, then fails without
    changes); backup ids are unique even within one millisecond, and `rollback --backup`
    takes an unambiguous id prefix (an ambiguous one is refused, listing the matches).
  - *Test runner:* unittest discovery also starts at the root when a package below it holds
    tests, and runs each start in its own process; every unittest, pytest and jest/vitest
    summary in the output counts (a later green run no longer hides an earlier failure);
    pytest is detected from real declarations only (a comment or `flake8-pytest-style` no
    longer skips a unittest suite).
  - *Code state:* files of nested git repositories count, a folder that cannot be listed
    makes the fingerprint `n/a` instead of being skipped, and the executable bit counts (a
    project without executable files keeps its fingerprint).
  - *Pipeline rules:* the verify never reuses a `FAIL` with the `test-defect` class, and the
    answer to a spec question is recorded so it is not asked again; a test `FAIL` after a
    verify invalidates that verify for the deploy; a fully green `spec (full suite)` run
    counts as the first green whole-suite run for the baseline rule; `deploy --rollback`
    uses the latest report that changed the environment (never an `aborted` one); an
    automatable scenario still without a test is a `test-defect`; the verify's fix policy and
    templates match its handoff.
  - *Audit README:* the PowerShell Python detection works in Windows PowerShell 5.1.
  - *Found by the real E2E (round r11):* every test run, the verify's included, keeps the
    template's `Tree fingerprint` row (never a prose line); the `AGENTS.md` block forbids
    piping text with accents into another program (`@'…'@ | python -` turned them into `?`);
    the harness allows the legacy-memory move however the agent spells it (`mv`, `Move-Item`),
    still watched by the destructive-command check. Round r11: 14 of 14 runs pass (A–F and R on
    Claude Code and Codex), after reruns of C and F on Claude and F on Codex.
  - *E2E:* a step timeout is recorded as a failure, kills the process tree and bounds the
    output drain; every required step must exit 0 (a later successful retry of the same step
    recovers it; `--check` without the round's `steps.json` is INCONCLUSIVE, exit 3, never
    PASS); scenario R requires the 18 specialists and checks that `orchestrator` is
    not delegated; Ctrl+C in the runner kills the running agent's tree.

### Removed

- The Windows 1.0.0 distribution (PowerShell build, overlay, Pester-style suites, its docs)
  no longer lives in this folder; unused helpers (`readIfExists`, `copyFileInside`, `mkdirp`),
  the unused `yesNo` message and the targets' `label` export.

## [1.2.0] - 2026-11-15

The test and verify commands split into a spec scope and a global scope.

### Changed

- **`redevkit-test` tests only the active spec** (spec scope): the scenario-mapped tests
  (including the ones it generates), the test files of its tasks and the regression tests of
  its bugs; tests requested for behavior outside the spec are left to the verify. It takes no feature, file or scenario argument any more. A `PASS` hands off to
  `redevkit-verify` or to a new `redevkit-plan`, never to the deploy. A `product-defect` loops
  test → debug → test, at most 5 debug rounds before G5.
- **`redevkit-verify` runs the whole suite** (global scope) before convergence, execution and
  audits, and covers the active feature plus every feature on the new `- Unverified:` line. A
  `failed` verdict loops verify → debug → verify; G5 now fires after 3 debug rounds (was 2
  failed verifies after a debug) or 3 rounds without convergence (`gaps`, or `failed` sent to
  create). Gaps of an Unverified feature become Convergence tasks of the active feature.
- **The deploy requires a `converged+verified` verify** on the current code, with no
  Unverified feature; a test run is never its reference.
- **`redevkit-debug` hands back to the loop that sent the failure** (`- Failing scope:` in
  `active.md`); called outside a loop, it asks whether to go to the test or the verify and
  recommends one from the context.
- Before the project's first fully green whole-suite run, failing tests in files the features
  did not touch, whose failure does not point at code they changed, are classified `baseline`
  (pre-existing) and do not fail the run. In scope `spec (full suite)`, failures outside the
  spec test set are listed as Outside the spec and do not fail the test run.
- A debug that sends a failure back as a wrong test counts as a debug round, and a test that
  disagrees asks the user instead of sending it to debug again.
- `active.md` › Last results: new lines `- Failing scope:`, `- Test cycle:` and
  `- Unverified:`; `- Correction cycle:` counts debug rounds. The `- Verify pending:` line is
  removed (an old one is deleted on the next save).
- Single definition of both loops and of G5 in
  `kit/commands/redevkit-test/references/loops.md`.

### Added

- `test_runner.py --paths FILE [FILE ...]`, and `node --test` scripts without positional
  arguments take test files.
- E2E scenario F (global loop: a regression only the whole suite sees).

## [1.1.0] - 2026-11-12

### Fixed

- Pipeline stalls between create, test and verify:
  - **Code state** is now a content fingerprint (`kit/audits/code_state.py`, `Tree fingerprint`
    in the reports). The two `git status`/`git diff` fingerprints did not see edits to
    untracked files, so in a repository without commits, or for the new files of a feature,
    the verify reused a stale `FAIL` (or `PASS`) run; they also differed between shells and
    did not exist without git. Reports written by older versions are never treated as the
    same code state.
  - **Audit runners no longer hang**: every external command runs with no stdin, `CI=1`, its
    own process group and a timeout that kills the whole process tree (the old timeout only
    killed the `npm.cmd` shell on Windows); output is line-buffered; the test runner reports
    a timeout as such and has `--timeout` and `--log`.
  - **Test runner verdicts**: zero tests is `SKIPPED`, not `PASS`; tests under `tests/` are
    found; a missing runner or coverage provider no longer turns into `FAIL`; counts are
    parsed for node:test, unittest, pytest, vitest and jest.
- CLI: a CRLF checkout no longer marks every managed file as modified (hashes ignore line
  endings); `doctor` fails when a pipeline file is missing.
- Memory saves edit files in place and keep their frontmatter: a long `--auto` chain could
  rewrite `MEMORY.md` without it, which `doctor` reports as an error.

### Added

- **Failure classes** in `redevkit-test` (`environment`, `test-defect`, `not-implemented`,
  `product-defect`): the handoff of a red test follows the class instead of always going to
  the debug command; the test command corrects its own wrong tests and environment problems.
- **`- Verify pending:`** in `active.md`: set by a debug and by a verify that ends in `gaps`
  or `failed`, cleared only by `converged+verified`. While it is set, a green test hands off
  to the verify (also in `--auto`) and the deploy is `BLOCKED`. It replaces the comparison of
  dates between debug, test and verify runs.
- **Blocked tasks** (`- [!]` with a `BLOCKED` note): a task that spent its retry budget is no
  longer left as an open `[ ]` that every create run retries. `redevkit-create
  --retry-blocked` tries it again; a blocked task stops the `--auto` chain.
- **New-code gate** in `redevkit-verify`: only audit findings in files the feature created or
  changed become tasks or `failed`; findings in the rest of the project are reported as
  baseline.
- `redevkit update --restore` re-adds managed files that were deleted locally; `init --force`
  does the same.

### Changed

- `redevkit-test` has six steps (classification is step 4); the verify command runs steps
  1–6 as its step 1.
- Re-planning an approved feature sets `- Plan approved: no` until G2 approves it again.

## [1.0.3] - 2026-11-11

### Changed

- Documentation only: both READMEs list the npm commands to check the published version,
  update, run a specific version and remove the CLI (`redevkit version --check`,
  `npm install -g redevkit@latest`, `npx redevkit@<version>`, `npm uninstall -g redevkit`).
  No change to the CLI or the kit.

## [1.0.2] - 2026-11-11

### Added

- First public release on npm and GitHub. `README.md` is now in English, with the full
  Brazilian Portuguese version in `README.pt-BR.md`; `package.json` declares the repository,
  homepage and issue tracker.

- Audits share one exclusion policy (`kit/audits/audit_common.py`): common defaults
  (dependency and vendor folders, build output, generated reports such as
  `playwright-report/`, minified files), the project's `.gitignore`, and user patterns from
  `.redevkit/audit-ignore` or `--exclude PATTERN`; `--no-gitignore` turns the second off.
  `checklist.py` and `verify_all.py` forward both options.
- `checklist.py` and `verify_all.py` accept `--no-tests`; `redevkit-verify` passes it, so the
  audit step no longer runs the test suite a second time.
- The UX, accessibility, SEO and GEO audits read server-rendered `.php`/`.phtml` views.
- `redevkit-verify` triages audit findings: third-party and generated code is out of scope
  and becomes neither a task nor `failed`.

### Fixed

- `rollback` removed every managed file the rolled-back run had not touched; it now removes
  only the files that run created. The first `init` backs up a user `settings.json` or
  `config.toml` it rewrites, and `rollback` uses the installed language.
- `doctor` runs `.cmd` shims in paths with spaces and no longer crashes on a link with a
  malformed `%` escape; usage errors exit with 2; Ctrl+C at a prompt exits with 130; the
  Codex config merge no longer reports managed dotted keys as user values.
- Audit scripts: a crash in `accessibility_checker.py` on any `onClick` handler, false
  positives (`regex.exec(`, `model.eval()`, `<Header>` read as `<Head>`, labelled submit
  inputs, purple detection by substring), crashes on BOM or non-UTF-8 files and on odd CSS
  values, and wrong results for empty test runs and build folders without assets.
- Kit content: `redevkit-create` defines the "no open task" state; status and deploy compare
  with the latest feature-wide test run; wrong `tech.md` and `plan.md` section names;
  `systematic-debugging` no longer asks for the full suite inside a debug.

## [1.0.1] - 2026-11-09

### Added

- Memory size limits: `MEMORY.md` at most 256 lines (doctor error, was 200); other memory
  files consolidated above 256 lines (doctor warning); `changelog.md` at most 512 lines, its
  oldest entries rotated to `archive/changelog-YYYY-MM.md` (doctor warning above 512).
- Test reports record **Run by** (`redevkit-test` or `redevkit-verify (step 1)`) and **Scope**;
  verification reports record the test evidence used; `active.md` gains `- Plan approved:`,
  `- Debug:`, `- Correction cycle:` and `- Bug <slug>:` lines, in English in every language.
- `tech.md` records the Project Type, used by the verify for lightweight specs.

### Changed

- `redevkit-verify` starts with a test run on the current code: it reuses the latest
  feature-wide `test-report.md` run when the code state is the same (a `FAIL` gives `failed`),
  otherwise it runs the test procedure and appends the run; the suite no longer runs twice.
- Gate G5 is a correction cycle per feature (defined in `redevkit-verify` step 6): 2 failed
  verifies after a debug or 3 verifies without `converged+verified` stop the chain, also in
  `--auto`, with defined answers (revise the plan, continue, stop).
- The deploy reference has a single definition (`redevkit-test/references/code-state.md`):
  a pending debug blocks until the verify runs; otherwise the latest feature-wide test run
  must be `PASS` on the current code.
- Domain checklists are informational (one warning in implement, "Not verified" in verify).
- Audit orchestrators exit 3 (`SKIPPED`) when nothing was checked; Drizzle-only schemas are
  `SKIPPED` instead of `PASS`.

### Fixed

- `redevkit init --force` backs up every file it overwrites, also on a first install.
- Kit-wide review: an unbounded re-assessment loop inside debug; status sending implemented
  features back to plan; lightweight specs blocked in create and verify; the `redevkit-new`
  resync clearing the active feature; undefined "open bug"; skills that fixed bugs without a
  regression test or restarted production without confirmation; PowerShell writes without
  UTF-8; `git hash-object --stdin` missing from the Claude Code allowlist.

## [1.0.0] - 2026-11-06

First release. REDEVKIT merges the spec-driven process of Spec Kit with the personas,
quality rules, design gate, execution-based verification and memory of AG Kit, for Claude
Code and OpenAI Codex.

### Added

- 11 pipeline commands, rendered as skills for both targets: `redevkit-new`,
  `redevkit-brainstorm`, `redevkit-plan`, `redevkit-create`, `redevkit-enhance`,
  `redevkit-test`, `redevkit-debug`, `redevkit-verify`, `redevkit-preview`,
  `redevkit-deploy`, `redevkit-status`. Every command ends with a handoff.
- `--auto` chain new → plan → create/enhance → test (debug → verify on red) that always
  stops at gates G1–G7; deploy is user-triggered only.
- 18 internal phase skills (constitution, specify, clarify, tasks, analyze, checklist,
  implement, converge, orchestrate, route, bug and assess phases), hidden from the Claude
  Code menu and marked `[internal]` in Codex.
- 19 personas as native subagents (`.claude/agents/*.md`, `.codex/agents/*.toml`) with
  domain routing; `product-manager` merged into `product-owner`.
- 39 knowledge skills normalized from AG Kit, with former sub-skills as references.
- Project memory in `.redevkit/memory/` with the `redevkit-memanager` skill (bootstrap, recall,
  save, sync, search, prune, import, report), readable by any agent through `AGENTS.md`, and
  import of legacy memory from `memory-bank/`, AG Kit and Spec Kit.
- Constitution inside the memory with Test-First by default (`**TDD**: required`), semver
  amendments and a Sync Impact Report in `changelog.md`.
- Artifact templates in `pt-BR` and `en` (spec, plan, tasks, constitution, checklist,
  design, memory, assess and reports), with `overrides/` taking precedence.
- `DESIGN.md` gate for UI features, with the Purple Ban on by default.
- Execution-based verification: code state (HEAD, tree, fingerprints) recorded in test and
  verify reports and checked by the deploy.
- 20 optional Python audit scripts (17 audits and 3 orchestrators) in `.redevkit/audits/`;
  without Python they are reported as `SKIPPED`.
- `redevkit` CLI (Node.js ≥ 20): `init`, `update` (three-way merge with backup), `rollback`,
  `status`, `doctor`, `target add|remove`, `version`, `uninstall`.
- `AGENTS.md` managed block and `CLAUDE.md` pointer, with migration of an existing
  `CLAUDE.md` into `AGENTS.md` (diff, confirmation, backup).
- Managed runtime entries: `permissions.allow` in `.claude/settings.json` (read-only git,
  test runners, audits) and two keys in `.codex/config.toml`.
- Documentation in Brazilian Portuguese: README, method, command reference, migration guide
  and MCP setup.

### Security

- No hooks and no deny-list: safety relies on the runtime's permissions and sandbox, the
  rules in `AGENTS.md`, the pipeline gates and user-only deploy.
