# iOS Platform Guidelines

> Human Interface Guidelines (HIG) essentials, iOS design conventions, SF Pro typography, and native patterns.
> **Read this file when building for iPhone/iPad.**

---

## 1. Human Interface Guidelines Philosophy

### Apple Design Principles

The list the HIG reintroduced in June 2026, in the HIG's order (it replaces Clarity, Deference and
Depth):

| Principle | In practice |
|-----------|-------------|
| **Purpose** | Decide what matters most to the people you design for, and make that part great |
| **Agency** | People act freely: get out of the way, let them skip or escape a flow, undo mistakes |
| **Responsibility** | Protect privacy and safety; say what you collect and why when you ask |
| **Familiarity** | Known concepts, system controls, consistent behavior, clear feedback |
| **Flexibility** | Accessibility, every input method, each device and context |
| **Simplicity** | Keep what is necessary, in few exact words, with a clear hierarchy |
| **Craft** | Precise wording, smooth animation, tested in real conditions, kept current |
| **Delight** | Choose the emotion that fits; never decoration that gets in the way of the task |

---

## 2. iOS Typography

### SF Pro Font Family

```text
iOS System Fonts:
├── SF Pro Text: Body text (< 20pt)
├── SF Pro Display: Large titles (≥ 20pt)
├── SF Pro Rounded: Friendly contexts
├── SF Mono: Code, tabular data
└── SF Compact: Apple Watch, smaller screens
```

### iOS Type Scale (Dynamic Type)

| Style | Default Size | Weight | Usage |
|-------|--------------|--------|-------|
| **Large Title** | 34pt | Regular (emphasized: Bold) | Navigation bar (scroll collapse) |
| **Title 1** | 28pt | Regular (emphasized: Bold) | Page titles |
| **Title 2** | 22pt | Regular (emphasized: Bold) | Section headers |
| **Title 3** | 20pt | Regular (emphasized: Semibold) | Subsection headers |
| **Headline** | 17pt | Semibold | Emphasized body |
| **Body** | 17pt | Regular | Primary content |
| **Callout** | 16pt | Regular | Secondary content |
| **Subhead** | 15pt | Regular | Tertiary content |
| **Footnote** | 13pt | Regular | Caption, timestamps |
| **Caption 1** | 12pt | Regular | Annotations |
| **Caption 2** | 11pt | Regular | Fine print |

### Dynamic Type Support (MANDATORY)

```swift
// ❌ WRONG: Fixed font size
Text("Hello")
    .font(.system(size: 17))

// ✅ CORRECT: Dynamic Type
Text("Hello")
    .font(.body) // Scales with user settings

// React Native: <Text> scales with the system text size by default
// (allowFontScaling). Never set allowFontScaling={false} on content;
// cap with maxFontSizeMultiplier only where a layout breaks.
```

### Font Weight Usage

| Weight | iOS Constant | Use Case |
|--------|--------------|----------|
| Regular (400) | `.regular` | Body text |
| Medium (500) | `.medium` | Buttons, emphasis |
| Semibold (600) | `.semibold` | Subheadings |
| Bold (700) | `.bold` | Titles, key info |
| Heavy (800) | `.heavy` | Rarely, marketing |

---

## 3. iOS Color System

### System Colors (Semantic)

```text
Use semantic colors for automatic dark mode:

Primary:
├── .label → Primary text
├── .secondaryLabel → Secondary text
├── .tertiaryLabel → Tertiary text
├── .quaternaryLabel → Watermarks

Backgrounds:
├── .systemBackground → Main background
├── .secondarySystemBackground → Grouped content
├── .tertiarySystemBackground → Elevated content

Fills:
├── .systemFill → Large shapes
├── .secondarySystemFill → Medium shapes
├── .tertiarySystemFill → Small shapes
├── .quaternarySystemFill → Subtle shapes
```

### System Accent Colors

Use the API, never a copied hex: the values adapt to dark mode and contrast settings, and Apple
changes them between releases (current values: HIG, "Color").

| Color | SwiftUI | UIKit | Usage |
|-------|---------|-------|-------|
| Blue | `.blue` | `.systemBlue` | Links, highlights, default tint |
| Green | `.green` | `.systemGreen` | Success, positive |
| Red | `.red` | `.systemRed` | Errors, destructive |
| Orange | `.orange` | `.systemOrange` | Warnings |
| Yellow | `.yellow` | `.systemYellow` | Attention |
| Purple | `.purple` | `.systemPurple` | Special features |
| Pink | `.pink` | `.systemPink` | Affection, favorites |
| Teal | `.teal` | `.systemTeal` | Information |

React Native: `PlatformColor('systemBlue')`. Flutter: `CupertinoColors.systemBlue`.

### Dark Mode Considerations

```text
iOS Dark Mode is not inverted light mode:

LIGHT MODE:              DARK MODE:
├── White backgrounds    ├── True black (#000) or near-black
├── High saturation      ├── Desaturated colors
├── Black text           ├── White/light gray text
└── Drop shadows         └── Glows or no shadows

RULE: Always use semantic colors for automatic adaptation.
```

---

## 4. iOS Layout & Spacing

### Safe Areas

```text
┌─────────────────────────────────────┐
│░░░░░░░░░░░ Status Bar ░░░░░░░░░░░░░│ ← Top safe area inset
├─────────────────────────────────────┤
│                                     │
│                                     │
│         Safe Content Area           │
│                                     │
│                                     │
├─────────────────────────────────────┤
│░░░░░░░░░ Home Indicator ░░░░░░░░░░░│ ← Bottom safe area inset
└─────────────────────────────────────┘

RULE: Never place interactive content in unsafe areas.
```

### Standard Margins & Padding

| Element | Margin | Notes |
|---------|--------|-------|
| Screen edge → content | 16pt | Standard horizontal margin |
| Grouped table sections | 16pt top/bottom | Breathing room |
| List item padding | 16pt horizontal | Standard cell padding |
| Card internal padding | 16pt | Content within cards |
| Button internal padding | 12pt vertical, 16pt horizontal | Minimum |

### iOS Grid System

```text
iPhone Grid (Standard):
├── 16pt margins (left/right)
├── 8pt minimum spacing
├── Content in 8pt multiples

iPhone Grid (Compact):
├── 8pt margins (when needed)
├── 4pt minimum spacing

iPad Grid:
├── 20pt margins (or more)
├── Consider multi-column layouts
```

---

## 5. iOS Navigation Patterns

### iOS 26+ (Liquid Glass)

```text
├── Build SDK: App Store uploads need the SDK Apple currently requires (iOS 26 SDK since
│   2026-04-28; check developer.apple.com/news/upcoming-requirements)
├── Native bars, sheets, popovers and controls adopt the material when built with that SDK
├── Remove custom backgrounds from bars, sheets and popovers: they cover the material
├── The tab bar floats over the content: let content scroll under it and lay out with the
│   safe area, never with fixed bar heights
└── UIDesignRequiresCompatibility (old look) is ignored when building for iOS 27+
```

### Navigation Types

| Pattern | Use Case | Implementation |
|---------|----------|----------------|
| **Tab Bar** | 3-5 top-level sections | Bottom, visible across sections |
| **Navigation Controller** | Hierarchical drill-down | Stack-based, back button |
| **Modal** | Focused task, interruption | Sheet or full-screen |
| **Sidebar** | iPad, multi-column | Left sidebar (iPad) |

### Tab Bar Guidelines

```text
┌─────────────────────────────────────┐
│                                     │
│         Content Area                │
│                                     │
├─────────────────────────────────────┤
│  🏠     🔍     ➕     ❤️     👤    │ ← Tab bar (system height)
│ Home   Search  New   Saved  Profile │
└─────────────────────────────────────┘

Rules:
├── 3-5 items maximum
├── Icons: SF Symbols or custom (25×25pt)
├── Labels: Always include (accessibility)
├── Active state: Filled icon + tint color
├── Keep it visible when moving between sections (a modal may cover it)
└── Minimize on scroll: opt-in (iOS 26+, `tabBarMinimizeBehavior`)
```

### Navigation Bar Guidelines

```text
┌─────────────────────────────────────┐
│  ‹         Page Title      Edit    │ ← Navigation bar
├─────────────────────────────────────┤
│                                     │
│         Content Area                │
│                                     │
└─────────────────────────────────────┘

Rules:
├── Back button: Standard system symbol, no "Back" text label
├── Title: Centered, dynamic font
├── Right actions: Max 2 items
├── Large title: Collapses on scroll (optional)
└── Prefer SF Symbols over text; text only for actions without a clear symbol (Edit)
```

### Modal Presentations

| Style | Use Case | Appearance |
|-------|----------|------------|
| **Sheet (default)** | Secondary tasks | Card slides up, parent visible |
| **Full Screen** | Immersive tasks | Covers entire screen |
| **Popover** | iPad, quick info | Arrow-pointed bubble |
| **Alert** | Critical interruption | Centered dialog |
| **Action Sheet** | Choices from context | Bottom sheet with options |

### Gestures

| Gesture | iOS Convention |
|---------|----------------|
| **Swipe from the left edge** | Navigate back |
| **Pull down (sheet)** | Dismiss modal |
| **Long press** | Context menu |
| **Deep press** | Peek/Pop (legacy) |

---

## 6. iOS Components

### Buttons

```text
Button Styles (UIKit/SwiftUI):

┌──────────────────────────────┐
│  Filled (.borderedProminent) │ ← Primary action
├──────────────────────────────┤
│  Tinted/Gray (.bordered)     │ ← Secondary (tinted fill)
├──────────────────────────────┤
│         Plain                │ ← Tertiary action (text only)
└──────────────────────────────┘

Sizes:
├── Mini: Tight spaces
├── Small: Compact UI
├── Medium: Inline actions
├── Large: Primary CTAs (44pt minimum height)
```

### Lists & Tables

```text
List Styles:

.plain         → Edge-to-edge rows with separators
.insetGrouped  → Rounded cards (default iOS 14+)
.grouped       → Full-width sections
.sidebar       → iPad sidebar navigation

Cell Accessories:
├── Disclosure indicator (>) → Navigates to detail
├── Detail button (i) → Shows info without navigation
├── Checkmark (✓) → Selection
├── Reorder (≡) → Drag to reorder
└── Delete (-) → Swipe/edit mode delete
```

### Text Fields

```text
iOS Text Field Anatomy:

┌─────────────────────────────────────┐
│ 🔍 Search...                    ✕  │
└─────────────────────────────────────┘
  ↑                               ↑
  Leading icon                   Clear button

Borders: Rounded rectangle
Touch height: 44pt minimum
Placeholder: Secondary text color
Clear button: Appears when has text
```

### Segmented Controls

```text
When to Use:
├── 2-5 related options
├── Filter content
├── Switch views

┌───────┬───────┬───────┐
│  All  │ Active│ Done  │
└───────┴───────┴───────┘

Rules:
├── Equal width segments
├── Text or icons (not both mixed)
├── Max 5 segments
└── Consider tabs if more complex
```

---

## 7. iOS Specific Patterns

### Pull to Refresh

```text
Native UIRefreshControl behavior:
├── Pull beyond threshold → Spinner appears
├── Release → Refresh action triggered
├── Loading state → Spinner spins
├── Complete → Spinner disappears

RULE: Always use native UIRefreshControl (don't custom build).
```

### Swipe Actions

```text
iOS swipe actions:

← Swipe Left (Destructive)      Swipe Right (Constructive) →
┌─────────────────────────────────────────────────────────────┐
│                    List Item Content                        │
└─────────────────────────────────────────────────────────────┘

Left swipe reveals: Archive, Delete, Flag
Right swipe reveals: Pin, Star, Mark as Read

Full swipe: Triggers first action
```

### Context Menus

```text
Long press → Context menu appears

┌─────────────────────────────┐
│       Preview Card          │
├─────────────────────────────┤
│  📋 Copy                    │
│  📤 Share                   │
│  ➕ Add to...               │
├─────────────────────────────┤
│  🗑️ Delete          (Red)   │
└─────────────────────────────┘

Rules:
├── Preview: Show enlarged content
├── Actions: Related to content
├── Destructive: Last, in red
└── Max ~8 actions (scrollable if more)
```

### Sheets & Half-Sheets

```text
iOS 15+ Sheets:

┌─────────────────────────────────────┐
│                                     │
│        Parent View (dimmed)          │
│                                     │
├─────────────────────────────────────┤
│  ═══  (Grabber)                     │ ← Drag to resize
│                                     │
│        Sheet Content                │
│                                     │
│                                     │
└─────────────────────────────────────┘

Detents:
├── .medium → Half screen
├── .large → Full screen (with safe area)
├── Custom → Specific height
```

---

## 8. SF Symbols

### Usage Guidelines

```text
SF Symbols: Apple's icon library (5000+ icons)

Weights: Match text weight
├── Ultralight / Thin / Light
├── Regular / Medium / Semibold
├── Bold / Heavy / Black

Scales:
├── .small → Inline with small text
├── .medium → Standard UI
├── .large → Emphasis, standalone
```

### Symbol Configurations

```swift
// SwiftUI
Image(systemName: "star.fill")
    .font(.title2)
    .foregroundStyle(.yellow)

// With rendering mode
Image(systemName: "heart.fill")
    .symbolRenderingMode(.multicolor)

// Animated (iOS 17+): bounces once each time `value` changes
Image(systemName: "checkmark.circle")
    .symbolEffect(.bounce, value: completedCount)
```

### Symbol Best Practices

| Guideline | Implementation |
|-----------|----------------|
| Match text weight | Symbol weight = font weight |
| Use standard symbols | Users recognize them |
| Multicolor when meaningful | Not just decoration |
| Fallback for older iOS | Check availability |

---

## 9. iOS Accessibility

### VoiceOver Requirements

```text
Every interactive element needs:
├── Accessibility label (what it is)
├── Accessibility hint (what it does) - optional
├── Accessibility traits (button, link, etc.)
└── Accessibility value (current state)

SwiftUI:
.accessibilityLabel("Play")
.accessibilityHint("Plays the selected track")

React Native:
accessibilityLabel="Play"
accessibilityHint="Plays the selected track"
accessibilityRole="button"
```

### Dynamic Type Scaling

```text
MANDATORY: Support Dynamic Type

Users can set text size from:
├── xSmall → 14pt body
├── Small → 15pt body
├── Medium → 16pt body
├── Large (Default) → 17pt body
├── xLarge → 19pt body
├── xxLarge → 21pt body
├── xxxLarge → 23pt body
├── Accessibility sizes → up to 53pt

Your app MUST scale gracefully at all sizes.
```

### Reduce Motion

```text
Respect motion preferences:

@Environment(\.accessibilityReduceMotion) var reduceMotion

if reduceMotion {
    // Use instant transitions
} else {
    // Use animations
}

React Native:
import { AccessibilityInfo } from 'react-native';
AccessibilityInfo.isReduceMotionEnabled()
```

---

## 10. iOS Checklist

### Before Every iOS Screen

- [ ] Using SF Pro or SF Symbols
- [ ] Dynamic Type supported
- [ ] Safe areas respected
- [ ] Navigation follows HIG (back gesture works)
- [ ] Tab bar items ≤ 5
- [ ] Touch targets ≥ 44pt

### Before iOS Release

- [ ] Built with the SDK the App Store currently requires; bars and sheets checked on iOS 26+
- [ ] Dark mode tested
- [ ] All text sizes tested (Accessibility Inspector)
- [ ] VoiceOver tested
- [ ] Edge swipe back works everywhere
- [ ] Keyboard avoidance implemented
- [ ] Notch/Dynamic Island handled
- [ ] Home indicator area respected
- [ ] Native components used where possible

---

> **Remember:** iOS users have strong expectations from other iOS apps. Deviating from HIG patterns feels "broken" to them. When in doubt, use the native component.
