# Mobile Game Development

> Platform constraints and optimization principles.

---

## 1. Platform Considerations

### Key Constraints

| Constraint | Strategy |
|------------|----------|
| **Touch input** | Large hit areas, gestures |
| **Battery** | Limit CPU/GPU usage |
| **Thermal** | Throttle when hot |
| **Screen size** | Responsive UI |
| **Interruptions** | Pause on background |

---

## 2. Touch Input Principles

### Touch vs Controller

| Touch | Desktop/Console |
|-------|-----------------|
| Imprecise | Precise |
| Occludes screen | No occlusion |
| Limited buttons | Many buttons |
| Gestures available | Buttons/sticks |

### Best Practices

- Minimum touch target: 44 pt (iOS) / 48 dp (Android)
- Visual feedback on touch
- Avoid precise timing requirements
- Support both portrait and landscape

---

## 3. Performance Targets

### Thermal Management

| Action | Trigger |
|--------|---------|
| Reduce quality | Device warm |
| Limit FPS | Device hot |
| Pause effects | Critical temp |

### Battery Optimization

- 30 FPS often sufficient
- Sleep when paused
- Minimize GPS/network
- Dark mode saves OLED battery

---

## 4. App Store Requirements

The stores raise these every year: confirm the current value on the page named in each row
before a release.

### iOS (App Store)

| Requirement | Note |
|-------------|------|
| Build SDK | The minimum in Apple's "Upcoming Requirements" (iOS 26 SDK since 2026-04-28) |
| Privacy labels | Required |
| Account deletion | In the app, if account creation exists |
| Screenshots | Only the required iPhone size, plus iPad 13" if the game supports iPad; smaller sizes are scaled (App Store Connect "Screenshot specifications") |

### Android (Google Play)

| Requirement | Note |
|-------------|------|
| Target API | The level in Play's "Target API level requirements" (API 36 for new apps and updates since 2026-08-31) |
| 16 KB page size | Required for native code, so for most game engines, with target API 35+ (Play blocks updates without it from 2027-02-01): update the engine and every native plugin |
| 64-bit | Required |
| App bundles (AAB) | Required for new apps |
| Account deletion | If account creation exists: a path in the app and a web link |

---

## 5. Monetization Models

| Model | Best For |
|-------|----------|
| **Premium** | Quality games, loyal audience |
| **Free + IAP** | Casual, progression-based |
| **Ads** | Hyper-casual, high volume |
| **Subscription** | Content updates, multiplayer |

---

## 6. Anti-Patterns

| ❌ Don't | ✅ Do |
|----------|-------|
| Desktop controls on mobile | Design for touch |
| Ignore battery drain | Monitor thermals |
| Force landscape | Support player preference |
| Always-on network | Cache and sync |

---

> **Remember:** Mobile is the most constrained platform. Respect battery and attention.
