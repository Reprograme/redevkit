---
name: webapp-testing
description: End-to-end web testing with Playwright - route discovery, critical flows, visual and API checks; use for e2e tests.
---

# Web App Testing

> Discover and test everything that matters. Leave no critical route untested.
> Unit and integration patterns are in `{{SKILL:testing-patterns}}`.

## 1. Where Results Go

E2E runs are part of `{{CMD:redevkit-test}}`: the run (commands, results, covered acceptance
scenarios, commit and tree state) is appended to `specs/NNN-name/test-report.md`. Attach paths
to traces and screenshots instead of pasting them. Never report a flow as passing without an
observed run.

## 2. Smoke Audit Script

This is an audit, not a test of the suite: `verify_all.py` already runs it in the verify
command's audit step, and `{{SKILL:lint-and-validate}}` › When Checks Run says when it may run
alone. To run it, `.redevkit/audits/playwright_runner.py <url>` with the Python interpreter
detected per `.redevkit/audits/README.md`:

| Option | Purpose |
| --- | --- |
| (none) | Load the page; report status, title, console errors, accessibility checks (an image without `alt`, an unnamed button or link, an unlabeled input fails; when the project's `package.json` declares axe-core and it is installed, its results are listed as warnings, which never fail the page: report them), timing and element counts |
| `--screenshot` | Also save a screenshot |
| `--a11y` | Only the accessibility checks: skips timing and element counts |

- Requires the Python package (`pip install playwright==<version>`, with `<version>` from
  `pip index versions playwright`, recorded in `.redevkit/memory/tech.md` › Dependencies);
  the page opens in the installed Chrome or Edge, never a downloaded browser (a Chromium
  that Playwright already has is the last fallback).
- No Python, no Playwright or no browser: record `SKIPPED (no Python)`, `SKIPPED (Playwright
  is not installed for this Python)` or `SKIPPED (no installed Chrome or Edge, and no
  Chromium that Playwright already has)` and use the project's own e2e command
  (`npx --no-install playwright test`, Cypress...).
- A URL that answers with something other than HTML (an API's JSON or text) is
  `SKIPPED (the URL did not return an HTML page (content-type: <type>))`: there is no page to
  check, so it is neither a pass nor a failure.
- The app must be running; `{{CMD:redevkit-preview}}` starts it.
- A project whose `tech.md` declares a browser driver (`@playwright/test`, `pytest-playwright`)
  uses it with the browser already installed (`channel: 'chrome'` or `'msedge'`), never a
  downloaded one. Without a driver, a flow that needs one is `SKIPPED (tool missing:
  Playwright)` with the install command in the note.

## 3. Deep Audit Approach

### Discovery first

| Target | How to find |
| --- | --- |
| Routes | Scan `app/`, `pages/`, router files |
| API endpoints | Search for HTTP method handlers |
| Components | Find component directories |
| Features | Read `spec.md` acceptance scenarios |

### Systematic testing

1. **Map:** list all routes and APIs.
2. **Scan:** verify they respond.
3. **Test:** cover the critical paths, scenario by scenario.

## 4. Testing Pyramid for Web

```text
        /\          E2E (few)
       /  \         critical user flows
      /----\
     /      \       Integration (some)
    /--------\      API, data flow
   /          \
  /------------\    Component (many)
                    individual UI pieces
```

## 5. E2E Test Principles

| Priority | Tests |
| --- | --- |
| 1 | Happy-path user flows |
| 2 | Authentication flows |
| 3 | Critical business actions |
| 4 | Error handling |

| Practice | Why |
| --- | --- |
| Role/label locators or `data-testid` | Stable selectors |
| Web-first assertions (auto-wait) | No flaky fixed sleeps |
| Clean state per test | Independent tests |
| Avoid implementation details | Test user behavior |
| Keyboard-only pass on critical flows (Tab, Shift+Tab, Enter, Space, Esc) | Automated checks miss operability and obscured focus |
| Treat an a11y audit (axe, Lighthouse) as a floor | A perfect score is not WCAG conformance: `{{SKILLDIR:frontend-architecture}}/references/accessibility.md` |
| Newer platform features tested on both paths (native and fallback) | Engines without the feature get the fallback; DOM emulations lack many of these APIs, so run in a real browser. To reach the fallback of a JavaScript API in Chrome or Edge, delete the API with `page.addInitScript` |
| Form errors asserted after interaction: none on load or Tab-through; shown, `aria-invalid="true"` and described after edit plus blur or a failed submit; cleared on fix | `:user-invalid` timing is the contract; check it in a real browser |

## 6. Playwright Principles

| Concept | Use |
| --- | --- |
| Page Object Model | Encapsulate page logic |
| Fixtures | Reusable test setup |
| Assertions | Built-in auto-wait |
| Trace Viewer | Debug failures |

| Setting | Recommendation |
| --- | --- |
| Retries | 2 on CI, 0 locally |
| Trace | `on-first-retry` |
| Screenshots | `only-on-failure` |
| Video | `retain-on-failure` |

A test that only passes on retry is flaky: record it in the report, do not count it as green.
`test_runner.py` sets `CI=1`, so those retries are on: it prints `FLAKY: N test(s) ...` (JSON `tests_flaky`).

## 7. Visual Testing

| Scenario | Value |
| --- | --- |
| Design system | High |
| Marketing pages | High |
| Component library | Medium |
| Dynamic content | Lower |

Strategy: baseline screenshots, compare on change, review the diffs, update baselines only
for intentional changes. Check results against `DESIGN.md`.

## 8. API Testing Principles

| Area | Tests |
| --- | --- |
| Status codes | 200, 400 (malformed), 401/403, 404, 422 (invalid data), 500; the contract's codes win |
| Response shape | Matches schema or contract (`specs/NNN-name/contracts/`) |
| Error messages | User-friendly, no internals |
| Edge cases | Empty, large, special characters |

## 9. Test Organization

```text
tests/
├── e2e/           # full user flows
├── integration/   # API, data
├── component/     # UI units
└── fixtures/      # shared data
```

| Pattern | Example |
| --- | --- |
| Feature-based | `login.spec.ts` |
| Descriptive | `user-can-checkout.spec.ts` |

## 10. CI Integration

1. Install dependencies.
2. Use the browser the CI image already has (`channel: 'chrome'`), never `playwright install`.
3. Run tests.
4. Upload artifacts (traces, screenshots).

| Strategy | Use |
| --- | --- |
| Per file | Playwright default |
| Sharding | Large suites |
| Projects | Chrome and Edge (both Chromium). Firefox and WebKit only when the CI image already ships Playwright's own builds, otherwise `SKIPPED` |

## 11. Anti-Patterns

| ❌ Don't | ✅ Do |
| --- | --- |
| Test implementation | Test behavior |
| Hard-coded waits | Auto-waiting assertions |
| Skip cleanup | Isolate tests |
| Ignore flaky tests | Fix the root cause |

> **Remember:** E2E tests are expensive. Use them for critical paths only.
