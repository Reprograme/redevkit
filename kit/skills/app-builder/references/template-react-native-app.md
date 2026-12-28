# React Native App Template (2026 Edition)

> Modern mobile app, optimized for New Architecture and React 19. Versions reflect the latest stable line verified 2026-05; NativeWind v5 is pre-release — pin deliberately when scaffolding.

## Tech Stack

| Component | Technology | Version / Notes |
|-----------|------------|-----------------|
| Core | React Native + Expo | SDK 56+ (New Architecture Enabled) |
| Language | TypeScript | v5+ (Strict Mode) |
| UI Logic | React | v19 (React Compiler, auto-memoization) |
| Navigation | Expo Router | File-based, Universal Links |
| Styling | NativeWind | v5 (pre-release, Tailwind v4 CSS-first) |
| State | Zustand + React Query | v5+ (Async State Management) |
| Storage | Expo SecureStore + AsyncStorage | SecureStore for secrets only (tokens, keys); AsyncStorage (or MMKV) for preferences and other non-sensitive data |

---

## Directory Structure

Expo Router keeps `app/` for routes only; everything else lives under `src/` with the `@/*` alias.

```text
project-name/
├── src/
│   ├── app/             # Expo Router (file-based routing ONLY)
│   │   ├── _layout.tsx  # Root Layout (Stack/Tabs config)
│   │   ├── index.tsx    # Main Screen
│   │   ├── (tabs)/      # Route Group for Tab Bar
│   │   │   ├── _layout.tsx
│   │   │   ├── home.tsx
│   │   │   └── profile.tsx
│   │   ├── +not-found.tsx
│   │   └── [id].tsx     # Dynamic Route (Typed)
│   ├── components/
│   │   ├── ui/          # Primitive Components (Button, Text)
│   │   └── features/    # Complex Components
│   ├── hooks/           # Custom Hooks
│   ├── lib/
│   │   ├── api.ts       # Axios/Fetch client
│   │   ├── secure-storage.ts # SecureStore wrapper (secrets only)
│   │   └── storage.ts   # AsyncStorage wrapper (preferences)
│   ├── store/           # Zustand stores
│   ├── constants/       # Colors, Theme config
│   └── global.css       # NativeWind v5 entry: Tailwind imports + nativewind/theme
├── assets/              # Fonts, Images
├── postcss.config.mjs   # @tailwindcss/postcss
├── metro.config.js      # withNativewind wrapper
└── app.json             # Expo Config
```

---

## Navigation Patterns (Expo Router)

| Pattern | Description | Implement |
|---------|-------------|-----------|
| Stack | Hierarchical navigation (Push/Pop) | `<Stack />` in `_layout.tsx` |
| Tabs | Bottom navigation bar | `<Tabs />` in `(tabs)/_layout.tsx` |
| Drawer | Side slide-out menu | `expo-router/drawer` |
| Modals | Overlay screens | `presentation: 'modal'` in Stack screen |

---

## Key Packages & Purpose

| Package | Purpose |
|---------|---------|
| expo-router | File-based routing (Next.js like) |
| nativewind | Use Tailwind CSS classes in React Native |
| react-native-reanimated | Smooth animations (runs on UI thread) |
| @tanstack/react-query | Server state management, caching, pre-fetching |
| zustand | Global state management (lighter than Redux) |
| expo-image | Optimized image rendering for performance (already in the default template) |
| expo-secure-store | Secrets in the Keychain / Keystore |
| @react-native-async-storage/async-storage | Preferences and other non-sensitive data |

---

## Setup Steps (2026 Standard)

1. Initialize Project:

   ```bash
   npx create-expo-app@<version> <project-name> --template default --no-install --no-agents-md
   # --no-agents-md: no AGENTS.md nor .claude/settings.json from the scaffold, which would collide with the kit's
   ```

   Then move it to the project root and install there (`SKILL.md`, Application Root).

2. Install Core Dependencies:

   ```bash
   npx --no-install expo install expo-router react-native-safe-area-context react-native-screens expo-linking expo-constants expo-status-bar
   npx --no-install expo install expo-secure-store @react-native-async-storage/async-storage
   npm install zustand @tanstack/react-query
   ```

3. Install NativeWind v5 (pre-release, Tailwind v4 CSS-first):

   ```bash
   npm install --save-exact nativewind@<version> react-native-css@<version>
   npx --no-install expo install react-native-reanimated react-native-worklets react-native-safe-area-context
   npm install -D --save-exact tailwindcss@<version> @tailwindcss/postcss@<version> postcss
   # v5 is on a pre-release dist-tag (npm view nativewind dist-tags); use the nativewind and
   # react-native-css pair, and any pins, that the NativeWind v5 installation page lists. The
   # newest tag of each may not match: npm view nativewind@<version> peerDependencies names the
   # react-native-css version to install
   ```

4. Configure NativeWind (Babel, Metro, PostCSS & CSS):
   - Babel: keep `babel-preset-expo` only (with v5, `withNativewind` redirects the `react-native` imports in Metro; the `nativewind/babel` preset is for other bundlers).
   - Wrap Metro: `module.exports = withNativewind(getDefaultConfig(__dirname))`, with `withNativewind` from `nativewind/metro`.
   - `postcss.config.mjs`: `export default { plugins: { "@tailwindcss/postcss": {} } }`.
   - Replace the content of the scaffold's `src/global.css` with `@import "tailwindcss/theme.css" layer(theme);`, `@import "tailwindcss/preflight.css" layer(base);`, `@import "tailwindcss/utilities.css";` (unlayered) and `@import "nativewind/theme";` (theme via `@theme`, no `tailwind.config.js`).
   - Import `global.css` in `src/app/_layout.tsx`.

5. Run Project:

   ```bash
   npx --no-install expo start -c
   # Press 'i' for iOS simulator or 'a' for Android emulator
   ```

---

## Best Practices (Updated)

- **New Architecture**: Always on (SDK 55+ removed the legacy architecture and the `newArchEnabled` option); check that each native library supports it.
- **Typed Routes**: Use Expo Router's "Typed Routes" feature for type-safe routing (e.g., `router.push('/path')`).
- **React 19**: Reduce usage of `useMemo` or `useCallback` thanks to React Compiler (if enabled).
- **Components**: Build UI primitives (Box, Text) with NativeWind className for reusability.
- **Assets**: Use `expo-image` instead of default `<Image />` for better caching and performance.
- **API**: Always wrap API calls with TanStack Query, avoid direct calls in `useEffect`.
