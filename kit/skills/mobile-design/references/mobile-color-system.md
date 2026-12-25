# Mobile Color System Reference

> OLED optimization, dark mode, battery-aware colors, and outdoor visibility.
> **Color on mobile isn't just aesthetics—it's battery life and usability.**

---

## 1. Mobile Color Fundamentals

### Why Mobile Color is Different

```text
DESKTOP:                           MOBILE:
├── LCD screens (backlit)          ├── OLED common (self-emissive)
├── Controlled lighting            ├── Outdoor, bright sun
├── Stable power                   ├── Battery matters
├── Personal preference            ├── System-wide dark mode
└── Static viewing                 └── Variable angles, motion
```

### Mobile Color Priorities

| Priority | Why |
|----------|-----|
| **1. Readability** | Outdoor, variable lighting |
| **2. Battery efficiency** | OLED = dark mode saves power |
| **3. System integration** | Dark/light mode support |
| **4. Semantics** | Error, success, warning colors |
| **5. Brand** | After functional requirements |

---

## 2. OLED Considerations

### How OLED Differs

```text
LCD (Liquid Crystal Display):
├── Backlight always on
├── Black = backlight through dark filter
├── Energy use = constant
└── Dark mode = no battery savings

OLED (Organic LED):
├── Each pixel emits own light
├── Black = pixel OFF (zero power)
├── Energy use = brighter pixels use more
└── Dark mode = significant battery savings
```

### Battery Savings with OLED

```text
Consumption follows emitted light (luminance), not the hex value. No fixed percentages:
they depend on the panel, the brightness and the content.

#000000 (True Black)            Pixels off: lowest
#121212, #1A1A1A (Near Black)   Almost the same as black
#333333, #666666 (Grays)        Grows with luminance
#FFFFFF (White)                 Highest

Saturated colors also use power:
├── Green pixels: Most efficient
├── Red pixels: Medium
└── Blue pixels: Least efficient
```

### True Black vs Near Black

```text
#000000 (True Black):
├── Maximum battery savings
├── Can cause "black smear" on scroll
├── Sharp contrast (may be harsh)
└── The iOS dark system background (elevated views use a near black)

#121212 or #1A1A1A (Near Black):
├── Almost the same battery savings
├── Smoother scrolling (no smear)
├── Slightly softer on eyes
└── #121212 is the Material 2 dark gray; Material 3 uses its surface role

RECOMMENDATION: the platform default first. iOS: the system background is already pure
black. Android: the Material surface role; pure black only as an opt-in OLED theme
```

---

## 3. Dark Mode Design

### Dark Mode Benefits

```text
Users enable dark mode for:
├── Battery savings (OLED)
├── Reduced eye strain (low light)
├── Personal preference
├── AMOLED aesthetic
└── Accessibility (light sensitivity)
```

### Dark Mode Color Strategy

```text
LIGHT MODE                      DARK MODE
──────────                      ─────────
Background: #FFFFFF      →      #000000 (iOS) or Material surface role (Android)
Surface:    #F5F5F5      →      #1E1E1E
Surface 2:  #EEEEEE      →      #2C2C2C

Primary:    #1976D2      →      #90CAF9 (lighter)
Text:       see the table below

Elevation in dark mode:
├── Higher = slightly lighter surface
├── Material 3: surfaceContainer roles (Material 2 used white overlays)
└── Creates depth without shadows
```

### Text Colors in Dark Mode

| Role | Light Mode | Dark Mode |
|------|------------|-----------|
| Primary | #000000 (Black) | #E8E8E8 (Not pure white) |
| Secondary | #595959 | #B0B0B0 |
| Tertiary | #707070 | #949494 |
| Disabled | #9E9E9E | #6E6E6E |
| Links | #1976D2 | #8AB4F8 |

This is the only text color table of the skill, for custom palettes; system semantic colors come
first. Primary, secondary and tertiary keep at least 4.5:1 on backgrounds from #FFFFFF to #F5F5F5
(light) and from #000000 to #2C2C2C (dark). Disabled text is exempt from WCAG contrast: never use it
for content. Recheck links on any background other than #FFFFFF.

### Color Inversion Rules

```text
DON'T just invert colors:
├── Saturated colors become eye-burning
├── Semantic colors lose meaning
├── Brand colors may break
└── Contrast ratios change unpredictably

DO create intentional dark palette:
├── Desaturate primary colors
├── Use lighter tints for emphasis
├── Maintain semantic color meanings
├── Check contrast ratios independently
```

---

## 4. Outdoor Visibility

### The Sunlight Problem

```text
Screen visibility outdoors:
├── Bright sun washes out low contrast
├── Glare reduces readability
├── Polarized sunglasses affect
└── Users shield screen with hand

Affected elements:
├── Light gray text on white
├── Subtle color differences
├── Low opacity overlays
└── Pastel colors
```

### High Contrast Strategies

```text
For outdoor visibility:

MINIMUM CONTRAST RATIOS:
├── Normal text: 4.5:1 (WCAG AA)
├── Large text: 3:1 (WCAG AA)
├── Recommended: 7:1+ (AAA)

AVOID:
├── #999 on #FFF (fails AA)
├── #BBB on #FFF (fails)
├── Pale colors on light backgrounds
└── Subtle gradients for critical info

DO:
├── Use system semantic colors
├── Test in bright environment
├── Provide high contrast mode
└── Use solid colors for critical UI
```

---

## 5. Semantic Colors

### Consistent Meaning

| Semantic | Meaning | iOS Default | Android Default |
|----------|---------|-------------|-----------------|
| Error | Problems, destruction | `systemRed` | `error` role |
| Success | Completion, positive | `systemGreen` | Custom color (e.g. #2E7D32 light, #81C784 dark) |
| Warning | Attention, caution | `systemOrange` | Custom color (e.g. #8A5000 light, #FFB74D dark) |
| Info | Information | `systemBlue` | Custom color (e.g. #0B57D0 light, #90CAF9 dark) |

Material has no success, warning or info role: define them as custom colors with light and dark
variants, and check their contrast (the examples keep 4.5:1 as text on the backgrounds of the
text color table in section 3). Never copy the iOS hex values: Apple changes them between releases.

### Semantic Color Rules

```text
NEVER use semantic colors for:
├── Branding (confuses meaning)
├── Decoration (reduces impact)
└── Arbitrary styling

ALWAYS:
├── Pair status colors with icons or text (colorblind users)
├── Maintain across light/dark modes
├── Keep consistent throughout app
└── Follow platform conventions
```

### Error State Colors

```text
Error states need:
├── Red-ish color (semantic)
├── High contrast against background
├── Icon reinforcement
├── Clear text explanation

iOS:
└── systemRed (adapts to dark mode and Increase Contrast)

Android (Material `error` role, baseline scheme):
├── Light: #B3261E
└── Dark: #F2B8B5
```

---

## 6. Dynamic Color (Android)

### Material You

```text
Android 12+ Dynamic Color:

User's wallpaper → Color extraction → App theme

Your app automatically gets:
├── Primary (from wallpaper dominant)
├── Secondary (complementary)
├── Tertiary (accent)
├── Surface colors (neutral, derived)
├── On-colors (text on each)
```

### Supporting Dynamic Color

```kotlin
// Jetpack Compose
val context = LocalContext.current
val colorScheme = when {
    Build.VERSION.SDK_INT >= Build.VERSION_CODES.S ->
        if (darkTheme) dynamicDarkColorScheme(context) else dynamicLightColorScheme(context)
    darkTheme -> darkColorScheme()   // static fallback for Android < 12
    else -> lightColorScheme()
}
MaterialTheme(colorScheme = colorScheme) { content() }
```

React Native (Android 12+; below it, use your static scheme):

- Expo Router: `Color.android.dynamic.primary` and the other Material 3 roles. Call
  `useColorScheme()` in the component, or it may not re-render when the theme changes.
- Without Expo Router: `PlatformColor('@android:color/system_accent1_600')`. It is a fixed tone:
  pick the dark theme one yourself (`system_accent1_200`).

### Fallback Colors

```text
When dynamic color unavailable:
├── Android < 12
├── User disabled
├── Non-supporting launchers

Provide static color scheme:
├── Define your brand colors
├── Test in both modes
├── Match dynamic color roles
└── Support light + dark
```

---

## 7. Color Accessibility

### Colorblind Considerations

```text
~8% of men, ~0.5% of women are colorblind

Types:
├── Protanopia (red weakness)
├── Deuteranopia (green weakness)
├── Tritanopia (blue weakness)
├── Monochromacy (rare, no color)

Design rules:
├── Never rely on color alone
├── Use patterns, icons, text
├── Test with simulation tools
├── Avoid red/green distinctions only
```

### Contrast Testing Tools

```text
Use these to verify:
├── Built-in accessibility inspector (Xcode)
├── Accessibility Scanner (Android)
├── Contrast ratio calculators
├── Colorblind simulation
└── Test on actual devices in sunlight
```

### Sufficient Contrast

```text
WCAG Guidelines:

AA (Minimum)
├── Normal text: 4.5:1
├── Large text (18pt+): 3:1
├── UI components: 3:1

AAA (Enhanced)
├── Normal text: 7:1
├── Large text: 4.5:1

Mobile recommendation: Meet AA, aim for AAA
```

---

## 8. Color Anti-Patterns

### ❌ Common Mistakes

| Mistake | Problem | Fix |
|---------|---------|-----|
| **Light gray on white** | Invisible outdoors | Min 4.5:1 contrast |
| **Pure white in dark mode** | Eye strain | Use #E0E0E0-#F0F0F0 |
| **Same saturation dark mode** | Garish, glowing | Desaturate colors |
| **Red/green only indicator** | Colorblind users can't see | Add icons |
| **Semantic colors for brand** | Confusing meaning | Use neutral for brand |
| **Ignoring system dark mode** | Jarring experience | Support both modes |

### ❌ AI Color Mistakes

```text
AI tends to:
├── Use same colors for light/dark
├── Ignore OLED battery implications
├── Skip contrast calculations
├── Default to purple/violet (Purple Ban, see below)
├── Use low contrast "aesthetic" grays
├── Not test in outdoor conditions
└── Forget colorblind users

RULE: Design for the worst case.
Test in bright sunlight, with colorblindness simulation.
```

Purple Ban: the single definition (scope and overrides) is in `{{SKILL:frontend-design}}`
(section "Purple Ban"); it applies to mobile palettes too.

---

## 9. Color System Checklist

### Before Choosing Colors

- [ ] Light and dark mode variants defined?
- [ ] Contrast ratios checked (4.5:1+)?
- [ ] OLED battery considered (dark mode)?
- [ ] Semantic colors follow conventions?
- [ ] Colorblind-safe (not color-only indicators)?

### Before Release

- [ ] Tested in bright sunlight?
- [ ] Tested dark mode on OLED device?
- [ ] System dark mode respected?
- [ ] Dynamic color supported (Android)?
- [ ] Error/success/warning consistent?
- [ ] All text meets contrast requirements?

---

## 10. Quick Reference

### Dark Mode Backgrounds

```text
True black (iOS base):         #000000
Near black (Material 2):       #121212 (Material 3: surface role)
Surface 1:                     #1E1E1E
Surface 2:                     #2C2C2C
Surface 3:                     #3C3C3C (primary and secondary text only)
```

### Text on Dark

See the table in section 3, "Text Colors in Dark Mode".

### Contrast Ratios

```text
Small text:  4.5:1 (minimum)
Large text:  3:1 (minimum)
UI elements: 3:1 (minimum)
Ideal:       7:1 (AAA)
```

---

> **Remember:** Color on mobile must work in the worst conditions—bright sun, tired eyes, colorblindness, low battery. Pretty colors that fail these tests are useless colors.
