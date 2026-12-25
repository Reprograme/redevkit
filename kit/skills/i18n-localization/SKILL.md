---
name: i18n-localization
description: Internationalization - translation keys, locale files, plurals, Intl formats, RTL. Use when adding or auditing i18n.
---

# i18n & Localization

> Internationalization (i18n) and Localization (L10n) best practices.

---

## 1. Core Concepts

| Term | Meaning |
|------|---------|
| **i18n** | Internationalization - making app translatable |
| **L10n** | Localization - actual translations |
| **Locale** | Language + Region (en-US, tr-TR) |
| **RTL** | Right-to-left languages (Arabic, Hebrew) |

---

## 2. When to Use i18n

| Project Type | i18n Needed? |
|--------------|--------------|
| Public web app | ✅ Yes |
| SaaS product | ✅ Yes |
| Internal tool | ⚠️ Maybe |
| Single-region app | ⚠️ Consider future |
| Personal project | ❌ Optional |

---

## 3. Implementation Patterns

### React (react-i18next)

```tsx
import { useTranslation } from 'react-i18next';

function Welcome() {
  const { t } = useTranslation();
  return <h1>{t('welcome.title')}</h1>;
}
```

### Next.js (next-intl)

```tsx
import { useTranslations } from 'next-intl';

export default function Page() {
  const t = useTranslations('Home');
  return <h1>{t('title')}</h1>;
}
```

### Python (gettext)

```python
from gettext import gettext as _

print(_("Welcome to our app"))
```

---

## 4. File Structure

```text
locales/
├── en/
│   ├── common.json
│   ├── auth.json
│   └── errors.json
├── tr/
│   ├── common.json
│   ├── auth.json
│   └── errors.json
└── ar/          # RTL
    └── ...
```

---

## 5. Best Practices

### DO ✅

- Use translation keys, not raw text (exception: in gettext the source text is the key, the `msgid`)
- Namespace translations by feature
- Support pluralization
- Handle date/number formats per locale
- Pick the date type by meaning (instant, zoned event, calendar date) and name time zones by IANA id: [dates-times-temporal](references/dates-times-temporal.md)
- Let Enter confirm IME composition: custom Enter-to-submit handlers follow `{{SKILLDIR:frontend-architecture}}/references/forms.md` › Enter to submit with an IME
- Plan for RTL from the start
- Use ICU message format for complex strings

### DON'T ❌

- Hardcode strings in components
- Concatenate translated strings
- Build ISO date strings by hand or store calendar dates as `Date`
- Split names into first and last, or restrict names and addresses to Latin letters
- Assume text length (German is 30% longer)
- Forget about RTL layout
- Mix languages in same file

---

## 6. Common Issues

| Issue | Solution |
|-------|----------|
| Missing translation | Fallback to default language |
| Hardcoded strings | Use a linter or the i18n audit below |
| Date format | Use Intl.DateTimeFormat |
| Time zones, DST, durations, non-Gregorian calendars | [dates-times-temporal](references/dates-times-temporal.md) (`Temporal` per the browser policy, else `Date` + `Intl`) |
| Number format | Use Intl.NumberFormat |
| Pluralization | Use ICU message format |

---

## 7. RTL Support

```css
/* CSS Logical Properties */
.container {
  margin-inline-start: 1rem;  /* Not margin-left */
  padding-inline-end: 1rem;   /* Not padding-right */
}

/* Only icons that point somewhere: back, forward, progress */
.icon-directional:dir(rtl) {
  scale: -1 1;
}
```

Never mirror clocks, checkmarks, logos or icons with text.

---

## 8. Checklist

Before shipping:

- [ ] All user-facing strings go through the translation function (a key, or the `msgid` in gettext)
- [ ] Locale files exist for all supported languages
- [ ] Date/number formatting uses Intl API
- [ ] RTL layout tested (if applicable)
- [ ] Fallback language configured
- [ ] No hardcoded strings in components

## Audit

| Audit | Purpose |
| --- | --- |
| `i18n_checker.py` | Locale completeness and likely hardcoded user-facing strings |

In the verify command's audit step (not during implementation, unless the task's VERIFY names it), when its orchestrator did not already run it, run `.redevkit/audits/i18n_checker.py <project_path>` with the Python interpreter detected per
`.redevkit/audits/README.md`. If no Python is available, the audit is `SKIPPED (no Python)`:
say so and fall back to the project's own commands (i18n lint rules, missing-key reports of
the i18n library, the test suite). Never report a skipped audit as PASS.
