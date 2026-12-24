# Flutter App Template

> Versions reflect the latest stable line verified 2026-05. Pin to the current stable when scaffolding.

## Tech Stack

| Component | Technology |
|-----------|------------|
| Framework | Flutter 3.x |
| Language | Dart 3.x |
| State | Riverpod 3 (codegen) |
| Navigation | Go Router |
| HTTP | Dio |
| Storage | Hive CE (`hive_ce`, the maintained fork; `hive` is unmaintained) |

---

## Directory Structure

```text
project_name/
├── lib/
│   ├── main.dart
│   ├── app.dart
│   ├── core/
│   │   ├── constants/
│   │   ├── theme/
│   │   ├── router/
│   │   └── utils/
│   ├── features/
│   │   ├── auth/
│   │   │   ├── data/
│   │   │   ├── domain/
│   │   │   └── presentation/
│   │   └── home/
│   ├── shared/
│   │   ├── widgets/
│   │   └── providers/
│   └── services/
│       ├── api/
│       └── storage/
├── test/
└── pubspec.yaml
```

---

## Architecture Layers

| Layer | Contents |
|-------|----------|
| Presentation | Screens, Widgets, Providers |
| Domain | Entities, Use Cases |
| Data | Repositories, Models |

---

## Key Packages

| Package | Purpose |
|---------|---------|
| flutter_riverpod | State management |
| riverpod_annotation | Code generation |
| go_router | Navigation |
| dio | HTTP client |
| freezed | Immutable models |
| hive_ce | Local storage |
| build_runner, riverpod_generator (dev) | Code generation; `freezed` is a dev dependency too, with `freezed_annotation` in dependencies |

---

## Setup Steps

1. `flutter create <project_name> --org com.<org>` (lowercase with underscores: a Dart package
   name), then move it to the project root (`SKILL.md`, Application Root)
2. Update `pubspec.yaml`
3. `flutter pub get`
4. Run code generation: `dart run build_runner build`
5. `flutter run`

---

## Best Practices

- Feature-first folder structure (data / domain / presentation per feature)
- Riverpod 3 with `riverpod_annotation` codegen (generated ref is just `Ref`; plain `Notifier`, no `AutoDisposeNotifier`)
- Legacy `StateProvider`/`StateNotifierProvider` moved to `legacy.dart` (`package:flutter_riverpod/legacy.dart` in a Flutter app)
- Freezed for immutable data classes
- Go Router for declarative navigation
- Material 3 theming
