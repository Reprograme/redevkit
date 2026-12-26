# Mobile Navigation Reference

> Navigation patterns, deep linking, back handling, and tab/stack/drawer decisions.
> **Navigation is the skeleton of your app—get it wrong and everything feels broken.**

---

## 1. Navigation Selection Decision Tree

```text
WHAT TYPE OF APP?
        │
        ├── 3-5 top-level sections (equal importance)
        │   └── ✅ Tab Bar / Bottom Navigation
        │       Examples: Social, E-commerce, Utility
        │
        ├── Deep hierarchical content (drill down)
        │   └── ✅ Stack Navigation
        │       Examples: Settings, Email folders
        │
        ├── Many destinations (>5 top-level)
        │   └── ✅ Up to 4 main ones as tabs, the rest under a last tab ("More")
        │       Large screens: sidebar (iPadOS) / expanded navigation rail (Android)
        │       Long secondary lists (mail folders, workspaces): drawer in existing apps;
        │       new apps: modal expanded rail (Android), sidebar (iPadOS); see section 4
        │
        ├── Single linear flow
        │   └── ✅ Stack only (wizard/onboarding)
        │       Examples: Checkout, Setup flow
        │
        └── Tablet/Foldable
            └── ✅ Sidebar (iPadOS) / Navigation Rail (Android) + List-Detail
                Examples: Mail, Notes on iPad
```

---

## 2. Tab Bar Navigation

### When to Use

```text
✅ USE Tab Bar when:
├── 3-5 top-level destinations
├── Destinations are of equal importance
├── User frequently switches between them
├── Each tab has independent navigation stack
└── App is used in short sessions

❌ AVOID Tab Bar when:
├── It would need more than 5 tabs (see section 1 for 6+ destinations)
├── Destinations have clear hierarchy
├── Tabs would be used very unequally
└── Content flows in a sequence
```

### Tab Bar Best Practices

```text
iOS Tab Bar:
├── Height: The system's; it floats over the content (iOS 26+), so lay out with the safe area
├── Max items: 5
├── Icons: SF Symbols, 25×25pt
├── Labels: Always show (accessibility)
├── Active indicator: Tint color

Android Bottom Navigation:
├── Height: 80dp (M3 Expressive: 64dp)
├── Max items: 5 (3-5 ideal)
├── Icons: Material Symbols, 24dp
├── Labels: Always show
├── Active indicator: Pill shape + filled icon
```

### Tab State Preservation

```text
RULE: Each tab maintains its own navigation stack.

User journey:
1. Home tab → Drill into item → Add to cart
2. Switch to Profile tab
3. Switch back to Home tab
→ Should return to "Add to cart" screen, NOT home root

Implementation:
├── React Navigation: Each tab has own navigator
├── Flutter: go_router StatefulShellRoute.indexedStack, or an IndexedStack with one Navigator per tab
└── Never reset tab stack on switch
```

---

## 3. Stack Navigation

### Core Concepts

```text
Stack metaphor: Cards stacked on top of each other

Push: Add screen on top
Pop: Remove top screen (back)
Replace: Swap current screen
Reset: Clear stack, set new root

Visual: New screen slides in from right (LTR)
Back: Screen slides out to right
```

### Stack Navigation Patterns

| Pattern | Use Case | Implementation |
|---------|----------|----------------|
| **Simple Stack** | Linear flow | Push each step |
| **Nested Stack** | Sections with sub-navigation | Stack inside tab |
| **Modal Stack** | Focused tasks | Present modally |
| **Auth Stack** | Login vs Main | Conditional root |

### Back Button Handling

```text
iOS:
├── Edge swipe from left (system)
├── Back button in nav bar (optional)
├── Interactive pop gesture
└── Never override swipe back without good reason

Android:
├── System back button/gesture
├── Up button in toolbar (optional, for drill-down)
├── Predictive back: Android 15+ for opted-in apps, on by default with targetSdk 36 on Android 16+
│   (onBackPressed() is then never called: see platform-android, "Back Navigation")
└── Must handle back correctly (Activity/Fragment)

Cross-Platform Rule:
├── Back ALWAYS navigates up the stack
├── Never hijack back for other purposes
├── Confirm before discarding unsaved data
└── Deep links should allow full back traversal
```

---

## 4. Drawer Navigation

### When to Use

```text
✅ USE Drawer when (existing apps):
├── The app already has one and its users know it
└── It holds long lists of secondary destinations (mail folders, workspaces, accounts), less
    frequently accessed, with the main ones already in tabs

In a NEW app, those long secondary lists go to:
├── Android: the modal expanded navigation rail. Material 3 is deprecating the navigation drawer
│   (Compose: ModalWideNavigationRail; WideNavigationRail on large screens)
├── iPadOS: the sidebar
└── iPhone: a list screen in the stack

❌ AVOID Drawer when:
├── 5 or fewer destinations (use tabs)
├── Many destinations of equal importance (tabs + "More", or a rail/sidebar on large screens)
├── Mobile-first simple app
└── Discoverability is critical (drawer is hidden)
```

### Drawer Patterns

```text
Modal Drawer:
├── Opens over content (scrim behind)
├── Swipe to open from edge
├── Hamburger icon ( ☰ ) triggers
└── Most common on mobile

Permanent Drawer:
├── Always visible (large screens)
├── Content shifts over
├── Good for productivity apps
└── Tablets, desktops (iPadOS: sidebar; Android: expanded navigation rail)

Navigation Rail (Android):
├── Narrow vertical strip, expandable to show labels beside the icons
├── Icons + labels
├── For tablets, foldables and larger windows
└── 80dp width (M3 Expressive: 96dp collapsed)
```

---

## 5. Modal Navigation

### Modal vs Push

```text
PUSH (Stack):                    MODAL:
├── Horizontal slide             ├── Vertical slide up (sheet)
├── Part of hierarchy            ├── Separate task
├── Back returns                 ├── Dismiss (X) returns
├── Same navigation context      ├── Own navigation context
└── "Drill in"                   └── "Focus on task"

USE MODAL for:
├── Creating new content
├── Settings/preferences
├── Completing a transaction
├── Self-contained workflows
├── Quick actions
```

### Modal Types

| Type | iOS | Android | Use Case |
|------|-----|---------|----------|
| **Sheet** | `.sheet` | Bottom Sheet | Quick tasks |
| **Full Screen** | `.fullScreenCover` | Full Activity | Complex forms |
| **Alert** | Alert | Dialog | Confirmations |
| **Action Sheet** | Action Sheet | Menu/Bottom Sheet | Choose from options |

### Modal Dismissal

```text
Users expect to dismiss modals by:
├── Tapping X / Close button
├── Swiping down (sheet)
├── Tapping scrim (non-critical)
├── System back (Android)
├── Hardware back (old Android)

RULE: Only block dismissal for unsaved data.
```

---

## 6. Deep Linking

### Why Deep Links from Day One

```text
Deep links enable:
├── Push notification navigation
├── Sharing content
├── Marketing campaigns
├── Spotlight/Search integration
├── Widget navigation
├── External app integration

Building later is HARD:
├── Requires navigation refactor
├── Screen dependencies unclear
├── Parameter passing complex
└── Always plan deep links at start
```

### URL Structure

```text
Scheme://host/path?params

Examples:
├── myapp://product/123
├── https://myapp.com/product/123 (Universal/App Link)
├── myapp://checkout?promo=SAVE20
├── myapp://tab/profile/settings

One canonical URL per screen, whatever screen the user came from:
├── myapp://home
├── myapp://product/123
├── myapp://product/123/reviews
└── The navigator, not the URL, supplies the parent screens (rule 1 below)
```

### Deep Link Navigation Rules

```text
1. FULL STACK CONSTRUCTION
   Deep link to myapp://product/123 should:
   ├── Put Home at root of stack
   ├── Push Product screen on top
   └── Back button returns to Home

2. AUTHENTICATION AWARENESS
   If deep link requires auth:
   ├── Save intended destination
   ├── Redirect to login
   ├── After login, navigate to destination

3. INVALID LINKS
   If deep link target doesn't exist:
   ├── Navigate to fallback (home)
   ├── Show error message
   └── Never crash or blank screen

4. STATEFUL NAVIGATION
   Deep link during active session:
   ├── Don't blow away current stack
   ├── Push on top OR
   ├── Ask user if should navigate away
```

---

## 7. Navigation State Persistence

### What to Persist

```text
SHOULD persist:
├── Current tab selection
├── Scroll position in lists
├── Form draft data
├── Recent navigation stack
└── User preferences

SHOULD NOT persist:
├── Modal states (dialogs)
├── Temporary UI states
├── Stale data (refresh on return)
├── Authentication state (use secure storage)
```

### Implementation

Expo Router projects (the kit's React Native template): do not add a `NavigationContainer`, the
router owns it, and since SDK 56 do not import from `@react-navigation/*`. Deep links and the
initial route come from the file routes. The snippet below is for apps that use React Navigation
directly.

```javascript
// React Navigation - State Persistence
// `Linking` comes from react-native. Notifications here: @react-native-firebase/messaging; without
// push, readInitialURL only returns Linking.getInitialURL().
const readInitialURL = async () =>
  (await Linking.getInitialURL()) ??
  (await getInitialNotification(getMessaging()))?.data?.url;

// Outside the component. loadState and the container both call getInitialURL, and Firebase hands the
// notification over only once: keep the first answer.
let firstURL;
const linking = {
  prefixes, // your deep link configuration
  config,
  getInitialURL: () => (firstURL ??= readInitialURL()),
  subscribe: (listener) => {
    const link = Linking.addEventListener('url', ({ url }) => listener(url));
    const stopPush = onNotificationOpenedApp(getMessaging(), ({ data }) => {
      if (data?.url) listener(data.url);
    });
    return () => {
      link.remove();
      stopPush();
    };
  },
};

// Inside the component
const [isReady, setIsReady] = useState(false);
const [initialState, setInitialState] = useState();

useEffect(() => {
  const loadState = async () => {
    try {
      // initialState beats the link, so restore only when no link or notification opened the app.
      // Ask the same function the container uses: a custom linking.getInitialURL, if you have one.
      const initialUrl = await (linking.getInitialURL?.() ?? Linking.getInitialURL());
      if (initialUrl == null) {
        const savedState = await AsyncStorage.getItem('NAV_STATE');
        if (savedState) setInitialState(JSON.parse(savedState));
      }
    } catch {
      // corrupt or unreadable state: start from the default route
    } finally {
      setIsReady(true); // never leave the app on a blank screen
    }
  };
  loadState();
}, []);

const handleStateChange = (state) => {
  AsyncStorage.setItem('NAV_STATE', JSON.stringify(state));
};

if (!isReady) return null; // initialState is read only on the first render

return (
  <NavigationContainer
    linking={linking}
    initialState={initialState}
    onStateChange={handleStateChange}
  >
    {/* navigators */}
  </NavigationContainer>
);
```

A tap on a push notification does not always arrive as a system URL. Return its URL from
`linking.getInitialURL` (and `linking.subscribe` while the app runs), or the saved state wins over it.
With another push library, change only how the two functions read the notification.

---

## 8. Transition Animations

### Platform Defaults

```text
iOS Transitions:
├── Push: Slide from right
├── Modal: Slide from bottom (sheet) or fade
├── Tab switch: Cross-fade
├── Interactive: Swipe to go back

Android Transitions:
├── Push: Fade + slide from right
├── Modal: Slide from bottom
├── Tab switch: Cross-fade or none
├── Shared element: Hero animations
```

### Custom Transitions

```text
When to custom:
├── Brand identity requires it
├── Shared element connections
├── Special reveal effects
└── Keep it subtle, ≤ 400ms

When to use default:
├── Most of the time
├── Standard drill-down
├── Platform consistency
└── Performance critical paths
```

### Shared Element Transitions

```text
Connect elements between screens:

Screen A: Product card with image
            ↓ (tap)
Screen B: Product detail with same image (expanded)

Image animates from card position to detail position.

Implementation:
├── React Native: Reanimated shared element transitions (sharedTransitionTag, experimental; react-navigation-shared-element is unmaintained)
├── Flutter: Hero widget
├── SwiftUI: matchedGeometryEffect
└── Compose: Shared element transitions
```

---

## 9. Navigation Anti-Patterns

### ❌ Navigation Sins

| Anti-Pattern | Problem | Solution |
|--------------|---------|----------|
| **Inconsistent back** | User confused, can't predict | Always pop stack |
| **Hidden navigation** | Features undiscoverable | Visible tabs/drawer trigger |
| **Deep nesting** | User gets lost | Max 3-4 levels, breadcrumbs |
| **Breaking swipe back** | iOS users frustrated | Never override gesture |
| **No deep links** | Can't share, bad notifications | Plan from start |
| **Tab stack reset** | Work lost on switch | Preserve tab states |
| **Modal for primary flow** | Can't back track | Use stack navigation |

### ❌ AI Navigation Mistakes

```text
AI tends to:
├── Use modals for everything (wrong)
├── Forget tab state preservation (wrong)
├── Skip deep linking (wrong)
├── Override platform back behavior (wrong)
├── Reset stack on tab switch (wrong)
└── Ignore predictive back (default with targetSdk 36)

RULE: Use platform navigation patterns.
Don't reinvent navigation.
```

---

## 10. Navigation Checklist

### Before Navigation Architecture

- [ ] App type determined (tabs/drawer/stack)
- [ ] Number of top-level destinations counted
- [ ] Deep link URL scheme planned
- [ ] Auth flow integrated with navigation
- [ ] Tablet/large screen considered

### Before Every Screen

- [ ] Can user navigate back? (not dead end)
- [ ] Deep link to this screen planned
- [ ] State preserved on navigate away/back
- [ ] Transition appropriate for relationship
- [ ] Auth required? Handled?

### Before Release

- [ ] All deep links tested
- [ ] Back button works everywhere
- [ ] Tab states preserved correctly
- [ ] Edge swipe back works (iOS)
- [ ] Predictive back works (Android 15+ opt-in, default with targetSdk 36 on Android 16+)
- [ ] Universal/App links configured
- [ ] Push notification deep links work

---

> **Remember:** Navigation is invisible when done right. Users shouldn't think about HOW to get somewhere—they just get there. If they notice navigation, something is wrong.
