---
name: deployment-procedures
description: Safe deployment - pre-checks, rollout, verification, rollback. Use when planning a deploy.
---

# Deployment Procedures

> Deployment principles and decision-making for safe production releases.
> **Learn to THINK, not memorize scripts.**

---

## ⚠️ How to Use This Skill

This skill teaches **deployment principles**, not bash scripts to copy.

- Every deployment is unique
- Understand the WHY behind each step
- Adapt procedures to your platform

### In REDEVKIT

- Deploys run only when the user invokes `{{CMD:redevkit-deploy}}` (gate G6). Never deploy on
  your own initiative.
- Precondition: verified evidence on the current code, as `{{CMD:redevkit-deploy}}` ›
  Preconditions defines (the latest `{{CMD:redevkit-verify}}` run is `converged+verified` with
  the current Tree fingerprint); a test run alone is never enough.
- Production needs explicit user confirmation; write the deploy and rollback plan first.
- Record the run in `.redevkit/deploys/YYYY-MM-DD-<environment>.md`, including the post-deploy
  smoke test and its observed result.
- Server setup and operations: `{{SKILL:server-management}}`.

---

## 1. Platform Selection

### Decision Tree

```text
What are you deploying?
│
├── Static site / JAMstack
│   └── Vercel, Netlify, Cloudflare Pages
│
├── Simple web app
│   ├── Managed → Railway, Render, Fly.io
│   └── Control → VPS + PM2/Docker
│
├── Microservices
│   └── Container orchestration
│
└── Serverless
    └── Edge functions, Lambda
```

### Each Platform Has Different Procedures

| Platform | Deployment Method |
|----------|------------------|
| **Vercel/Netlify** | Git push, auto-deploy |
| **Railway/Render** | Git push or CLI |
| **VPS + PM2** | SSH + manual steps |
| **Docker** | Image push + orchestration |
| **Kubernetes** | kubectl apply |

---

## 2. Pre-Deployment Principles

### The 4 Verification Categories

| Category | What to Check |
|----------|--------------|
| **Code Quality** | Tests passing, linting clean, reviewed |
| **Build** | Production build works, no warnings |
| **Environment** | Env vars set, secrets current |
| **Safety** | Backup done, rollback plan ready |

### Pre-Deployment Checklist

- [ ] All tests passing
- [ ] Code reviewed and approved
- [ ] Production build successful
- [ ] Environment variables verified
- [ ] Database migrations ready (if any)
- [ ] Rollback plan documented
- [ ] Team notified
- [ ] Monitoring ready

---

## 3. Deployment Workflow Principles

### The 5-Phase Process

```text
1. PREPARE
   └── Verify code, build, env vars

2. BACKUP
   └── Save current state before changing

3. DEPLOY
   └── Execute with monitoring open

4. VERIFY
   └── Health check, logs, key flows

5. CONFIRM or ROLLBACK
   └── All good? Confirm. Issues? Rollback.
```

### Phase Principles

| Phase | Principle |
|-------|-----------|
| **Prepare** | Never deploy untested code |
| **Backup** | Can't rollback without backup |
| **Deploy** | Watch it happen, don't walk away |
| **Verify** | Trust but verify |
| **Confirm** | Have rollback trigger ready |

---

## 4. Post-Deployment Verification

### What to Verify

| Check | Why |
|-------|-----|
| **Health endpoint** | Service is running |
| **Error logs** | No new errors |
| **Key user flows** | Critical features work |
| **Performance** | Response times acceptable |

### Verification Window

- **First 5 minutes**: Active monitoring
- **15 minutes**: Confirm stable
- **1 hour**: Final verification
- **Next day**: Review metrics

---

## 5. Rollback Principles

### When to Rollback

| Symptom | Action |
|---------|--------|
| Service down after this deploy | Propose rollback now (exact command), run it once the user confirms (no recent deploy: section 7) |
| Critical errors | Propose rollback |
| Performance >50% degraded | Consider proposing a rollback |
| Minor issues | Fix forward if quick |

A rollback or restart in production is a G4 action: present the exact command and its
effect, and run it only after the user confirms in the same turn. `git revert` creates a
commit, so it also needs the user's consent.

### Rollback Strategy by Platform

| Platform | Rollback Method |
|----------|----------------|
| **Vercel** | Instant Rollback to a previous production deployment, no rebuild (Hobby plan: only the last one). New pushes stop going live until a deployment is promoted |
| **Netlify** | Publish a previous deploy, no rebuild. With auto publishing on, the next production deploy replaces it: lock it first |
| **Railway/Render** | Rollback in dashboard |
| **VPS + PM2** | Restore backup, restart |
| **Docker** | Previous image tag |
| **K8s** | kubectl rollout undo |

### Rollback Principles

1. **Restore service first, debug later**: propose the rollback early; run it on confirmation
2. **Don't compound errors**: One rollback, not multiple changes
3. **Communicate**: Tell team what happened
4. **Post-mortem**: Understand why after stable

---

## 6. Zero-Downtime Deployment

### Strategies

| Strategy | How It Works |
|----------|--------------|
| **Rolling** | Replace instances one by one |
| **Blue-Green** | Switch traffic between environments |
| **Canary** | Gradual traffic shift |

### Selection Principles

| Scenario | Strategy |
|----------|----------|
| Standard release | Rolling |
| High-risk change | Blue-green (easy rollback) |
| Need validation | Canary (test with real traffic) |

---

## 7. Emergency Procedures

### Service Down Priority

1. **Assess**: What's the symptom, and did it start right after a deploy?
2. **After a deploy**: propose the rollback first (section 5)
3. **No recent deploy**: propose a restart with the exact command; run it after the user
   confirms (G4)
4. **Investigate**: after the service is stable, or at once if step 2 or 3 did not restore it

### Investigation Order

| Check | Common Issues |
|-------|--------------|
| **Logs** | Errors, exceptions |
| **Resources** | Disk full, memory |
| **Network** | DNS, firewall |
| **Dependencies** | Database, APIs |

---

## 8. Anti-Patterns

| ❌ Don't | ✅ Do |
|----------|-------|
| Deploy on Friday | Deploy early in week |
| Rush deployment | Follow the process |
| Skip staging | Always test first |
| Deploy without backup | Backup before deploy |
| Walk away after deploy | Monitor for 15+ min |
| Multiple changes at once | One change at a time |

---

## 9. Decision Checklist

Before deploying:

- [ ] **Platform-appropriate procedure?**
- [ ] **Backup strategy ready?**
- [ ] **Rollback plan documented?**
- [ ] **Monitoring configured?**
- [ ] **Team notified?**
- [ ] **Time to monitor after?**

---

## 10. Best Practices

1. **Small, frequent deploys** over big releases
2. **Feature flags** for risky changes
3. **Automate** repetitive steps
4. **Document** every deployment
5. **Review** what went wrong after issues
6. **Test rollback** before you need it

---

## Installable Web Apps (PWA)

_Adapted from [Modern Web Guidance](https://github.com/GoogleChrome/modern-web-guidance) 1.0.3
by GoogleChrome, licensed under [Apache-2.0](https://www.apache.org/licenses/LICENSE-2.0).
Modified for REDEVKIT._

Installing is an enhancement: the app works fully in a browser tab. Support labels (Limited,
Chromium only) are as of 2026-12 and read against `.redevkit/memory/tech.md` › Technical
constraints: with no policy recorded, anything not Baseline Widely available ships with the
fallback given here; a recorded policy wins.

| Topic | Rule |
|-------|------|
| Manifest | `<link rel="manifest">` with `id`, `name`, `short_name`, `start_url`, `display`, 192 and 512 px icons |
| Identity | Keep `id` and the manifest URL stable across releases: a changed `id` makes a different app, and installed users keep the old one |
| Service worker | Stable script URL; caching per `{{SKILLDIR:performance-profiling}}/references/loading.md` › Service Worker Caching. A new worker waits until every tab it would control is closed (a reload is not enough): call `skipWaiting()` only when open pages work with the new assets; otherwise show an update prompt that asks the waiting worker to call it, then reload on `controllerchange`. Delete old caches in `activate` |
| Install button | Starts `hidden`; shown after `beforeinstallprompt` (Limited, Chromium only) is captured with `preventDefault()`. Call `prompt()` on it in the click handler, once (single-use), then hide the button until a new event fires |

### Moving to a New Origin

Origin migration is Limited (Chromium only) and moves only the installation: storage, cookies
and permissions stay on the old origin. Both origins must share one registrable domain
(`app.example.com` to `new.example.com`); otherwise, and in other browsers, users reinstall.

- New origin: its manifest keeps an `id` and adds
  `"migrate_from": [{ "id": "https://app.example.com/" }]`, the old app's `id` as a full URL
  (`"behavior": "force"` makes the browser ask the user to update or remove the old app).
- Old origin: `/.well-known/web-app-origin-association`, keyed by the new app's manifest `id`
  resolved to a full URL (a new `id` of `/demo.html` gives
  `{ "https://new.example.com/demo.html": { "allow_migration": true } }`); optionally
  `migrate_to` (`id` as that same URL, `install_url`) in its manifest.
- Keep serving that file, the old manifest and a way to hand user data over (server sync or
  cross-origin messaging) until users have moved. A banner on the old origin links to the new
  one: browsers without migration keep the old installation.

---

> **Remember:** Every deployment is a risk. Minimize risk through preparation, not speed.
