# Dev command and port detection

Use the first source that answers; state which one was used.

## 1. Memory

`.redevkit/memory/tech.md` › Dev environment: dev command and preview port.

## 2. Package scripts (Node)

Skip this section when the root has `artisan`, `manage.py`, `bin/rails`, `mix.exs`, `pom.xml`, `gradlew`,
`index.php`, `public/index.php` or a web `.csproj`: the scripts of that `package.json` only build the
assets (`vite`), and the application is in section 3. Its pages need those assets: with a `build` script (and `build:css`)
whose output folder has no built file yet (the one in the configuration of its tool; `public/build` in
Laravel, `app/assets/builds` in Rails), run that script once, then start. A build that fails is a start that failed: report its log.

- Package manager by lockfile: `pnpm-lock.yaml` → `pnpm`, `yarn.lock` → `yarn`,
  `bun.lockb` or `bun.lock` → `bun`, otherwise `npm`.
- Script, first found in `package.json` › `scripts`: `dev`, `start`, `preview`, `serve`.
- Command: `<pm> run <script>`. A port passed in the script (`--port 4000`, `-p 4000`,
  `PORT=4000`) wins over the framework default.

## 3. Framework conventions

| Signal | Dev command | Default port | Port flag |
| --- | --- | --- | --- |
| `next` dependency | `<pm> run dev` | 3000 | `-p <port>` |
| `vite` dependency | `<pm> run dev` | 5173 | `--port <port>` |
| `astro` dependency | `<pm> run dev` | 4321 | `--port <port>` |
| `@angular/core` | `<pm> run start` | 4200 | `--port <port>` |
| `nuxt` dependency | `<pm> run dev` | 3000 | `--port <port>` |
| `@sveltejs/kit` | `<pm> run dev` | 5173 | `--port <port>` |
| `react-scripts` | `<pm> run start` | 3000 | env `PORT=<port>` |
| `expo` (web) | `npx --no-install expo start --web` | 8081 | `--port <port>` |
| Django `manage.py` | `python manage.py runserver` | 8000 | `runserver <port>` |
| Flask app | `flask run` | 5000 | `--port <port>` |
| FastAPI with uvicorn | `uvicorn <module>:app --reload` | 8000 | `--port <port>` |
| Laravel `artisan` | `php artisan serve` | 8000 | `--port=<port>` |
| Plain PHP (`public/index.php` or `index.php`) | `php -S localhost:<port> -t public` (without `-t` for a root `index.php`) | 8000 | in the address |
| Spring Boot (`pom.xml`, `gradlew`) | `./mvnw spring-boot:run` (`mvn` without `mvnw`), `./gradlew bootRun` (Windows: `.\mvnw`, `.\gradlew`) | 8080 | env `SERVER_PORT=<port>` |
| ASP.NET Core | `dotnet run --project <folder of the web .csproj>` | the one in `Properties/launchSettings.json` | `--urls http://localhost:<port>` |
| Rails `bin/rails` | `bin/rails server` (Windows: `ruby bin/rails server`) | 3000 | `-p <port>` |
| Phoenix `mix.exs` | `mix phx.server` | 4000 | env `PORT=<port>` |
| Static `index.html` only | `npx serve@<version> .` (`<version>` from `npm view serve version`, stated in the report); no Node: `python -m http.server <port>` (macOS and Linux: `python3`) | 3000 (Python: 8000) | `-l <port>` (Python: the port argument) |

**Python with a `.venv` or `venv`** (of the project or of the repository): start the command with its
interpreter, also one from `tech.md`: `.venv\Scripts\python manage.py runserver`, `.venv\Scripts\python -m
flask run`, `-m uvicorn …` (macOS and Linux: `.venv/bin/python`). The Python of the system does not have the packages.

**Port flag of a `<pm> run` script.** With `npm`, put `--` before the flag
(`npm run dev -- --port 3001`): npm keeps the flags that come before it. With `pnpm`, `yarn` and
`bun`, append the flag alone (`pnpm run dev --port 3001`): pnpm passes a literal `--` on to the
script, and the framework then ignores the port and starts on its default.

## 4. Ask

Nothing found: ask for the dev command and port, with the most likely candidate as the
recommendation. Suggest saving the answer in `tech.md` through the memory skill; the preview
itself never writes memory.
