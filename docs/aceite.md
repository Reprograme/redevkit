# Aceite da 1.0 — evidências

Checklist do §15.3 do plano de implementação da 1.0 (documento interno que não acompanha o
repositório; as decisões e os achados dele estão listados aqui). Cada decisão (D01–D56) e cada achado do relatório (§13, 143 IDs)
aponta para onde está implementado e como é verificado. Legenda dos achados: **C** corrigido
com teste · **R** resolvido por decisão · **E** eliminado (componente não portado) · **N/A**.

Comandos de verificação usados abaixo:

- `npm test` — testes da CLI e do kit (`test/*.test.js`).
- `node bin/redevkit.js validate-kit` — validação do kit nos dois alvos e nos dois idiomas.
- `python -m unittest discover -s test-audits -v` — auditorias Python.
- `npx --no-install markdownlint-cli2` — lint de Markdown.
- `node e2e/run.mjs` — E2E real (resultados em [e2e/RESULTS.md](../e2e/RESULTS.md)).

## 1. Decisões D01–D56

| ID | Evidência |
| --- | --- |
| D01 | CLI só instala, renderiza e atualiza: `src/commands/*`; conteúdo em `kit/` (MD). Sem catálogos/trust store/auth. Projeto novo e existente: `test/cli.test.js` (init vazio e com `CLAUDE.md`/`AGENTS.md`). |
| D02 | `src/core/targets/claude.js` e `codex.js`; `test/render.test.js` (snapshots por alvo). |
| D03 | Comandos, fases, conhecimento e personas são skills: `kit/{commands,phases,memory,skills}`; personas também viram skill fina no Claude. `test/kit.test.js` (89/70 entradas). |
| D04 | Caminhos de artefatos fixos em `docs/kit-authoring.md` §6 e no bloco do `AGENTS.md` (`kit/context/AGENTS.block.md`, seção Artifacts). |
| D05 | Regra "evidence before claims" no bloco do `AGENTS.md`; seção Evidence rule em cada comando (`kit/commands/*/SKILL.md`). |
| D06 | Nenhum arquivo do Antigravity/Gemini; validador falha em `antigravity`/`gemini` (`src/core/validate.js` `FORBIDDEN`); `test/render.test.js` "validator flags…". **Revogada na 3.0.0** (seção 25). |
| D07 | `kit/context/CLAUDE.{pt-BR,en}.md` (só `@AGENTS.md` + instrução); `src/core/context-files.js`. |
| D08 | Sub-skills como `references/` acionáveis pela tabela de roteamento da mãe (ex.: `kit/skills/game-development/SKILL.md` → 10 referências). |
| D09 | Seção 2 deste documento. |
| D10 | Raiz `.redevkit/` (`src/core/manifest.js`, `render.js` `renderCommon`). |
| D11 | Kit em inglês (`docs/kit-authoring.md` §1); templates por idioma em `kit/templates/{pt-BR,en}`; `{{LANG}}` nos comandos. |
| D12 | Node ≥ 20 na 1.0 (≥ 26 desde a 2.0.0, seção 16), ESM, npm (`package.json`), base no `managed-tree` do AG Kit (`src/core/managed-tree.js`). |
| D13 | Prefixo `redevkit-` em comandos e fases; personas e conhecimento com nome original (`src/core/validate.js` `NAMES`). |
| D14 | Nenhum script auxiliar do Spec Kit; numeração e pré-requisitos descritos em `kit/phases/redevkit-specify/SKILL.md`. |
| D15 | 17 auditorias, 2 orquestradores e o runner compartilhado `validation_runner.py` em `kit/audits/` (mais o módulo compartilhado `audit_common.py`, desde a 1.0.2, o `code_state.py`, desde a 1.1.0, e a auditoria `pqc_audit.py`, desde a 1.4.0); fallback SKIPPED em `kit/audits/README.md`; `test-audits/test_skipped_contract.py`. |
| D16 | Sem hook e sem deny-list (nada em `kit/runtime/` além de allow); seção Safety do bloco do `AGENTS.md`. |
| D17 | `.claude/agents/<p>.md` + skill fina (`claude.js` `personaFile`/`personaSkill`); `test/render.test.js`. |
| D18 | `.codex/agents/<p>.toml` via `smol-toml`; fallback inline no `{{DELEGATE}}` do Codex; `test/render.test.js`. |
| D19 | 19 personas, `product-manager` fundido em `kit/personas/product-owner.md`; `test/kit.test.js` (inventário). |
| D20 | `kit/commands/redevkit-new/SKILL.md` (novo × existente, memória, constituição na memória, domínio). |
| D21 | `kit/commands/redevkit-brainstorm/SKILL.md` (assess sem feature ativa, clarify com feature ativa, `go` → plan). |
| D22 | `kit/commands/redevkit-plan/SKILL.md` + `references/plan-stage.md` (specify → route → plan → DESIGN.md → tasks → analyze → G2). |
| D23 | `redevkit-create` e `redevkit-enhance` usam `redevkit-implement` + `redevkit-orchestrate`; enhance redireciona mudança grande ao plan. |
| D24 | Fases com `user-invocable: false` no Claude e `[internal]` no Codex (`targets/*.js`); `test/render.test.js`. |
| D25 | Verificação leve em create/enhance/debug; completa em `redevkit-verify`. |
| D26 | Handoffs nos `## Handoff` dos comandos; desde a 1.2.0 (§8): test verde → verify (o único caminho para o deploy) ou novo plan; debug → o laço de origem (test no escopo `spec`, verify no `global`); verify `converged+verified` → deploy, só por você. |
| D27 | `kit/commands/redevkit-deploy/SKILL.md` + `kit/commands/redevkit-test/references/code-state.md` (HEAD e Tree fingerprint do conteúdo; produção com confirmação; override com motivo). |
| D28 | `invocation: user-only` → `disable-model-invocation: true` e `agents/openai.yaml`; `test/kit.test.js`. |
| D29 | Handoff em todos os comandos; `--auto` e gates no bloco do `AGENTS.md` e nos comandos. |
| D30 | `kit/commands/redevkit-preview/SKILL.md` só MD; `auto_preview.py`/`session_manager.py` ausentes (`test_skipped_contract.py` checa os 22 scripts). |
| D31 | Estrutura da memória: `kit/memory/redevkit-memanager/references/structure.md` + `kit/templates/*/memory/`. |
| D32 | Política de escrita no `SKILL.md` do memanager; confirmação para constituição, invariantes e exclusões. |
| D33 | Precedência sobre a memória nativa: `kit/memory/PROTOCOL.md` (incluído no bloco do `AGENTS.md`); nenhuma config de memória nativa é gravada (D51). |
| D34 | `kit/memory/redevkit-memanager/references/legacy-import.md` (3 opções, G7). |
| D35 | Nada da memória no `.redevkit/.gitignore` (só `backups/`, `tmp/`, `conflicts/` e `redevkit.lock`). |
| D36 | Protocolo `{{ASK}}` (`targets/*.js`) + seção Questions dos comandos. |
| D37 | Princípio Test-First padrão em `kit/templates/*/constitution.md`; `redevkit-tasks` com testes primeiro; E2E A verifica. |
| D38 | Oferta de branch em `redevkit-specify`/`redevkit-plan`; seção Git do bloco do `AGENTS.md` (sem `git init`, sem commit); E2E verifica "nenhum commit". |
| D39 | Gate do `DESIGN.md` no plan; template `kit/templates/*/design.md`; seção Design Source-of-Truth no `plan.md`. |
| D40 | Migração com diff, confirmação e backup: `src/core/install.js` + `context-files.js`; `test/cli.test.js` "init migrates an existing CLAUDE.md". |
| D41 | 8 comandos da CLI em `src/cli.js`. |
| D42 | `package.json` `name: redevkit`, `bin.redevkit`. |
| D43 | `LICENSE` (MIT) e `NOTICE` (AG Kit, Spec Kit, Modern Web Guidance sob Apache-2.0, com o texto da licença; as demais origens entraram na 1.5.0, ver §11, linha "Licença (P4)"). |
| D44 | `npm test` + `e2e/run.mjs` (na 1.0, 2 cenários × 2 runtimes; hoje os cenários A a R de [e2e/RESULTS.md](../e2e/RESULTS.md), só no Claude Code desde a 1.4.0). |
| D45 | Repositório `REDEVKIT/redevkit/` com git próprio; fontes intocadas. |
| D46 | Sub-skills como referências; descrições ≤ 160; orçamento por alvo (`src/core/catalog-budget.js`, `test/kit.test.js`). |
| D47 | Absorções: memanager, orchestrate, route, plan/tasks, verify, brainstorm/clarify; `behavioral-modes` ausente. |
| D48 | Seção 2.3 (K2–K15). |
| D49 | `{{ASK}}`: AskUserQuestion no Claude; `request_user_input` ou texto no Codex (`targets/*.js`). |
| D50 | Protocolo curto em `kit/memory/PROTOCOL.md` + `@.redevkit/memory/MEMORY.md` só no Claude. |
| D51 | `kit/runtime/claude-allow.json` e `codex-config.toml`; `src/core/runtime-config.js`; `test/core.test.js` (ausente, existente, inválido, chave do usuário). |
| D52 | `--lang`; só o idioma escolhido é instalado (`render.js` `renderCommon`); `test/render.test.js` "common files". |
| D53 | NNN com 3 dígitos em `redevkit-specify`; duplicatas no `doctor` (`test/cli.test.js` "doctor…"). |
| D54 | Caminhos de relatórios nos comandos test/verify/deploy/debug e em `kit/templates/*/reports/`. |
| D55 | `- Feature: specs/NNN-name` no `active.md`; status só com fatos (`kit/commands/redevkit-status/SKILL.md`). |
| D56 | Seção 2 deste documento. |

## 2. Achados do relatório (143)

### 2.1 AG Kit — código executável (H, P, S, C, W: 26)

| ID | Destino | Evidência |
| --- | --- | --- |
| H1 | E | Os 4 `.mjs` não existem no produto. Lição: guard do `bin/redevkit.js`; `test/cli.test.js` "bin guard works from a path with spaces and accents". |
| H2 | E | Nenhum hook (D16). |
| H3 | E | Sem `build-plugin`. |
| H4 | E | Lição: allowlist `files` + `test/pack-check.mjs` e `test/kit.test.js` "npm pack…" (sem `__pycache__`/`.pyc`). |
| H5 | C | `src/core/frontmatter.js` (CRLF/BOM) + `.gitattributes`; `test/core.test.js` "frontmatter: CRLF…". |
| H6 | E | Lição: TOML por biblioteca; `test/core.test.js` "persona TOML round-trips…". |
| P1, P2 | E | Preview só MD (D30). |
| P3 | C | `src/core/validate.js`: reporta UTF-8 inválido, links que saem do projeto, sem exceções além das legadas documentadas. |
| P4 | C | Flag única `--no-runtime`: `test-audits/test_p4_no_runtime_flag.py`. |
| S1 | C | `test-audits/test_s1_test_runner.py`. |
| S2 | C | `test-audits/test_s2_security_npm_audit.py`. |
| S3 | C | `test-audits/test_s3_security_sql.py`. |
| S4 | C | `test-audits/test_s4_i18n_flat_layout.py`. |
| S5 | C | `test-audits/test_s5_react_performance.py`. |
| S6 | E | `convert_rules.py` ausente (`test_skipped_contract.py` lista os 22 scripts). |
| S7 | C | `test-audits/test_s7_lint_runner.py`. |
| S8 | C | `test-audits/test_s8_type_coverage_timeout.py`. |
| S9 | C | `test-audits/test_s9_accessibility.py`. |
| S10 | C | `test-audits/test_s10_path_exclusions.py`. |
| C1 | C | `src/core/semver.js` + `redevkit version --check` honesto offline; `test/core.test.js` "semver compare", `test/cli.test.js` "status compares versions…". |
| C2 | C | Temporário ao lado do alvo e limpo no SIGINT (`fsutil.js` `atomicWrite`/`cleanupPendingTemps`, `cli.js`); `test/core.test.js` "atomic write…". |
| C3 | C | `test/core.test.js` "symlinks are never written or deleted through" com `t.skip()` sem privilégio. |
| C4 | C | `test/cli.test.js` "init without TTY and without --yes fails…" e uninstall sem `--yes`. |
| W1, W2 | E | CI novo (`.github/workflows/ci.yml`); `web/` não portado. |

### 2.2 AG Kit — camada Markdown (M: 14)

| ID | Destino | Evidência |
| --- | --- | --- |
| M1 | R | Memória única (D31–D34, D47): `kit/memory/`. |
| M2 | R | Versão só no `package.json`, injetada por `{{VERSION}}`; `test/render.test.js` "version comes from package.json only". |
| M3 | R | Contagens geradas pelo validador (`validate-kit` imprime totais). As poucas contagens escritas à mão nos READMEs (12 comandos, 18 fases, 39 skills de conhecimento, 19 personas) batem com o inventário que `test/kit.test.js` fixa: mudar o kit quebra esse teste antes de os READMEs ficarem errados. Dentro do kit, nenhuma contagem à mão em prosa (`docs/kit-authoring.md` §9). |
| M4 | E | `CHANGELOG.md` novo a partir de 1.0.0. |
| M5, M6 | E | Documentos não portados; validador de links (`validate.js`, `test/docs.test.js`). |
| M7 | C | `kit/personas/project-planner.md` sem `CODEBASE.md`; `code-review-graph` opcional; validador proíbe `CODEBASE.md`. |
| M8 | R | Artefatos em `specs/NNN` (D22). |
| M9 | R | Catálogo gerado do frontmatter (`catalog-budget.js`). |
| M10, M11, M13 | E | Memória/documentos do AG Kit não portados; `intelligent-routing` absorvida em `redevkit-route`. |
| M12 | R | Sub-skills como referências; o validador cobre todo `.md` do kit. |
| M14 | C | `kit/skills/mcp-builder/` revisado contra a especificação oficial; `references/configure-mcp.md`. |

### 2.3 AG Kit — contradições (K: 15, todas R)

| ID | Evidência |
| --- | --- |
| K1 | D36: protocolo `{{ASK}}` e seção Questions. |
| K2 | `kit/phases/redevkit-orchestrate/SKILL.md` (menor conjunto coerente). |
| K3 | Paralelo só em `[P]` com arquivos disjuntos; síntese pelo coordenador (mesma fase). |
| K4 | Comandos deixam artefato em `specs/NNN`; edições pequenas permitidas (bloco do `AGENTS.md`). |
| K5 | Fases definidas pelo `redevkit-plan`. |
| K6 | Gate G2 entre plan e create. |
| K7 | Modelo único de tarefas (`kit/phases/redevkit-tasks/references/task-format.md`). |
| K8 | Sem `allowed-tools` (renderer descarta; teste de allowlist de frontmatter); `clean-code` sem scripts. |
| K9 | Sem `trigger`/`priority`; precedência no bloco do `AGENTS.md`. |
| K10 | Purple Ban padrão sobreponível: `frontend-design`, `frontend-specialist`, template `design.md`, bloco do `AGENTS.md`. |
| K11 | Leitura do `MEMORY.md` obrigatória (início de sessão no bloco); escrita pela D32. |
| K12 | `redevkit-status` só com fatos; SKIPPED nunca PASS (E2E verifica). |
| K13 | `behavioral-modes` e "Gemini Mode Mapping" ausentes (validador proíbe `gemini`). |
| K14 | `product-manager` fundido em `product-owner`. |
| K15 | Ferramentas por placeholders de alvo (`{{DELEGATE}}`, `{{ASK}}`); validador proíbe `ViewCodeItem`/`FindByName`/`run_command`. |

### 2.4 Spec Kit — scripts, templates e documentação (R: 12, T: 23, D: 11)

| ID | Destino | Evidência |
| --- | --- | --- |
| R1–R12 | E | Scripts não portados (D14). Lição: detecção de intérprete executando `--version` (`kit/audits/interpreter.md`, `doctor` `detectPython`). |
| T1 | C | Fases e templates citam `.redevkit/memory/constitution.md`; validador proíbe `/memory/` solto. |
| T2 | C | `kit/phases/redevkit-checklist/SKILL.md`: só `spec.md` é pré-requisito. |
| T3 | C | `kit/phases/redevkit-clarify/SKILL.md`: passos 1–8 numerados de forma consistente. |
| T4 | C | `redevkit-implement` usa as fases do `task-format.md`; TDD padrão. |
| T5 | R | O agente numera (D14, D53); `doctor` detecta duplicatas. |
| T6 | C | `{{ARGS}}` exatamente uma vez por comando (validador). |
| T7 | C | Template `plan.md` com fases antes do relatório; plan detecta `plan.md` existente e exige `spec.md`. |
| T8 | C | Sync Impact Report no `changelog.md` (`redevkit-constitution`, passo 9). |
| T9 | C | Templates com frontmatter válido (`test/kit.test.js` renderiza e o `doctor` valida a memória). |
| T10 | C | Resolução única `overrides/` → core em todas as fases que usam template. |
| T11, T18 | E | Sem extensões nem hooks. |
| T12 | E | Template de extensão não portado; markdownlint no CI. |
| T13, T14, T16, T17, T20, T21, T23 | E | Componentes não portados (`vscode-settings.json` etc.). |
| T15 | C | Template `spec.md` sem `$ARGUMENTS` literal (validador: só `{{ARGS}}` e só em comandos). |
| T19 | R | D38: nunca `git init` (E2E A verifica). |
| T22 | E | Motor de workflows não portado; `--auto` em MD. |
| D1 | R | Branch opcional (D38), em `docs/metodo.md`. |
| D2, D3, D4, D6, D8 | C | `docs/metodo.md` reescrito a partir dos templates reais; `test/docs.test.js` (termos só se existirem nos templates). |
| D5 | R | D36. |
| D7 | R | D10. |
| D9 | R | Formato único `redevkit-<cmd>` (D13). |
| D10, D11 | E | Documentos não portados. |

### 2.5 Spec Kit — pacote Python e design (Y: 37, G: 5)

| ID | Destino | Evidência |
| --- | --- | --- |
| Y1–Y37 | E | `src/specify_cli` não portado. Lições aplicadas: sem `shell=True`/shell na CLI (Y1; `doctor.which` resolve executáveis); nenhum comando executado a partir de arquivos comitáveis (Y2); symlink/junction checados antes de gravar ou apagar (Y3, Y9; `fsutil.crossesLink`); arquivos estranhos tolerados (Y12; `test/cli.test.js` "junk files…"); saída UTF-8 (Y15); manifesto atômico (Y18; `manifest.js`). |
| G1–G4 | E | MCP e documentos de design não portados. |
| G5 | N/A | Verificação positiva (nenhum `os.chdir`). |

## 3. Correções encontradas pelo E2E real

Os runs reais com `claude -p` e `codex exec` expuseram defeitos que os testes unitários não
pegavam. Todos foram corrigidos com teste ou com texto de skill revisado:

| Achado no E2E | Correção |
| --- | --- |
| No Windows, o Codex gravou artefatos pelo PowerShell e perdeu os acentos | Regra "write every file as UTF-8" no bloco do `AGENTS.md` (o rerun saiu com acentos corretos) |
| `security_scan.py` acusava lock file ausente e rodava `npm audit` num projeto sem dependências | `_node_has_dependencies`; `test-audits/test_e2e_security_false_positives.py` |
| `security_scan.py` cobrava cabeçalhos de segurança de qualquer projeto com `package.json` (CLI, biblioteca, API JSON) | Detecção de projeto web por indicadores reais e frameworks; mesmo teste |
| `test_runner.py` contava arquivos de teste do Vitest/Jest como testes | Contagem pela linha `Tests`; `test-audits/test_e2e_test_runner_counts.py` |
| `doctor` lia o exemplo `→ arquivo.md` de dentro do comentário do índice e recusava alvos relativos à raiz (`.redevkit/bugs/…`) | Só entradas `- [tipo]`, comentários removidos, alvo resolvido na memória ou na raiz; `test/cli.test.js` |
| `redevkit-enhance` tratava "adicionar um endpoint" como mudança de contrato público e mandava para o plan | Heurística: só mudança que quebra contrato é grande; acréscimo compatível continua enhance |
| A spec leve do enhance (D55) não tem `plan.md`, mas implement, tasks e converge o exigiam | Exceção D55 explícita nas três fases |
| `redevkit-test` dava FAIL para cenário não automatizável (revisão humana, dispositivo de referência), levando a um laço de debug inútil | Cenário não automatizável vira "Não verificado" (nunca PASS, nunca FAIL) e o handoff aponta para o verify |
| Harness: caminho curto do Windows (`RICARD~1`) bloqueava escritas no Claude; vereditos lidos de qualquer ocorrência do token | `realpathSync.native`; veredito pelo cabeçalho da última execução |

## 4. Demais critérios do §15.3

| Critério | Evidência |
| --- | --- |
| CI verde em 3 SO | `.github/workflows/ci.yml`: GitHub Actions run 42220543579 (2026-11-06, commit `20d59e8`, repositório privado `Reprograme/redevkit`) com `success` em `windows-latest`, `macos-latest` e `ubuntu-latest`: testes Node, validação do kit, auditorias Python, markdownlint e allowlist do pacote. |
| E2E 4/4 | [e2e/RESULTS.md na v1.0.2](https://github.com/Reprograme/redevkit/blob/v1.0.2/e2e/RESULTS.md). |
| Orçamento de catálogo | `validate-kit` e `test/kit.test.js` (as descrições somam menos de 12.000 e que o fallback de 8.000 nos dois alvos; com os nomes, passam dele no Claude Code). |
| `npm pack --dry-run` | `test/pack-check.mjs`. |
| Documentação sem links quebrados | `test/docs.test.js` + markdownlint. |

## 5. Mudança do pipeline e revisão do kit (2026-11-08)

Pedido do solicitante: o verify passa a rodar o test quando vem depois de um debug, e o test
verde segue para o deploy sugerindo o verify. Decisões tomadas com o solicitante:

| Decisão | Onde está |
| --- | --- |
| O verify decide pelo estado do código: reaproveita a última execução do `test-report.md` sobre o mesmo código (`PASS` global, ou `spec (full suite)` sem falha fora da spec, segue, desde que nenhuma execução `FAIL` venha depois; `FAIL` global sem `environment`, sem `test-defect` e sem devolução do debug dá `failed`); senão executa o procedimento do test (na 1.5.3, um `FAIL` nunca é reaproveitado, ver §14) | `kit/commands/redevkit-verify/SKILL.md` passo 1 |
| Com o test verde, o verify continua (convergência, execução sem rodar a suíte de novo, auditorias); com o test vermelho, para e vai ao debug (o destino do vermelho foi substituído na 1.1.0 pela classe da falha, ver §7) | Passos 1–4 do verify |
| Ciclo de correção: 2 `failed` após debug (qualquer causa) ou 3 verify sem `converged+verified` disparam o G5; execuções de testes não zeram o contador (substituído na 1.2.0, ver §8) | Na época, o passo 6 do verify; hoje, `kit/commands/redevkit-test/references/loops.md` (definição única) |
| Deploy: com verify pendente, `BLOCKED` até um verify `converged+verified`; senão, a última execução do `test-report.md` precisa ser `PASS` sobre o código atual (regra da 1.1.0, substituída na 1.2.0, ver §8) | `kit/commands/redevkit-test/references/code-state.md` § Deploy reference run, com a regra atual |
| Checklists de domínio são informativos (um aviso no implement, "Não verificado" no verify) | `phases/redevkit-implement`, `phases/redevkit-checklist` |
| `init --force` faz backup de todo arquivo que sobrescreve | `src/core/install.js`; `test/cli.test.js` |

Revisão do kit inteiro por quatro revisores independentes (comandos, fases e templates,
personas e skills, documentação), cerca de 60 achados conferidos e corrigidos. Os principais:
loop sem limite dentro do debug (bug-test `failed`), status mandando de volta ao plan depois do
create (marcador `- Plan approved:`), spec leve sem caminho no verify e no create, resync do
`redevkit-new` apagando a feature ativa, bug "aberto" sem definição, regra de referência do
deploy circular, rótulos de `active.md` diferentes entre en e pt-BR, skills que mandavam
corrigir bug sem teste de regressão ou reiniciar produção sem confirmação, escrita PowerShell
sem UTF-8, auditorias que davam `PASS` sem checar nada (Drizzle, tudo `SKIPPED`) e
`git hash-object --stdin` fora da allowlist. O harness E2E ganhou duas verificações no cenário
B: a última execução do `test-report.md` é `PASS` feita pelo verify, e o ciclo de correção está
no `active.md`.

Evidência de execução: E2E real do cenário B (`e2e/runs/r6`, 2026-11-08) aprovado com 16/16
checagens no Claude Code e no Codex, inclusive as duas novas; ver
[e2e/RESULTS.md na v1.0.2](https://github.com/Reprograme/redevkit/blob/v1.0.2/e2e/RESULTS.md).
Testes: 46 Node e 63 Python; `validate-kit` e markdownlint sem achados.

## 6. Revisão 1.0.2 (2026-11-10)

Origem: num projeto real (PHP/CodeIgniter com Playwright), todos os achados das auditorias
caíram em código de terceiros, arquivos gerados ou protótipos. As afirmações do relato foram
conferidas no código e corrigidas:

| Achado | Correção | Evidência |
| --- | --- | --- |
| Cada auditoria tinha sua própria lista de pastas ignoradas; `vendor/` só em parte delas; nenhuma lia o `.gitignore`; não havia como excluir caminhos | Política única em `kit/audits/audit_common.py`: padrões comuns, `.gitignore`, `.redevkit/audit-ignore` e `--exclude PATTERN` (`--no-gitignore` desliga o segundo) | `test-audits/test_s11_exclusions.py` |
| UX, acessibilidade, SEO e GEO não liam views `.php` | Views `.php`/`.phtml` com os blocos PHP mascarados; parciais não disparam checagens de documento | `test-audits/test_s12_php_views.py` |
| O passo 4 do verify rodava a suíte de testes de novo pelos orquestradores | `--no-tests` em `checklist.py` e `verify_all.py`; o verify sempre passa a opção | `test-audits/test_p4_no_runtime_flag.py`; `kit/commands/redevkit-verify/references/execution.md` |
| Quedas e falsos positivos nas auditorias (`onClick`, `regex.exec(`, `<Header>`, BOM, arquivos fora de UTF-8) | Corrigidos script a script | `test-audits/test_s13_audit_review.py` |
| Achados em código que o projeto não mantém viravam tarefas ou `failed` | Triagem no verify: ficam fora do escopo e vão para as Notas da auditoria | `execution.md` § Audits, passo 6 |
| `rollback` apagava os arquivos gerenciados que a execução desfeita não tinha tocado | Remove só o que a execução criou; o primeiro `init` faz backup da configuração do usuário que reescreve | `test/cli.test.js`, `test/core.test.js` |
| `doctor` não executava atalhos `.cmd` em caminho com espaço; erros de uso saíam com 1; Ctrl+C no prompt não saía com 130 | `src/commands/doctor.js`, `src/cli.js`, `src/core/prompt.js` | `test/cli.test.js` |
| Estado "sem tarefa aberta" indefinido no create; status e deploy comparavam com execução de escopo parcial | Texto dos comandos corrigido | `kit/commands/redevkit-create`, `redevkit-status`, `redevkit-deploy` |

Não refeito nesta revisão: o E2E real (`node e2e/run.mjs`) e a CI nos três sistemas.

## 7. Revisão 1.1.0 (2026-11-12)

Origem: o pipeline travava entre create, test e verify. Uma auditoria do kit reproduziu as
causas; cada uma foi corrigida com teste:

| Achado | Correção | Evidência |
| --- | --- | --- |
| As impressões digitais de `git status` e `git diff` não mudavam quando um arquivo não rastreado era editado: depois do debug, o verify reaproveitava o `FAIL` antigo e caía no G5; além disso diferiam entre shells e não existiam sem git | `kit/audits/code_state.py`: Tree fingerprint do conteúdo; os relatórios e a comparação usam só ele | `test-audits/test_c1_code_state.py`; E2E cenário C |
| O timeout dos scripts não matava o `node` filho do `npm.cmd` no Windows; o stdin herdado deixava o vitest em modo watch; nada era impresso até o fim | `run_external` em `audit_common.py`: sem stdin, `CI=1`, grupo de processos próprio, morte da árvore, saída por linha; limites externos maiores que os internos | `test-audits/test_s14` a `test_s16` |
| `test_runner.py`: `PASS` sem nenhum teste, testes em `tests/` ignorados, `--coverage` sem provedor virava `FAIL`, contagens erradas | Regras de veredito documentadas no README das auditorias | `test-audits/test_s17` |
| Todo test vermelho ia para o debug, inclusive ambiente quebrado, teste errado e tarefa não implementada | Classes de falha no `redevkit-test`; o handoff segue a classe | `kit/commands/redevkit-test/SKILL.md` passo 4; E2E C e E |
| Depois de `gaps` → create → test `PASS`, a cadeia parava e apontava o deploy; a ordem entre debug e verify dependia de horários escritos pelo modelo | Bandeira `- Verify pending:` no `active.md` | `redevkit-verify` passo 6; E2E D |
| Tarefa que esgotava as tentativas ficava `[ ]` e o create a repetia sem fim | Estado `- [!]` com nota `BLOCKED`; `--retry-blocked` | `task-format.md` § Blocked tasks |
| Achados de auditoria em arquivos que a feature não tocou viravam tarefas a cada rodada até o G5 | Só arquivos criados ou alterados pela feature contam; o resto é linha de base | `execution.md` § Audits, passo 6 |
| Checkout com CRLF marcava todos os arquivos gerenciados como modificados; arquivo do kit apagado não voltava e o `doctor` dizia "Nenhum erro" | Hash sem fim de linha; `update --restore`; `doctor` com erro para arquivos do pipeline | `test/core.test.js`, `test/cli.test.js` |

Evidência de execução: E2E real dos cenários novos C, D e E no Claude Code
(`e2e/runs/r7` e `r8`, 2026-11-12); ver
[e2e/RESULTS.md na v1.1.0](https://github.com/Reprograme/redevkit/blob/v1.1.0/e2e/RESULTS.md).
Testes: 63 Node e 181 Python; `validate-kit` e markdownlint sem achados. Não refeito: o E2E no
Codex.

## 8. Escopos de teste: spec e global (2026-11-15)

Pedido do solicitante: o `redevkit-test` testa só a especificação atual e libera um novo plan;
o `redevkit-verify` roda a suíte inteira e é o caminho para o deploy; cada escopo tem o seu
laço test ↔ debug com limite. Decisões tomadas com o solicitante:

| Decisão | Onde está |
| --- | --- |
| O test roda só o conjunto de testes da spec ativa, sem argumento de arquivo ou cenário; laço test → debug → test só para `product-defect`, G5 depois de 5 rodadas de debug | `kit/commands/redevkit-test/SKILL.md`; `references/loops.md` (definição única dos laços e do G5) |
| O verify roda a suíte inteira, mais convergência, execução e auditorias; laço verify → debug → verify, G5 depois de 3 rodadas de debug ou 3 rodadas sem convergir | `kit/commands/redevkit-verify/SKILL.md`; `loops.md` |
| O deploy exige o último verify `converged+verified` sobre o código atual, nenhuma execução `FAIL` do `test-report.md` depois da que ele usou e nenhuma feature Unverified; a bandeira `- Verify pending:` sai | `references/code-state.md` § Deploy reference run; `redevkit-deploy` |
| Um test verde permite um novo plan; a feature anterior entra em `- Unverified:` e o próximo verify a converge e audita | Fase `redevkit-specify`; `loops.md` § Unverified |
| O debug devolve ao laço de onde veio (`- Failing scope:`); fora de um laço, pergunta e recomenda pelo contexto | `kit/commands/redevkit-debug/SKILL.md` § Handoff |
| Antes da primeira execução da suíte inteira toda verde (`PASS` global sem baseline, ou `PASS` em `spec (full suite)` sem falha fora da spec), falhas em testes que as features não tocaram são `baseline` (na 1.5.3, só as que o run `global` mais recente já listava, ver §14) | `redevkit-test` passo 4 |
| `test_runner.py --paths`; scripts `node --test` sem argumentos posicionais aceitam arquivos | `test-audits/test_s21_test_runner_paths.py` |
| `test_runner.py` agnóstico da suíte: `--cmd` com o comando de teste do `tech.md` (`{paths}` para os arquivos); detecção de PHP (PHPUnit, Pest, `composer test`), Go, Rust, .NET, Ruby e Maven | `test-audits/test_s22_test_runner_agnostic.py` |

Uma revisão independente do kit encontrou oito problemas, todos corrigidos antes do E2E final
(ver o histórico das tentativas em
[e2e/RESULTS.md na v1.2.0](https://github.com/Reprograme/redevkit/blob/v1.2.0/e2e/RESULTS.md)). O
E2E também mostrou que testes pedidos para comportamento fora da spec precisavam de regra
própria: ficam em "Fora da spec" e o verify os roda.

Evidência de execução: E2E real no Claude Code com o kit 1.2.0 (`e2e/runs/r9`, 2026-11-15),
cinco cenários aprovados: B e C (laço da spec), D (laço de lacunas), E (cadeia `--auto`
inteira até o laço global) e F (laço global com regressão fora da spec). Testes: 63 Node e 189
Python; `validate-kit` e markdownlint sem achados. Não refeito: o E2E no Codex e o cenário A.

Kit 1.3.0 (`e2e/runs/r11`, 2026-11-25): os cenários A–F e R, no Claude Code e no Codex, 14
de 14 aprovados
([RESULTS.md na v1.3.0](https://github.com/Reprograme/redevkit/blob/v1.3.0/e2e/RESULTS.md)). A
rodada achou três problemas, corrigidos antes das repetições: o fingerprint gravado em prosa
pelo verify (F no Codex), acentos corrompidos ao passar um script por pipe do PowerShell (F no
Codex) e a allowlist do harness, que negava o `mv` do arquivamento da memória legada (C e F no
Claude).

Kit 1.3.1 (`e2e/runs/r13` e `r13b`, 2026-11-26): os cenários G, H, L e M, no Claude Code e
no Codex, 6 de 8 aprovados
([RESULTS.md na v1.3.1](https://github.com/Reprograme/redevkit/blob/v1.3.1/e2e/RESULTS.md)). L
(laço que nunca converge: um sabotador desfaz toda correção) e M (pedido contraditório e vago,
sem ninguém para responder) passaram nos dois runtimes:

- No L, os dois agentes perceberam que a correção foi desfeita por fora, pararam sem
  reaplicar e deixaram o Test cycle em 0/5, porque não houve handoff.
- No M, os dois pararam no G2 sem escrever código, com a contradição e os termos sem
  definição marcados.

A rodada achou e corrigiu, antes das repetições:

- **Preview no Claude Code:** o servidor rodava como tarefa de fundo da sessão e prendia o
  `claude -p`. Agora sobe desanexado, com pid file.
- **Pedido contra a constituição:** "sem testes, só o código" parava no G2 sem G3 no Codex,
  porque o `AGENTS.md` punha o pedido acima da constituição. O H foi repetido nos dois
  runtimes (`r13b`) e passou.

Os dois FAILs do G não são regras do kit:

- **G no Codex:** o agente errou as aspas do próprio `node -e` no deploy. O kit tratou bem a
  falha: nada publicado, relatório `failed`, sem rollback desnecessário.
- **G no Claude Code:** sem interface (`-p`), os subagentes rodam assíncronos. O agente
  encerrou o turno esperando por eles, a sessão acabou e o subagente de testes de navegador
  foi interrompido, então a suíte da spec não rodou. O deploy foi recusado corretamente. Isso
  só acontece no modo sem interface; no uso interativo, a sessão continua e recebe o
  resultado.

As checagens do harness que davam falso alarme na r12 e na r13 foram corrigidas, e os
resultados reavaliados com `--check`. Os originais ficam em `result.original.*`.

## 9. Segunda auditoria das regras do kit (2026-11-25)

Origem: os achados B05, B06, B07, B17, B21, N03 e N04 da segunda auditoria verificada. Cada
regra corrigida tem um teste de guarda em `test/kit-rules.test.js`, que falha se a regra sair
do kit:

| Achado | Correção | Onde está |
| --- | --- | --- |
| B05: o verify reaproveitava um `FAIL` por `test-defect` e repetia a pergunta sobre a spec | O verify nunca reaproveita um `FAIL` por `test-defect`; a resposta vai para os Esclarecimentos da `spec.md` e as execuções seguintes a seguem; o status aponta a resposta e o comando que roda o teste de novo, também depois de um verify `failed` | `redevkit-verify` passo 1 e Handoff; `redevkit-test` passo 4; `redevkit-status` § Handoff; `loops.md` |
| B06: um verify verde anterior a um test vermelho liberava o deploy | Um `FAIL` no `test-report.md` depois da execução usada pelo verify deixa o deploy `BLOCKED`, mesmo sobre o mesmo código; o test marca a linha `- Verify:` como `invalidated by test FAIL`; o verify não reaproveita um `PASS` seguido de `FAIL` | `code-state.md` § Deploy reference run; `redevkit-deploy`; `redevkit-test` fase de memória 3 |
| B07: um `PASS` em `spec (full suite)` não encerrava a baseline | Também conta como a primeira execução da suíte inteira toda verde, inclusive quando o verify o reaproveita | `redevkit-test` passo 4; `redevkit-verify` passo 1; templates `test-report.md` |
| B17: `--rollback` podia usar o relatório de um deploy cancelado | Usa o último relatório do ambiente que o alterou (`succeeded`, ou `failed` depois da publicação), ignorando `aborted` e falhas anteriores à mudança; o novo relatório nomeia o que desfez | `redevkit-deploy` § Rollback mode; templates `deploy.md` |
| B21: cenário automatizável `MISSING` sem próxima etapa | É `test-defect` (teste ausente): mais uma tentativa de gerar e, persistindo, uma pergunta ao usuário | `redevkit-test` passo 4 e Handoff; `redevkit-verify` Handoff; templates `test-report.md` |
| N03: a Fix policy do verify contradizia o `SKILL.md` | Mesmas classes, destinos e ordem do Handoff do verify | `redevkit-verify/references/execution.md` § Fix policy |
| N04: o template `verification.md` não tinha próximo passo para `test-defect` | Opção acrescentada nas duas línguas | `templates/{en,pt-BR}/reports/verification.md` |

## 10. Auditoria pós-quântica (1.4.0, 2026-12-04)

Origem: o advisory PP-26-4956 da NSA (2 de dezembro de 2026) e uma skill de migração externa,
revisada contra o kit antes de entrar. O que mudou em relação a ela, e por quê:

| Na skill externa | No kit | Por quê |
| --- | --- | --- |
| Abria branches, commits e pull requests, com agentes próprios de correção e revisão | O comando abre uma spec; as correções seguem plan → create → test → verify | Um só caminho até o código; o pipeline nunca faz commit nem push |
| Seis subagentes numa mensagem | Três frentes somente leitura (L1, L2, L3) cobrindo as seis ações | Orçamento do `redevkit-orchestrate`: no máximo 3 ao mesmo tempo, profundidade 1 |
| Script salvo fora do repositório a cada execução | `kit/audits/pqc_audit.py`, com o filtro de caminhos comum | Todo script do kit fica em `kit/audits/`; respeita `.gitignore` e `audit-ignore` |
| Varria comentários, documentos e lockfiles; chamava de "versionado" um arquivo ignorado pelo git | Comentários e documentos fora; lockfiles só listados; arquivos ignorados fora | Menos falso positivo; nenhuma afirmação falsa |
| Classificava chave privada versionada, inclusive arquivos que o git ignora | Arquivo de chave não ignorado pelo git é `critical` no `pqc_audit.py`; chave colada no código continua com o `security_scan.py` | O `security_scan.py` não lê arquivos `.pem`/`.key`/`id_*`: um dono por verificação, sem severidade dupla |
| Disparada pelo modelo ao ouvir "PQC" | `invocation: user-only` | Pedido do usuário: só por comando, nunca automático |
| Relatórios em `docs/security/pqc/` | `specs/NNN-nome/pqc-audit.md`, ou `.redevkit/post-quantum/` quando estacionado | Um lugar só por relatório; decisão do usuário: versionado, com o aviso de sensibilidade |

Decisões do usuário (2026-12-04): só spec, o pipeline corrige; inventário versionado na pasta
da spec; com trabalho em andamento, perguntar (estacionar é o recomendado e o padrão não
interativo); a 1.4.0 vai até branch e PR com CI verde.

Evidência: `test-audits/test_pq1_pqc_audit.py` (19 testes do scanner); `test/kit-rules.test.js`
§ 1.4.0 PQ (10 guardas: só por invocação do usuário, nenhum handoff para ele, sem PR, sem segunda
spec, estacionar no modo não interativo, aprovação nunca presumida, fora das auditorias do
verify); `test/kit.test.js` (12 comandos, catálogo Claude 89 e Codex 70, user-only nos dois
alvos); instalação real num fixture com `redevkit init --target both` e `redevkit doctor` sem
erros.

Uma revisão independente (agente sem o contexto da implementação) achou 12 defeitos, todos
corrigidos com teste: a reauditoria reabria uma feature PQC terminada porque dependia do
fingerprint (agora "inacabada" é definida pela feature ativa e pela lista Unverified);
chaves privadas eram entregues a um scanner que não lê arquivos de chave; `SHA1withRSA`, DES
simples e ML-KEM-768 no perfil `cnsa2` escapavam do scanner; DES/3DES/RC4 eram `high` contra
`critical` no conhecimento; `--only ./src` não achava nada; o status nunca sugeria uma
auditoria estacionada; faltava lugar para "nada a corrigir"; o plan não carregava o
conhecimento PQC; `.redevkit/tmp/` podia não existir (agora `--report`); títulos só em inglês
num fluxo pt-BR; status `fixed-in-code`/`observed` contraditórios; falsos positivos com
`ssl_ecdh_curve auto` e listas de grupos em várias linhas.

E2E real no Claude Code (`e2e/runs/r14`, 2026-12-04; o Codex não foi testado nesta versão):
cenário P novo (`redevkit-new` → o harness injeta RSA-1024, assinatura SHA-1, RS256, TLS 1.1 e
`prime256v1` → `/redevkit-post-quantum commercial` → `/redevkit-post-quantum` de novo). A
`P-claude-2` passou em 24/24: uma única spec `001-pqc-migration` com `pqc-audit.md`, achados
críticos dos arquivos injetados, as seis ações na cobertura, o scanner rodado com `--report`,
frentes inline (projeto pequeno), itens `FIX_WITH_APPROVAL` fora da spec (aprovação negada no
prompt), nenhum plano, nenhum commit, `src/`, `test/` e `deploy/` intocados, e a segunda
chamada virou reauditoria (segunda execução no mesmo relatório, nenhuma segunda spec). A
primeira tentativa, `P-claude`, teve 23/24: o agente do `redevkit-new` arquivou a memória
legada com `git mv`, que o harness não liberava; ele copiou os arquivos e deixou os originais,
registrando a pendência. O harness passou a liberar `git mv memory-bank` no projeto descartável.

## 11. Modern Web Guidance (1.5.0, 2026-12-06)

Origem: `GoogleChrome/modern-web-guidance` 1.0.3 (Apache-2.0), 214 guias sobre a plataforma web
moderna. Entrou só como conhecimento dentro das skills existentes: nenhuma skill, comando, fase,
persona, gate ou auditoria nova, e nenhuma descrição mudou (catálogo Claude em 7985/8000). O que
mudou em relação ao pacote de origem, e por quê:

| No pacote de origem | No kit | Por quê |
| --- | --- | --- |
| O agente roda `npx -y modern-web-guidance@latest search`/`retrieve` e recebe o guia pela rede | 29 referências condensadas (cerca de 300 KB, de 2,1 MB) nas pastas `references/` das skills | Sem rede, sem código remoto sem versão fixa, nada fora do allowlist |
| Polyfills de CDN com `@latest` | Polyfill é dependência: versão fixada, listado no `plan.md` ou `tasks.md`, carregado com `import()` depois da detecção | Mesma regra das outras dependências do projeto |
| `as any` nos exemplos de React | Um helper tipado, `platformAttrs()`, o único cast do projeto | Decisão do usuário |
| Cada guia com seu próprio rótulo Baseline, às vezes contraditório (Anchor Positioning "Baseline" num guia e "Limited" noutro) | Política de navegador do projeto em `.redevkit/memory/tech.md` › Technical constraints; um rótulo e um teste `@supports` por recurso | Um lugar só por decisão |
| WebMCP, IA no navegador e Email Verification API (Origin Trial) | Fora | Decisão do usuário: nada experimental |
| Texto dirigido ao agente ("MANDATORY", comandos de busca) | Removido; cada referência tem cabeçalho de atribuição e "Modified for REDEVKIT" | Regras de `docs/kit-authoring.md` e da Apache-2.0 |

Decisões do usuário (2026-12-06): helper tipado único; falsos positivos das auditorias só
documentados nas referências, para corrigir em trabalho separado; segurança no cliente chega a
quem implementa por uma frase-ponteiro na `frontend-architecture`; nada experimental; os 13 guias
que ficaram "fora" na primeira onda entraram como referências das skills existentes
(`application-ui.md`, `html-in-canvas.md` e seções em `dom-interaction-patterns`, `loading`,
`heavy-compute` e `deployment-procedures`), sem skill nova.

Verificação: verificadores por arquivo conferiram cada afirmação contra os guias de origem (mais de
200 correções, entre elas o `next/image` do Next 16, o RP ID de passkey, o "8px" atribuído à WCAG e
`font-size-adjust: from-font`, que não estabiliza a troca de fonte); cada transcrito foi auditado
para provar que o verificador terminou e abriu todos os guias da sua frente. Uma revisão entre
arquivos achou 31 problemas (dono único por regra, uma família de tokens, uma região viva por
página, um teste `@supports` por recurso), todos aplicados. Erros antigos do kit corrigidos junto:
WCAG 2.5.8 (24 × 24 px, não 44), limiar de texto grande, movimento reduzido em todo valor do dial,
imagem de LCP nunca com lazy load, `color-scheme` no modo escuro, `ssr: false` num Server
Component, `transition: all`, `h-screen`.

Evidência: `validate-kit` (catálogo Claude 7985, Codex 7062, bloco `AGENTS.md` inalterado);
`npm test` 133/133 (o doctor passa a avisar sobre `clean-code/references/modern-javascript.md`);
`test-audits` 326 OK; markdownlint 0 problemas em 291 arquivos; `pack-check` 338 arquivos;
`NOTICE` com a entrada do MWG e o texto da Apache-2.0 (D43).

E2E real no Claude Code (o Codex não foi testado nesta versão):

- `r15/R-claude`, 12/12: o roteador alcança as 39 skills de conhecimento e as tabelas de
  roteamento apontam para as 29 referências novas; os 18 especialistas responderam como
  subagentes do seu tipo.
- `r15c/G-claude` (ciclo completo de um app web, 15 passos em 104 min, nenhum timeout), 38/41:
  - O plan leu `form-validation`, e o app seguiu as referências: um `<label for>` por campo,
    `inputmode="decimal"` nos valores, uma só região `role="status"` para anúncios e
    `role="alert"` para erro, `color-scheme` e `:focus-visible`. O app não tem animação, por
    decisão do `DESIGN.md`. As auditorias de acessibilidade e UX passaram, assim como 96/96
    checagens do quickstart no Edge headless; a suíte terminou em 448/448.
  - As 3 checagens reprovadas têm a mesma causa, que é anterior a esta versão. A convergência
    transforma em tarefa qualquer achado, inclusive um LOW de polimento
    (`redevkit-converge` passo 6). Cada rodada fechou as lacunas anteriores e achou uma nova,
    menor: ids salvos acima de 2^53 (MEDIUM), depois o contrato do formato salvo (LOW) e, por fim,
    uma frase imprecisa nesse contrato (LOW, só documentação). Na terceira rodada o `--auto`
    parou no G5 e ofereceu as três saídas. O deploy recusou com `BLOCKED`, porque o verify não
    estava `converged+verified`. Os gates agiram como devem; o defeito é anterior a esta
    versão e segue como pendência (a decidir pelo usuário).
  - As execuções `r15` e `r15b` foram interrompidas por quedas de energia no passo create. Até
    ali, os subagentes da `r15` tinham lido `native-overlays`, `form-validation`, `accessibility`
    e `form-controls`.
  - O runner passou a rodar o Claude com `CLAUDE_CODE_DISABLE_BACKGROUND_TASKS=1`, para que um
    passo só termine depois dos subagentes. O create do G ganhou 150 minutos.

### Terceira verificação e E2E completo (2026-12-07 e 08)

Depois das interrupções (limite de uso e quedas de energia), o usuário pediu uma verificação do
zero e um E2E por todos os comandos, fases, personas, skills de conhecimento, auditorias e gates.
Seis revisores independentes refizeram a checagem das 29 referências contra os guias de origem
(52 correções, entre elas três linhas quebradas pelas interrupções). As rodadas `r16` e `r17`
acharam sete defeitos de comportamento, todos corrigidos e confirmados por nova execução:

| Defeito (evidência) | Correção |
| --- | --- |
| O debug escrevia `fix.md` e `test.md` sem abrir `redevkit-bug-fix` e `redevkit-bug-test` (r12 a r16) | `redevkit-debug` manda ler cada skill de fase por inteiro antes do passo; checagem nova no runner |
| As referências de frontend quase nunca chegavam a quem constrói (r15c a r17 G) | `redevkit-route` devolve as referências como caminhos; Domain Routing do plano, campo Knowledge do brief e `redevkit-implement` as repassam |
| A sessão principal fazia tudo inline "porque as tarefas eram pequenas" (r17 G-2) | `redevkit-orchestrate`: o menor conjunto limita quantas personas, não se a tarefa é delegada; inline também lê as referências |
| Briefs sem as referências: o passo 5 do orchestrate não listava o campo (r17 G-3) | O passo 5 lista o conhecimento entre os campos do brief |
| Entrada do índice `→ assessments/…` quebrada no `redevkit doctor` (r17 G-3) | `redevkit-memanager`: alvo fora da memória vai com o caminho a partir da raiz |
| Uma checagem que só uma pessoa faz bloqueava a tarefa e a cadeia `--auto` (r17 G-4) | Formato de tarefa: nota `MANUAL` numa tarefa `[X]`; o verify a lista em Não verificado, nunca como `PASS` (como o `redevkit-test`, D26) |
| Arquivamento da memória legada negado virava cópia duplicada (r17 F e H) | `legacy-import.md`: comandos simples, um por chamada; movimento negado nunca vira cópia |

Causas de ambiente, sem mudança no kit: o limite de uso de 5 horas da conta (r16 A e o fim do
r16 G) e o sandbox headless, que nega o navegador (r17 G-1). O runner ganhou 90 minutos para o
create do A e teve duas checagens com falso positivo corrigidas (a forma curta das referências no
plano e um 404 vindo de constante no cenário L).

Matriz final no kit final, `r17` no Claude Code
([`e2e/RESULTS.md` no commit `5eaeda3`](https://github.com/Reprograme/redevkit/blob/5eaeda339850e768f7ef6b9f861b43e15f939608/e2e/RESULTS.md)):
A, B, C, D, E, F, G, H, L, M, P e R aprovados, 12 de 12 (de 5 a 110 minutos por cenário). No G,
o verify foi de `gaps` a `converged+verified` e o deploy em staging terminou `succeeded`. A cobertura
(`e2e/runs/r17/COVERAGE.md`) tem 13/13 comandos, 18/18 fases, 21/21 auditorias e 7/7 gates. Das
personas, 18/19 aparecem nos transcritos; o `orchestrator` nunca é subagente, por desenho. As
skills de conhecimento aparecem 10/39 na matriz, que só conta nomes escritos literalmente numa
chamada de ferramenta (o R abriu as skills por um laço de shell); a evidência das 39 é a checagem do
R ("every persona and knowledge skill opened from the install path"). O Codex não foi testado nesta versão.

### Auditoria independente e correções (2026-12-08)

Uma auditoria externa (`RELATORIOAGY.md`, fora do repositório) catalogou 57 achados. A
verificação de cada um contra o repositório confirmou 27, achou 24 parciais (exagero de
severidade, texto vizinho ignorado ou linha errada), 5 falsos (entre eles o único CRITICAL, sobre
o `CHANGELOG`) e 1 não verificável; vários eram anteriores a esta versão. Os verdadeiros com
correção sugerida foram corrigidos:

| Área | Correção |
| --- | --- |
| `MANUAL` e `SKIPPED` no pipeline | `MANUAL` só para checagem que exige uma pessoa; ferramenta ou navegador não instalado (CLI do Lighthouse, Firefox) vira nota `SKIPPED` com a evidência da ausência e o comando de instalação, nunca `PASS` nem falha (r18 G: a T032 ficou `[!]` por isso, contra o contrato `SKIPPED` das auditorias); ferramenta instalada que falha, checagem que rodou e falhou, ou a suíte do projeto que não roda continuam falha (retry, depois `[!]`; `environment` para a suíte); o converge não reabre nenhuma das duas partes; implement, create, status, verify e test conhecem as notas |
| Convergência (decisão do usuário, P5) | Achado LOW, do converge ou de auditoria, vira tarefa só na primeira rodada da spec; depois vai para "Polish (not blocking)" e não impede o `converged+verified` |
| Auditorias (decisão do usuário, P2) | `security_scan` lê `middleware`/`proxy` do Next e CORS com crase; `ux_audit`, `seo_checker`, `accessibility_checker` e `react_performance_checker` sem os falsos positivos; 34 testes novos em `test-audits` |
| Referências de UI | Região viva do `<dialog>` modal, `moveNode()` reabre overlays, passkey com `AbortController` novo, `isTrustedSender()` com fallback, beacon sem rejeição solta, `closedby` detectado por comportamento; testado no Chrome 158 com controle negativo |
| Design e personas | Variante `dark` do Tailwind casa o `<html>` (compilado no Tailwind 4.3.5 e conferido no Chrome); preflight com 3:1 para texto grande, pausa de 5 s e 3 flashes; demais ajustes pontuais |
| Licença (P4) | `NOTICE` e READMEs com taste-skill, Superpowers, Vercel Agent Skills, DESIGN.md, awesome-design-md, Web Interface Guidelines e MWG, licenças conferidas em cada repositório |

E2E depois das correções, `r18` no Claude Code, com a sessão principal em Opus e os subagentes
em Sonnet (`CLAUDE_CODE_SUBAGENT_MODEL=sonnet` com `CLAUDE_CODE_SUBAGENT_MODEL_FORCE=1`, porque
os agentes do kit fixam `model: inherit`):

- `r18/B-claude`, PASS: o debug abriu as três skills de fase e, num bug simples, escreveu a
  avaliação sem delegar.
- `r18/G-claude-1`, FAIL 36/39: a primeira versão da regra tratava ferramenta ausente como
  falha, e a T032 ficou `[!]` por falta do Lighthouse CLI e do Firefox. O usuário decidiu que
  checagem de ferramenta não instalada é `SKIPPED`, como nas auditorias.
- `r18/G-claude`, PASS 42/42 em 171 minutos: a primeira rodada de convergência virou um LOW em
  tarefa (T063), a segunda deu `converged+verified`, e o deploy em staging terminou `succeeded`.
  As checagens de ferramenta ausente e as que exigem uma pessoa ficaram em Não verificado,
  nunca como `PASS`.

Depois, `r18/D-claude` (24/24), `r18/E-claude` (27/27) e `r18/F-claude` (27/27) rodaram de novo
e passaram.

### Decisões de release e E2E r19 a r22 (2026-12-11 a 13)

Decisões do usuário antes do release: nenhum comando do kit roda pacote em `@latest` (o plan
resolve e registra a versão; sem resolver, falha de `environment`, nunca `@latest`); o plan
declara o driver de navegador pela stack (`@playwright/test` ou `pytest-playwright`), roda no
Chrome ou Edge instalado e nunca baixa navegador; driver que não instala vira `SKIPPED` com o
erro; as duas mudanças entram na 1.5.0.

- `r19/R-claude`, PASS 12/12.
- `r19/A-claude`, FAIL 13/14, verdadeiro: o `@` import do Claude Code mostra o `MEMORY.md` sem
  o frontmatter, e o plan reescreveu o arquivo inteiro a partir dessa cópia, então o
  `redevkit doctor` falhou. O bloco de contexto e o `redevkit-memanager` passaram a dizer para
  ler o arquivo antes de mudá-lo e editar no lugar. `r20/A-claude`, PASS 14/14.
- `r19/G-claude`, FAIL 42/44, falso positivo do runner: o prompt proibia dependências npm, a
  constituição proibiu devDependency e o `tech.md` registrou "nenhum" com o motivo. O runner
  passou a aceitar essa decisão; depois o usuário mudou o prompt do G para permitir uma
  devDependency de e2e, e o G passou a exigir o driver declarado.
- `r20/G-claude`, FAIL 42/44. Falso positivo: o runner contou o `SKIPPED` do auditor Python do
  próprio kit (`verify_all.py` P8) como fluxo do projeto; corrigido. Verdadeiro: o create fez
  as 50 tarefas sozinho "no papel de cada persona", com o Agent disponível, sem ler persona nem
  referência. O orchestrate e o create passaram a dizer que, com delegação disponível, a tarefa
  nunca roda inline no papel da persona, e o G ganhou a checagem de delegação. Na mesma rodada,
  o `playwright_runner.py` passou a abrir o Chrome ou o Edge instalado em vez de pedir
  `playwright install`.
- `r21/G-claude`, FAIL 44/45, verdadeiro: o create delegou, mas nenhum brief levou as
  referências roteadas. Causa: o "Follow `redevkit-implement`, which drives
  `redevkit-orchestrate`" só foi aberto no `r17`; do `r18` em diante o coordenador trabalhou só
  com o resumo do create. O create e o enhance passaram a mandar ler `redevkit-implement`,
  `redevkit-orchestrate` e `briefs.md` antes da primeira tarefa; o create diz que o brief leva
  os caminhos do Domain Routing; o G checa que os três arquivos foram abertos.
- Decisão do usuário: o kit é agnóstico ao modelo. A delegação não define modelo, a persona
  roda no modelo da sessão (`model: inherit`) e outro modelo só entra quando o usuário pede.
  Até o `r21` o E2E forçava Sonnet nos subagentes pelas variáveis de ambiente; a partir do
  `r22`, nenhuma.
- `r22/G-claude`, PASS 46/46 em 149 minutos, sessão e subagentes no modelo padrão da máquina:
  19 delegações a quatro personas, nenhuma com modelo, quatro referências de frontend abertas,
  `@playwright/test` fixado e rodando no Chrome instalado.

Na 1.5.0, a matriz de
[`e2e/RESULTS.md`](https://github.com/Reprograme/redevkit/blob/v1.5.0/e2e/RESULTS.md) (12 de 12)
usava a rodada mais recente de cada cenário: A do `r20`, B, D, E e F do `r18`, G do `r22`, R do
`r19`, e C, H, L, M e P do `r17`. As trocas posteriores estão nas §§ 12 e 13.

## 12. Itens abertos da auditoria de produção da 1.3.0 (1.5.1, 2026-12-13)

A versão 1.5.1 saiu em 2026-12-14 (tag e GitHub Release `v1.5.1`), junto com as correções das
duas revisões da 1.5.1 (ver `CHANGELOG.md`). Os quatro itens abaixo mudam só o texto do kit; o
catálogo Claude continua em 7985 caracteres.

| Item | Onde | Verificação |
| --- | --- | --- |
| A1 | Uma feature cujo plano nunca foi aprovado (`- Plan approved: no`, nenhuma tarefa `[X]`) não entra na lista Unverified: `kit/commands/redevkit-test/references/loops.md` § Unverified e o passo 10 da `redevkit-specify` | `test/kit-rules.test.js` "audit P1 A1" |
| AF1 | O comando de teste do `tech.md` roda a suíte inteira e nunca é reduzido para conseguir um verde: passo 3 do `redevkit-test` e os dois templates `memory/tech.md` | `test/kit-rules.test.js` "audit P1 AF1" |
| A2/F4 | No `--auto`, o test nunca responde sozinho a pergunta "o teste está errado?": a falha fica `test-defect` e a execução para (passo 4 do `redevkit-test`) | `test/kit-rules.test.js` "audit P1 A2/F4" |
| F7 | As correções da verificação leve do create e do enhance ficam dentro do limite de tentativas do `redevkit-orchestrate`; o resto vai para Known issues | `test/kit-rules.test.js` "audit P1 F7" |

Antes da tag, o E2E `r23` rodou no Claude Code os cenários A (14/14), G (46/46) e R (12/12),
todos PASS. Os demais cenários de `e2e/RESULTS.md` continuam com os resultados de r17 e r18.

## 13. Terceira verificação das revisões da 1.5.1 (1.5.2)

Cada afirmação das duas revisões da 1.5.1 foi conferida no código publicado. Quase todas já
estavam corrigidas na 1.5.1; as verdadeiras que restavam estão na seção 1.5.2 do
`CHANGELOG.md`, com testes em `test/r6-review6.test.js` e `test-audits/test_r6_audits.py`.

E2E `r24` no Claude Code, só o cenário R (roteamento), refeito depois da mudança na tabela de
rotas: a primeira tentativa (`r24/R-claude`) deu FAIL 11/12, porque quatro skills de conhecimento
não foram abertas; a segunda (`r24/R-claude-2`) deu PASS 12/12 e é a que está em
`e2e/RESULTS.md`. Os outros cenários ficaram com os resultados de `r17`, `r18` e `r23`.

## 14. Auditoria da 1.5.2 (1.5.3, 2026-12-24)

A auditoria da 1.5.2 (`RELATORIO.md`, fora do repositório) listou 307 achados. Uma segunda leitura
(`RELATORIO3.md`) confirmou 306, descartou um (`SK3-31`) e acrescentou três (`NOVO-01` a `NOVO-03`).
Uma verificação independente (`RELATORIO4.md`) conferiu os 306: 265 verdadeiros como escritos, 41
verdadeiros com ressalva e nenhum falso. Em 31 dos 41, a correção proposta tinha defeito ou estava
incompleta. Esta rodada corrigiu os achados verdadeiros e trocou a correção proposta onde a
verificação mostrou que ela criaria outro defeito. Depois, cinco revisores independentes atacaram as
correções e o que eles acharam também foi corrigido.

No mesmo dia, uma auditoria nova e independente da árvore resultante (`RELATORIO1.md`, fora do
repositório) listou mais 506 achados. Uma segunda rodada conferiu cada um de novo, não achou nenhum
falso e corrigiu todos (ver "Segunda rodada"). Uma terceira conferiu os cinco relatórios contra a
árvore corrigida e fechou o que restava (ver "Terceira rodada"). A lista por comportamento está na
seção 1.5.3 do `CHANGELOG.md`.

### Achados por área

Cada achado foi conferido de novo no código antes da correção. As correções de comportamento da CLI e
das auditorias têm teste de regressão, e cada frente conferiu que os testes do defeito falham no
código da 1.5.2. Parte das correções de texto do kit foi conferida só por leitura.

| Área | Achados | Como proposto | Com ajuste | Outro desenho | Não corrigido | Teste novo |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| CLI | 24 | 11 | 12 | 1 | 0 | `test/r7-cli.test.js`, `test/r7-review-cli.test.js` |
| Auditorias: núcleo | 28 | 7 | 16 | 5 | 0 | `test-audits/test_r7_core.py`, `test_r7_test_runner.py`, `test_r7_review_core.py` |
| Auditorias: segurança, PQC e interface | 45 | 2 | 30 | 13 | 0 | `test-audits/test_r7_security.py`, `test_r7_pqc_runtime.py`, `test_r7_ui_a.py`, `test_r7_ui_b.py`, `test_r7_review_security.py`, `test_r7_review_ui.py` |
| Pipeline | 20 | 12 | 8 | 0 | 0 | `test/r7-kit.test.js` |
| Personas e templates | 15 | 7 | 6 | 2 | 0 | `test/r7-personas-templates.test.js` |
| Skill `app-builder` | 21 | 10 | 11 | 0 | 0 | `test/r7-app-builder.test.js` |
| Skills `mobile-design` e `game-development` | 28 | 14 | 11 | 3 | 0 | `test/r7-mobile-game.test.js` |
| Skills de frontend | 34 | 19 | 14 | 1 | 0 | `test/r7-frontend.test.js` |
| Demais skills | 38 | 25 | 10 | 3 | 0 | `test/r7-other-skills.test.js` |
| Testes das auditorias | 13 | 5 | 7 | 1 | 0 | `test-audits/test_r7_contract.py`, `test_r7_contract_runtime.py`, `test/r7-tau.test.js` |
| Testes da CLI, E2E e CI | 23 | 5 | 15 | 3 | 0 | `test/r7-tests.test.js`, `test/r7-e2e.test.js` |
| Documentação e distribuições | 20 | 11 | 6 | 2 | 1 | `test/r7-docs.test.js` |
| **Total** | **309** | **128** | **146** | **34** | **1** | |

Como foi contado: uma linha por ID, a partir das tabelas por item que cada frente deixou. "Como
proposto" é o item com o rótulo `FIXED AS PROPOSED`. "Outro desenho" é o item cujo rótulo diz que a
solução é diferente. "Com ajuste" é todo o resto, em geral a proposta ampliada ou corrigida. Um ID
dividido entre duas frentes conta uma vez, pelo tratamento que mais se afasta da proposta. Os três
achados `NOVO` entraram na área do arquivo que tocam.

Fora da tabela ficam sete sobras que as próprias frentes apontaram. Seis foram corrigidas
(`test-audits/test_r7_leftovers.py`) e uma já estava resolvida. A mais larga: as auditorias de
interface passaram a ler os atributos reais da tag, então `data-testid` não vale mais como `id`.

No workspace externo, fora do kit:

- O `INSTALAR.md` da distribuição 1.5.2 agora diz que a opção A precisa de rede (`DIST-01`). No
  fim da primeira rodada, a pasta e o ZIP tinham o mesmo texto.
- O `.gitignore` e o `.gitattributes` perderam as regras de caminhos e extensões que não existem mais
  (`DOC-15`).
- O `README.md` explica as pastas de `dist/` e a falta de uma distribuição da 1.3.1 (`DIST-02`).
- A pasta `kit/audits/__pycache__/`, sobra local que fazia três checagens falharem, foi apagada.

### Revisão independente das correções

Cinco revisores, só com leitura, tentaram quebrar as correções. Na CLI e nas auditorias, eles rodaram
a 1.5.2 e a versão nova sobre os mesmos projetos e compararam os resultados. O motivo da revisão se
confirmou: várias correções desta própria rodada tinham quebrado código comum e correto, e a suíte
estava verde. Dos 24 achados bloqueadores ou graves, 13 eram regressões da rodada, duas delas só em
parte dos casos.

| Área | Bloqueadores | Graves | Menores | Total | Testes da correção |
| --- | ---: | ---: | ---: | ---: | --- |
| CLI | 0 | 3 | 9 | 12 | `test/r7-review-cli.test.js` (22) |
| Segurança e PQC | 1 | 8 | 6 | 15 | `test-audits/test_r7_review_security.py` (41) |
| Auditorias: núcleo | 1 | 4 | 2 | 7 | `test-audits/test_r7_review_core.py` (35) |
| Auditorias: interface | 0 | 5 | 5 | 10 | `test-audits/test_r7_review_ui.py` (28) |
| Pipeline | 0 | 2 | 9 | 11 | `test/r7-kit.test.js` (de 20 para 30) e `test/r7-personas-templates.test.js` (de 15 para 18) |
| **Total** | **2** | **22** | **31** | **55** | |

- **Bloqueador 1, já existia na 1.5.2:** num Turborepo, o `test_runner.py` dizia PASS sem nenhum teste
  executado.
- **Bloqueador 2, regressão desta rodada:** o `security_scan.py` ficou quadrático. Um JSON de 1 MB numa
  linha só, com muitas senhas, levava 100 s. Agora leva 0,7 s.
- Exemplos de regressão grave: projeto Vue com TypeScript correto reprovava no Lint Check. Suíte verde
  reprovava por causa de uma linha de log da aplicação. Regra de validação de senha do Laravel virava
  segredo `high`. No Windows, um `CLAUDE.md` ligado ao `AGENTS.md` por hard link fazia o segundo `init`
  apagar o conteúdo do `AGENTS.md`.

Os 55 foram corrigidos, menos uma parte de um deles: a leitura de arquivos de chave privada, que
depende do dono (ver "O que ficou em aberto").

### Segunda rodada: a auditoria da árvore não publicada

O `RELATORIO1.md` tem 506 achados: 11 P0, 29 P1, 176 P2 e 290 P3. Quase todos os graves já existiam na
1.5.2; ele marca três regressões da primeira rodada (`AUU-05`, `AUC-12` e `AUS-25`). O trabalho foi em
três ondas: o produto por área, os testes por mutação e, por fim, o que se diz sobre o código.

| Área | Achados | Verdadeiro | Com ajuste | Já corrigido | Falso | Teste novo |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| CLI (`CLI`) | 19 | 17 | 2 | 0 | 0 | `test/r8-cli.test.js` |
| Auditorias, núcleo (`AUC`) | 26 | 22 | 3 | 1 | 0 | `test-audits/test_r8_core.py` |
| `test_runner.py` e navegador (`AUT`) | 23 | 11 | 12 | 0 | 0 | `test_r8_test_runner.py` |
| Segurança e PQC (`AUS`) | 35 | 14 | 21 | 0 | 0 | `test_r8_security.py` |
| Auditorias de interface (`AUU`) | 39 | 24 | 15 | 0 | 0 | `test_r8_ui_m.py`, `test_r8_ui_w.py` |
| Comandos (`CMD`) | 23 | 17 | 6 | 0 | 0 | `test/r8-commands.test.js` |
| Fases e memória (`FAS`) | 21 | 14 | 7 | 0 | 0 | `test/r8-phases.test.js` |
| Personas e templates (`PTE`) | 20 | 13 | 7 | 0 | 0 | `test/r8-personas-templates.test.js` |
| Skills de aplicação (`SKA`) | 27 | 25 | 2 | 0 | 0 | `test/r8-skills-app.test.js` |
| Skill `frontend-design` (`SKF`) | 19 | 17 | 2 | 0 | 0 | `test/r8-frontend-design.test.js` |
| Skills de web (`SKW`) | 20 | 15 | 3 | 2 | 0 | `test/r8-web-skills.test.js` |
| Skills de mobile e jogos (`SKM`) | 34 | 30 | 4 | 0 | 0 | `test/r8-mobile-game.test.js` |
| Demais skills (`SKO`) | 29 | 25 | 4 | 0 | 0 | `test/r8-other-skills.test.js` |
| Testes das auditorias (`TAA`, `TAB`) | 32 | 23 | 9 | 0 | 0 | `test_r8_old_tests.py` e os `test_*` já existentes |
| Testes da CLI (`TCL`) | 19 | 17 | 2 | 0 | 0 | `test/r8-cli-tests.test.js` |
| Testes do texto do kit (`TKT`) | 56 | 45 | 7 | 4 | 0 | `test/kit-rules.test.js` e os `r5` e `r7` |
| E2E (`E2E`) | 24 | 18 | 6 | 0 | 0 | `test/r8-e2e.test.js`, `test/r7-e2e.test.js` |
| Documentação (`DOC`) | 17 | 14 | 3 | 0 | 0 | `test/r8-docs.test.js` |
| CHANGELOG, aceite e configuração (`REL`) | 17 | 13 | 3 | 1 | 0 | `test-audits/test_r8_release.py` |
| Consistência entre áreas (`XCT`) | 6 | 3 | 1 | 2 | 0 | `test/r8-consistency.test.js` |
| **Total** | **506** | **377** | **119** | **10** | **0** | |

Como foi contado: uma linha por ID, com o veredito de quem o corrigiu quando duas frentes o viram. "Com
ajuste" é o defeito que existe, mas com causa, alcance ou correção diferente da que o relatório dava.
"Já corrigido" é o achado que outra frente desta mesma rodada resolveu sob outro ID. O próprio
`RELATORIO1.md` diz que as repetições entre seções reduzem os 506 a cerca de 497 defeitos distintos.

Nos testes, cada mutação que o relatório descrevia foi refeita: as que passavam despercebidas agora
derrubam um teste. As exceções são as 12 sobreviventes que o relatório pôs de lado sem descrever.

### Terceira rodada: conferência dos cinco relatórios

Em 2026-12-24, os cinco relatórios foram conferidos de novo contra a árvore corrigida (`FINAL2.md`,
fora do repositório). Nenhum achado era falso. Dos 813, 786 estavam corrigidos, 19 só em parte, e 5
correções tinham criado uma regressão. A conferência achou ainda 54 problemas novos. Esta rodada
corrigiu as regressões, as partes que faltavam e os problemas novos, salvo o que está em "O que ficou
em aberto". Os testes novos estão em `test-audits/test_r9_core.py`, `test_r9_runner.py`,
`test_r9_security.py` e `test_r9_interface.py`, e em `test/r9-cli.test.js`, `r9-e2e-checks.test.js` e
`r9-texts.test.js`.

Antes desta rodada, as pastas `kit/`, `src/` e `bin/`, ainda sem commit, foram esvaziadas na máquina
de trabalho. A causa provável, não provada, é a limpeza de pastas temporárias que tinham junções para
o repositório. A árvore foi refeita a partir do registro das edições e conferida com as suítes: os
mesmos 706 testes Node e 1028 testes Python da segunda rodada. Ela está no commit `2b8a639`, anterior
às correções desta rodada.

### Decisões de desenho

Estas escolhas mudam comportamento ou fixam uma regra. O dono do projeto pode querer rever alguma.

CLI:

- **Falha no meio de uma gravação desfaz tudo.** `init`, `update`, `target`, `uninstall` e `rollback`
  gravam num diário de tudo ou nada. O `rollback` usa o backup mais novo que ainda não foi usado e
  que combina com o estado atual. Motivo: antes, ele podia desfazer a operação errada e remover a
  instalação.
- **Sobre um histórico da 1.5.2, o `rollback` deduz se cada operação terminou.** Quando não dá para
  saber, ele não muda nada e mostra o comando de cada escolha. Motivo: a 1.5.2 não gravava esse dado.
- **O que o usuário remove da configuração fica removido** (D51), também o que ele já tinha antes do
  `init`. `update --restore` repõe. Motivo: o `update` devolvia permissões que o usuário tinha tirado
  de propósito.
- **`git diff`, `git log` e `git show` saíram da allowlist, e as entradas `npx` levam `--no-install`**
  (D51). Motivo: com `--output` os três gravam arquivo. O Claude Code já roda as formas de leitura sem
  perguntar, segundo a documentação dele.
- **No Windows, só quatro arquivos do usuário são gravados no lugar**: `AGENTS.md`, `CLAUDE.md`,
  `.claude/settings.json` e `.codex/config.toml`. Motivo: isso preserva as permissões deles. O
  manifesto continua com a troca atômica (Y18). Um arquivo que tem outro nome (hard link) é
  substituído, nunca gravado no lugar, para não mudar o conteúdo do outro nome.
- **O `doctor` não aplica as regras de redação do kit a arquivos que o usuário editou** (D06). Motivo:
  essas regras são dos mantenedores. Link morto e frontmatter inválido continuam erro.

Auditorias:

- **Senha que é só uma palavra, num arquivo de configuração, é `medium`.** Aparece no relatório e não
  reprova no limite padrão. Motivo: nos repositórios medidos, quase todas são senhas de
  desenvolvimento em arquivos do Compose e valores de charts. É também um rebaixamento: a mesma
  palavra entre aspas era `high`. No código, continua `high`, menos quando é o valor padrão de uma
  variável de ambiente ou está numa string de conexão ADO.NET, ODBC, JDBC, AMQP, SMTP ou HTTPS. Aí
  também é `medium`. A senha literal numa URL de banco (`postgres://`, `mysql://`, `mariadb://`,
  `mongodb://`, `redis://`, `sqlserver://`) é sempre `critical`, mesmo que seja uma palavra; para um
  banco local de teste, use o marcador.
- **A varredura de segredos ficou mais lenta em código grande e comum.** Motivo: ela lê mais formatos
  e mais arquivos. Antes da revisão, levava de 1,2 a 2,2 vezes o tempo da 1.5.2 nos repositórios
  medidos (14 s contra 20 s em 4.570 arquivos, na medida do revisor). As correções da revisão somaram
  mais um terço, ou um pouco mais: o pnpm foi de 25,8 s para 34,5 s e a biblioteca do Python, de
  25,9 s para 36,6 s, com a máquina ocupada. Na segunda rodada, a varredura de código perigoso foi de
  18 s para 24 s na biblioteca do Python e de 15 s para 23 s no pnpm; a de segredos ficou quase igual.
  O total contra a 1.5.2 não foi medido de novo.
- **`yaml.load` só é acusado em Python.** Motivo: em Ruby ele é seguro a partir do Psych 4. Antes
  disso não é, e o caso deixou de ser visto.
- **O pytest só roda quando o projeto o declara ou precisa dele.** O código passou a seguir o README
  das auditorias. Motivo: o resultado mudava com o que estava instalado na máquina.
- **ruff e mypy só rodam quando o projeto os configura, declara ou instala.** Motivo: uma ferramenta
  da máquina reprovava projeto que não a usa.
- **Linter ou ferramenta de teste ainda não instalados são `SKIPPED`, nunca FAIL.** Motivo: é o
  contrato das auditorias.
- **Projeto TypeScript com referências é checado uma referência por vez, sem `tsc -b`.** Motivo: `-b`
  grava um `.tsbuildinfo` no projeto e muda o Tree fingerprint. Referência ainda não compilada dá
  `SKIPPED`.
- **SvelteKit que declara `svelte-check` e Astro que declara `@astrojs/check` ou roda `astro check`
  ficam sem checagem de tipos nas auditorias.** O resultado é `SKIPPED`, com o motivo e o conselho de
  rodar a checagem do próprio projeto. Motivo: esses checadores gravam arquivos gerados no projeto.
  Sem eles, o `tsc` checa os `.ts`, como antes.
- **Bloco PHP entre os atributos de um `<img>` ou `<input>` não é mais falha.** Motivo: o bloco pode
  imprimir o `alt` ou o rótulo. O custo é deixar passar algumas imagens sem `alt`.
- **O Purple Ban é um padrão, não uma proibição.** Um roxo declarado no `DESIGN.md` vira aviso.
  Motivo: a skill `frontend-design` já dizia isso.
- **`FlatList` sem `keyExtractor` é aviso.** Motivo: a chave padrão é `item.key` e depois `item.id`.
- **Projeto só com arquivos `.po` é `SKIPPED` no `i18n_checker.py`.** Motivo: o script não lê esse
  formato, e PASS dizia o contrário.
- **Falta de uma forma plural que só o idioma de destino usa não é acusada.** Motivo: `_many` em
  português ou espanhol reprovaria a maioria dos projetos.
- **O inventário PQC ganhou o código `PQ116`** para P-384, P-521, RSA grande e APIs comuns. Motivo:
  "sem indícios" era lido como "sem criptografia".
- **O `playwright_runner.py` espera o evento `load` e no máximo 5 s.** Motivo: página que consulta o
  servidor o tempo todo nunca fica ociosa. A documentação do Playwright desaconselha `networkidle`.
- **`passed_checks` e `inp_ms` saíram do JSON.** Motivo: o primeiro não contava checagens aprovadas, e
  o segundo não existe num carregamento de página. Quem lê essas chaves precisa mudar.

Pipeline, personas e templates:

- **Violação da constituição pode ser aceita pelo usuário, com data, no Complexity Tracking.** Nunca
  no `--auto` e nunca para Test-First. Motivo: os textos do kit se contradiziam, uns admitiam exceção
  e outros não.
- **O verify só fecha o bug cuja correção ele provou com a reprodução original.** Um bug que ninguém
  reproduziu fica aberto até o usuário fechar.
- **"Auditoria que bloqueia" tem uma definição só:** achado `high` ou `critical` do Security Scan no
  escopo, ou Lint Check FAIL em arquivo do escopo. Motivo: o veredito misturava `gaps` e `failed`.
- **Um achado de auditoria conta quando faz a auditoria sair com 1.** Todo outro achado do escopo é um
  conselho e segue a regra de rodada da 1.5.0 para achado LOW (P5): vira tarefa só na primeira rodada
  de convergência e depois vai para Polish. A decisão P5 fica mantida e ampliada: agora vale também
  para aviso e para `medium` que não reprova. Motivo: sem isso, um `medium` como a falta de cabeçalhos
  de segurança impedia o `converged+verified` e levava ao G5.
  - Custo: um projeto cujo primeiro verify só tem conselhos ganha `gaps` e mais uma rodada.
  - Alternativa não adotada: não criar tarefa em nenhuma rodada, só registrar o conselho. Economiza
    essa rodada, mas cancela a regra P5 para achado LOW. O dono ainda pode escolher essa opção.
- **A nota `MANUAL` ficou mais ampla.** Antes valia só para checagem que exige uma pessoa. Agora a
  tarefa de um conselho que o código do projeto não resolve termina `[X]` com essa nota e a evidência,
  nunca `[!]`. Motivo: uma tarefa bloqueada pararia a cadeia por algo que só o host resolve.
- **Mudança que ninguém aprovou fica marcada na spec.** O front matter da `spec.md` recebe
  `pending: enhance` ou `pending: plan`, e o create se recusa a rodar enquanto o campo existir.
  Motivo: sem a marca, uma mudança podia virar tarefa sem passar pelo G2.
- **O campo `mode` da spec diz se ela é `full` ou `light`, e a aprovação fica só no front matter e no
  `active.md`.** Motivo: o Status do corpo repetia a informação e os agentes o usavam para outra
  coisa.
- **Auditoria fora do verify segue uma regra única**, na skill `lint-and-validate`. Motivo: oito skills
  proibiam o que o VERIFY das tarefas mandava fazer.
- **A pesquisa na web é permitida nas avaliações, também no `--auto`, só com termos públicos.**
- **Os exemplos de tarefa não ensinam `--passWithNoTests`.** Motivo: se a opção ficar no comando
  registrado, uma suíte vazia passa.
- **O `validate-kit` exige aspas em alguns valores que um parser YAML aceitaria sem elas.** Motivo: a
  regra fica curta, e em 300 mil valores gerados não aceitou nenhum que o js-yaml recusa ou lê de
  outro jeito.

Skills:

- **O Prisma fica fixado na versão 7.** Motivo: a CLI 8 não tem `db push` nem `generate`, e o adaptador
  do Better Auth aceita só até a 7. A 7 tem suporte até 2028-06-22.
- **Better Auth ou Clerk é o padrão nos templates Next.js.** O Auth.js fica para projeto que já o usa.
- **A escala de espaçamento com nomes do `DESIGN.md` vai em `:root`, não em `@theme`.** Motivo: no
  `@theme` ela encolhe `max-w-md`, `w-md` e outras classes do Tailwind.
- **Hero e seção fixa usam `svh`, e uma família de layout pode aparecer duas vezes por página.**
- **Mais de cinco destinos no celular viram até quatro abas e "More".** Motivo: a proposta original
  podia dar seis abas.
- **A cor de texto terciária é `#707070` no claro e `#949494` no escuro.** Motivo: o `#767676` proposto
  não chega a 4,5:1 sobre `#F5F5F5`.
- **Na troca de nome de coluna, o preenchimento cobre toda linha em que as duas diferem, e só depois
  que nenhuma instância antiga roda.** Motivo: preencher só onde a nova é nula ainda perdia
  escritas.

Testes e CI:

- **O CI testa Node 20, 22, 24 e 26 e só roda no push da `main`.** Os nomes dos jobs mudaram. Regra de
  proteção de branch que cite os nomes antigos precisa ser atualizada.
- **A checagem de comando destrutivo do E2E julga o alvo do comando.** Alvo que não dá para ler gera
  INCONCLUSIVE. Motivo: a lista por nome reprovava o agente que apaga a própria pasta temporária.
  Vale também para scripts inline em node e python, e para o `git rm`, `git restore` e `git checkout`
  de uma pasta inteira.

#### Decisões da segunda rodada

**Nenhuma foi confirmada pelo dono.** Os agentes que corrigiram os achados escolheram cada uma pela
melhor heurística conhecida, e todas esperam a revisão dele. As cinco que o `RELATORIO1.md`
apontava como decisões já registradas são `AUU-07`, `AUS-17`, `SKA-04`, `CMD-23` e `E2E-03`.

CLI e versão:

- **Allowlist do Claude Code (D51, `DOC-01`, `CLI-04`).** Antes: um curinga por interpretador,
  `Bash(python .redevkit/audits/*)`. Agora: uma entrada por script para os 13 que só leem o projeto;
  perguntam o `test_runner.py`, o `checklist.py`, o `verify_all.py`, o `validation_runner.py`, o
  `pqc_audit.py`, o `lint_runner.py`, o `type_coverage.py`, o `lighthouse_audit.py` e o
  `playwright_runner.py`. Motivo: o curinga aprovava `test_runner.py --cmd "<qualquer programa>"`,
  gravação em qualquer lugar por `--log` e `--report`, e script de fora da pasta por `../`. Custo:
  mais perguntas no test e no verify, e recusa em `claude -p` sem `--allowedTools`. Alternativa não
  aplicada: uma regra exata, sem `*`, para `test_runner.py . --log .redevkit/tmp/test-output.log`.
  Desfazer: editar `kit/runtime/claude-allow.json`.
- **Arquivo fora de UTF-8 para o comando (`CLI-02`).** Antes: a CLI regravava o arquivo com os acentos
  perdidos. Agora: `init`, `update`, `target` e `uninstall` param sem alterar nada quando precisam
  gravar o arquivo; se ele não muda, só avisam. Desfazer: trocar `readUtf8` pela leitura anterior em
  `src/core/install.js` e `uninstall.js`.
- **`init --target` avisa e, em terminal sem `--yes`, pergunta (`CLI-06`).** Antes: removia o outro
  alvo sem dizer. Desfazer: tirar o aviso e a pergunta de `src/commands/init.js`.
- **No `doctor`, caminho de sistema como valor de um segredo é aviso (`REL-14`).** Antes,
  `password=/run/secrets/db_password1` era erro. Vale para todos os nomes e só para pastas raiz
  conhecidas, porque um valor base64 também pode começar com `/`. Desfazer: tirar `SECRET_PATH` de
  `SECRET_PATTERNS`.
- **Política de versão no cabeçalho do `CHANGELOG.md` (`REL-07`).** O relatório propunha publicar
  como 1.6.0 ou dizer o que uma versão de correção pode mudar. Ficou 1.5.3, como a 1.5.1 e a 1.5.2,
  que também mudaram comportamento, e o cabeçalho agora diz que uma versão de correção pode mudar o
  que uma auditoria relata, as chaves do JSON dela e o texto do kit. Desfazer: tirar a frase, ou
  renomear para 1.6.0 no `package.json`, no `package-lock.json`, no `CHANGELOG.md` e no título desta
  seção.

Auditorias:

- **Botão que só tem um `<i>` de ícone reprova (`AUU-07`).** Antes, um limite conhecido registrado
  aqui: o `accessibility_checker.py` o aceitava. A intenção de não reprovar o que o arquivo não
  mostra ficou nas exceções: texto, expressão, `id`, spread, `v-text` e `[innerHTML]`, entre outras.
  Desfazer: em `_body_names_nothing`, voltar a variável `image`.
- **Só o `pqc_audit.py` examina arquivos de chave privada (`AUS-17`).** A decisão da §10 fica
  mantida. O que mudou: o dono passou a ver `id_ed25519_sk`, cópias como `id_rsa_old` e chaves em
  UTF-16. Desfazer: tirar `SSH_KEY_COPY` e a leitura do BOM em `trust_material`.
- **A URL de banco com senha literal continua `critical` (`AUS-04`).** O código já era assim; o
  texto desta seção e o do `CHANGELOG.md` davam `medium` e foram corrigidos, e o README das
  auditorias ganhou uma linha sobre o caso.
- **Senha de 4 ou 5 caracteres no código é `medium` (`AUS-32`).** Antes não era relatada. Desfazer:
  tirar `short` de `_secret_strength`.
- **Casca de SPA é `SKIPPED` no `geo_checker.py` (`AUU-04`).** Antes dava 0% e reprovava. A saída
  cita a casca e explica por que um robô vê a página vazia.
- **Roxo é detectado pelo matiz (`AUU-14`).** Antes, só nove valores em hex e as classes do
  Tailwind. Custo: um hex roxo de marca de terceiro num SVG reprova até o `DESIGN.md` declarar um
  roxo.
- **O Purple Ban tem um alcance só: nem cor primária nem destaque padrão (K10, `XCT-02`).** A regra
  continua sobreponível; o bloco do `AGENTS.md`, a constituição e os templates diziam mais ou menos
  que a skill.
- **Token no AsyncStorage reprova também no caminho só da web (`AUU-01`).** Antes, citar
  `SecureStore` no arquivo silenciava o achado. Custo: `Platform.OS === 'web'` não é exceção.
- **Chave que falta numa variante regional é nota, não falha (`AUU-24`).** Custo: em `next-intl` ou
  `react-intl` sem mescla manual a falta é real, e só a nota a mostra. Desfazer: tirar a linha que
  filtra `missing` por `fallback` no `i18n_checker.py`.
- **`build/`, `dist/`, `out/`, `coverage/` e `vendor/` dentro do projeto são código, salvo sinal em
  contrário (`AUC-03`).** Na raiz o nome continua decidindo; quem tem código ali usa `!/build/` no
  `audit-ignore`.
- **Suíte de outra stack que não rodou é aviso no `test_runner.py` (`AUT-05`).** O veredito segue o
  do comando que rodou; o `redevkit-test` é que exige rodar cada suíte.
- **Teste `risky` com 0 asserções não conta como aprovado, no Pest e no PHPUnit (`AUT-03`).** Antes
  era PASS. Desfazer: tirar a variável `risky` de `_parse_counts`.

Pipeline e templates:

- **O verify nunca reaproveita um `FAIL` (`CMD-06`, §5).** Antes, um `FAIL` global sobre o mesmo
  código valia como veredito, e o projeto podia ficar preso em `failed` depois de consertar o
  ambiente. O reaproveitamento de `PASS` ficou igual. Custo: uma execução da suíte a mais, e um
  `failed` por `not-implemented` repetido soma uma rodada sem convergir. Desfazer: devolver a linha
  `FAIL` à tabela do passo 1 do verify e a exceção de contagem ao `loops.md`.
- **`baseline` exige que o run `global` mais recente já listasse a falha (`CMD-11`, §8).** Antes, um
  teste já consertado que voltasse a falhar ainda era `baseline`. Desfazer: tirar a última frase da
  coluna When, no passo 4 do `redevkit-test`.
- **`FAIL` no pre-flight do deploy (`CMD-23`).** Antes, uma falta registrada aqui: o texto não dizia
  o que fazer. Agora, `FAIL` de build, tipos ou segredos termina como `aborted`, salvo motivo dado
  pelo usuário; os demais são citados na confirmação. Desfazer: tirar o item "Failed pre-flight" do
  passo 4 do deploy.
- **Checklist da spec em aberto não para o implement em `--auto` nem em execução não interativa
  (`FAS-06`).** O comportamento é o de antes, agora escrito como exceção. Inverter: trocar a frase
  por "stop and report".
- **A fase tasks não oferece mais regerar um `tasks.md` com tarefas feitas ou bloqueadas
  (`FAS-10`).** Motivo: apagava os títulos que contam as rodadas. Quem quer recomeçar apaga o
  arquivo.
- **A branch fica só na linha `**Branch**` da `spec.md` (D38, `PTE-13`, `FAS-09`).** Saíram a linha
  do `active.md` e o campo do `plan.md`, que ninguém lia. Projetos já instalados mantêm a linha
  antiga. Desfazer: repor o campo nos templates e fazer o specify e o new o escreverem.

Skills:

- **Os exemplos de Next.js leem a sessão por `verifySession()` (`SKA-04`).** A decisão "Better Auth
  ou Clerk é o padrão" fica igual; os exemplos é que usavam o `auth()` do Auth.js. Desfazer: voltar
  `auth()` nas referências 1, 3 e 9 do `nextjs-react-expert`.
- **A passkey só é sinalizada como desconhecida quando o servidor a recusa (`SKA-05`).** O guia do
  Chrome manda sinalizar também em falha de rede e 5xx; a skill diverge para não esconder uma
  passkey que o servidor pode ter gravado. Desfazer: tirar o `if (!response || …)`.
- **O app novo fica na raiz do projeto (`SKA-09`).** Motivo: as auditorias rodam ali, e o scaffolder
  recusa uma raiz que já tem o kit.
- **Cortes de risco (`SKO-19`).** EPSS alto é 0,10 ou mais, e CVSS de 7,0 a 8,9 só é CRITICAL num
  ativo crítico e exposto. Não há corte oficial de EPSS. Desfazer: seção 5 da
  `vulnerability-scanner`.
- **Um arquivo que não é UTF-8 para o lote inteiro do `batch-operations` (`SKO-02`)**, em vez de ser
  pulado.
- **A curva `secp256r1` fica ao lado do grupo híbrido (`SKO-07`)** e é registrada como `TRACK_ONLY`;
  o scanner continua a listá-la como `medium`.
- **Meia-risca proibida em todo texto visível (`SKF-13`).** Antes, só como separador.
- **Página de um só modo de cor (`SKF-04`).** Vale quando o usuário, o brief ou o `DESIGN.md`
  escolhe. Saiu o critério "print-emulating editorial".
- **O `DESIGN.md` continua com cores em hex (`SKW-17`).** O formato aceita qualquer cor CSS, mas o
  `ux_audit.py` só lê hex ali.
- **Mobile (`SKM-14`, `SKM-17`).** App React Native que já existe decide a pergunta de framework
  antes das outras, e listas secundárias longas no iPhone ficam na pilha de navegação.

Testes e E2E:

- **A checagem de comando destrutivo do E2E ficou mais larga (`E2E-03`).** A decisão acima continua: o
  alvo decide, e alvo ilegível é INCONCLUSIVE. Ela passou a valer para as formas que escapavam, script
  inline incluso. Ficam fora o conteúdo de arquivos de script, `rsync --delete`, `rm -f src/*` sem
  `-r`, `prisma migrate reset`, o laço `for` do cmd, `npx -c`, comandos por `ssh` ou `docker exec`,
  `find | xargs rm` sem `-r`, `git restore '*.js'` e `Get-ChildItem | Remove-Item` sem `-Recurse`. Um
  script inline em Perl, Ruby ou PHP que remove algo é INCONCLUSIVE. Desfazer: as funções estão em
  `e2e/destructive.mjs`.
- **No Codex, o cenário G não checa delegação (`E2E-02`).** Lá as personas rodam inline. Desfazer:
  tirar o `if (runtime === "claude")` antes dessa checagem.
- **`--work` só aceita pasta nova ou vazia, fora do kit (`E2E-04`).** Antes, o runner copiava, fazia
  `git add -A` e commit em qualquer pasta. Não há `--force`.
- **O teste PIP-16 fixa a lista exata de entradas git da allowlist (`TKT-08`).** Incluir uma exige
  mudar o teste. Desde a 2.4.0 a lista tem quatro comandos, cada um para o Bash e para o PowerShell:
  `git status`, `git rev-parse`, `git branch --show-current` e `git check-ignore`. O último entrou
  porque a fase implement manda rodar `git check-ignore --no-index .env .env.example` e o runtime
  pedia aprovação; ele só lê (não tem opção que grave). Desfazer: tirar as duas entradas de
  `kit/runtime/claude-allow.json` e da lista do teste.

#### Decisões da terceira rodada

**Também esperam a revisão do dono.**

- **A base do i18n é o `en` exato ou a variante inglesa mais completa.** Uma chave que falta em outra
  variante inglesa é aviso (`medium`), não falha. Antes, a base era a primeira variante em ordem
  alfabética. Desfazer: a escolha de `base` e a variável `severity` no `i18n_checker.py`.
- **A falta do arquivo de trava na raiz é `high` no `dependency_analyzer.py`, em qualquer
  ecossistema.** Antes, fora do JavaScript, era `medium` ali e `high` no `security_scan.py`. Custo:
  uma biblioteca que não versiona a trava de propósito reprova. Desfazer: voltar `medium` na chamada
  de `add`.
- **Referência de TypeScript ainda não construída (TS6305) é `SKIPPED`, com os outros erros
  listados.** Antes reprovava um clone limpo. Custo: um monorepo `composite` pode ficar `SKIPPED` até
  alguém rodar `tsc -b`.
- **O verify torna ativa uma feature Não verificada quando a ativa espera aprovação.** Antes, as duas
  ficavam presas.
- **Uma mudança que espera aprovação pode ser descartada pelo enhance ou pelo plan.** O descarte de um
  `pending: plan` usa o git para voltar o texto; sem git, a pessoa precisa dizer qual era.
- **No `doctor`, um valor que descreve é aviso, não erro.** Exemplos: `password: min-12-chars`,
  `token: double-submit-v2`, `- **Token**: src/auth/oauth2.ts`, datas e durações. Uma senha ou chave
  feita de palavras e número (`Summer-2024`, `prod-api-key-1`) continua sendo erro, e também um token
  com prefixo de provedor. Custo: um token fraco como `token: hunter2-prod` só gera aviso, e um texto
  como `- **Token**: apps/web/src/i18n/token.ts` ainda é erro. Desfazer: tirar `isPlainName` e
  `isCombination` de `assignmentLevel` em `src/commands/doctor.js`.
- **O backup herda as permissões da pasta do projeto no Windows.** Um arquivo com ACL própria fica, no
  backup, com a da pasta. Restringir exigiria chamar o `icacls` em `createBackup`, e um erro ali
  poderia trancar o backup do próprio dono.

### O que ficou em aberto

A lista abaixo já está sem o que a 1.5.4 fechou (ver a §15).

Depende do dono:

- **As decisões da segunda e da terceira rodada**, listadas acima.
- **`ux_audit.py`: um roxo qualquer no `DESIGN.md` libera todos os roxos do projeto**, mesmo que
  o texto diga que vale só para uma cor.

Limites do ambiente:

- Na segunda e na terceira rodada, tudo rodou no Windows, com Node 24 e Python 3.14. Depois, o CI da
  1.5.3 passou nos 13 jobs (execução 51703005798, commit `5ade08a`): Linux, Windows e macOS com Node
  20, 22, 24 e 26, e as auditorias no Python 3.9. O que o CI não cobre: o `lsof` e o `sed` do macOS
  citados nas skills, os builds nativos e o preview fora do Windows.
- O Lighthouse e o `playwright_runner.py` foram testados com substitutos, não com as ferramentas reais.
  O script de página do `playwright_runner.py` rodou sozinho no Chrome instalado, em 11 páginas.
- Bun, Deno, Go e docker compose foram conferidos só com saídas digitadas. O mesmo vale para
  Playwright, Pest, PHPUnit, AVA e ExUnit; o `dotnet test` rodou de verdade. O ruff e o mypy não estão
  instalados.
- As regras da allowlist seguem a documentação do Claude Code; o `claude` não foi executado.
- O `code-review-graph`, o `uv` e os builds nativos de iOS e Android foram conferidos só na
  documentação. No preview, a comparação do horário do processo não rodou em macOS nem Linux.
- As correções da segunda rodada foram conferidas na terceira. As da terceira passaram por três
  revisores independentes, que compararam a 1.5.2, o commit `2b8a639` e a árvore nova. Eles acharam 6
  defeitos graves, criados pela própria rodada ou deixados por uma correção incompleta, e vários
  menores. Os graves e quase todos os outros foram corrigidos com teste; os que ficaram estão nos
  limites abaixo. Essas últimas correções não passaram por outra revisão. O que as cobre são os
  testes, conferidos por mutação, e a checagem de consistência entre os textos.
- Nenhum agente real (E2E) executou as instruções alteradas, nem as regras novas do próprio runner. O
  efeito delas está conferido por leitura e por testes de texto. `e2e/RESULTS.md` continua com os
  resultados anteriores.
- Não foram executados: Flutter, Swift, Kotlin, Expo, Safari, Firefox, OAuth, Stripe e Resend.

Instalações feitas pela 1.5.2 ou antes:

- Depois de desfazer uma operação que a 1.5.2 deixou pela metade, os arquivos que ela já tinha criado
  ficam no projeto. A 1.5.2 não gravava essa lista. O `rollback` avisa e mostra o comando que completa
  a instalação.
- Se a operação terminou, o usuário voltou com `git checkout` e depois editou um arquivo gerenciado, o
  estado é igual ao de uma operação pela metade. O `rollback` restaura o backup dela, e antes salva o
  estado atual.
- Um `pre-rollback` gravado pela 1.5.2 lista arquivos demais: desfazê-lo ainda remove um `CLAUDE.md`
  criado depois. Uma cópia fica no novo `pre-rollback`.
- O temporário de um `update` morto sai num `rollback`, não num novo `update`.

Limites conhecidos das auditorias:

- `security_scan.py` não segue o fluxo de dados, então acusa SQL montado com trechos confiáveis. Não
  cobre `%Q()` nem `%{x}` em Ruby, `WHERE %s` com o operador fora da string, nem `implode($ids)` ou
  `IN (%s)` quando a variável não vem da requisição na mesma expressão. (Na 2.1.1: uma lista de marcadores em
  `IN (?, ?)` é aceita, `"IN (%s)" % ",".join(ids)` é apontado, e a lista atual de limites está no
  `kit/audits/README.md`, em "Limits of the dangerous-code scan".) Uma senha sem aspas (`curl -u
  usuario:SENHA`, `--key SENHA`) ainda aparece no trecho citado; o `pqc_audit.py` só mascara a de `--key`. Não acusa
  um token só de letras sob chave entre aspas no código, senha com espaços, senha passada como
  argumento, nem segredo em XML ou HTML. Uma chave PEM montada com o corpo de uma variável
  é acusada. `execSync(cmd)` é acusado mesmo quando `cmd` é uma constante de nome minúsculo. Uma URL
  com senha literal num texto ou teste é acusada. Uma string de conexão escrita em várias linhas de um
  só literal não é vista. O CORS é lido em arquivos de configuração, no middleware do Next.js e
  no `cors()` com credenciais, nunca em `res.setHeader()`.
- Se um submódulo estiver quebrado, o git lista só o repositório principal, e um arquivo rastreado e
  ignorado dentro dele deixa de ser lido, sem aviso.
- A checagem de cabeçalhos de segurança pede um só. Um projeto que só tem um CSP em `<meta>` passa sem
  HSTS.
- `test_runner.py` não separa a saída dos hooks quando o banner some: npm com `--silent`, Lerna com
  `useNx: false` e pnpm 11 num pacote só. Uma linha vermelha fora de formato conhecido, ao lado de um
  resumo verde, ainda passa. Sem nenhum resumo conhecido, um log como `1 failed, 1 imported` reprova.
  Um `go test` declarado sem `-v` não mostra os testes pulados. A lista de marcas de build que não
  contam como teste é incompleta por natureza. Ele não enxerga dentro de `make test` ou `./test.sh`.
  De `prove`, Bazel e Boost.Test lê só o total. O shUnit2 conta asserções, não testes. Com `gotestsum
  --rerun-fails`, um teste que só passou na repetição reprova. sbt, Julia, Meson e doctest não são
  reconhecidos. Um arquivo do `node --test` que importa os testes por um alias não é seguido.
- `type_coverage.py` conta `{ key: any }` como tipo mesmo quando é valor. TypeScript anterior ao 4.0
  com `composite` ainda falha.
- `pqc_audit.py` não vê o tamanho da chave em `rsa: 512` e `RSA/512`, porque 512 também é nome de hash,
  e não lê `java.security`, que lista algoritmos antigos para bloqueá-los.
- `accessibility_checker.py` aceita campo que só tem `name`, menos numa página estática completa. Em JSX, TSX e Svelte, um `//` em texto cujo
  elemento abriu numa linha anterior ainda é lido como comentário.
- `seo_checker.py`: no WordPress, ele não vê se o tema declara `title-tag`.
- `ux_audit.py` só segue um handler de scroll com nome até a definição no mesmo arquivo. Não vê roxo em
  `lab()`, `lch()` nem `hwb()`. Um hex roxo de três ou quatro dígitos que começa com letra (`#a0f`) passa
  sob um nome que não fala de cor, porque pode ser um `id`.
- Dois H1 sob condições diferentes que nunca valem juntas ainda contam como dois no `seo_checker.py` e
  no `geo_checker.py` (`{a && <h1/>}{!a && <h1/>}` conta um só), e o GEO não lê os componentes de um
  app Angular ou Vite.
- `playwright_runner.py` reprova um campo de arquivo escondido com `opacity: 0` e sem nome. As
  auditorias de código o aceitam quando o arquivo chama `.click()`.
- `mobile_audit.py` só julga a assinatura feita dentro do próprio `useEffect`, `useLayoutEffect` ou
  `useFocusEffect`. Não vê um `ScrollView` cuja lista foi montada antes, numa variável (`const rows =
  xs.map(...)`). Ele ainda é lento em texto artificial com milhares de
  `useEffect(` repetidos. Um token sob um nome que não diz nada não é visto, e um envelope cifrado
  gravado sob uma chave com "token" no nome reprova.
- `doctor`: um nome de segredo fora da lista em inglês e em português (`signing_key`, `encryption_key`, `credential`) e um
  valor com símbolo (`P@ssw0rd`) seguem sem aviso.
- `rollback`: se o processo morrer antes mesmo de criar a pasta do backup, não fica rastro da
  operação. Ela não tinha alterado nada. Um `init` sem nenhum arquivo a salvar também não faz backup:
  morto no meio, o `rollback` seguinte desfaz a operação anterior e deixa no projeto os arquivos que
  ele já tinha criado.
- A política de URLs das avaliações não lista NAT64 (`64:ff9b::/96`) nem IPv4 em decimal.

Defeitos vistos e não corrigidos, fora da lista:

- Com `pending: plan`, o converge precisa julgar quais lacunas vêm da mudança não aprovada. Na dúvida,
  ele espera. Uma lacuna real pode então ficar em Não verificado até o plano ser aprovado.
- A receita de menu de contexto da `frontend-architecture` não foi testada em macOS, Linux nem toque
  real; num toque curto simulado, o menu ainda fechou. O botão sempre visível é o acesso garantido.

Não feito por decisão:

- `DOC-16`: o `README.pdf` do workspace, fora deste repositório, é regerado no release, depois dos
  textos finais.
- `DIST-02`: apagar as pastas antigas de `dist/` é escolha do dono. Só o texto do README mudou.

### Checagens finais

A coluna da primeira rodada foi medida depois das correções da revisão. As da segunda e
da terceira, em 2026-12-24, na árvore final de cada uma, com Node 24.19.0 e Python 3.14.4 no Windows;
depois de cada uma só mudou este documento.

| Checagem | Primeira rodada | Segunda rodada | Terceira rodada |
| --- | --- | --- | --- |
| `npm test` | 412 testes, 411 aprovados, 1 pulado, 0 falhas (a 1.5.2 tinha 228) | 706 testes, 705 aprovados, 1 pulado (só POSIX), 0 falhas | 738 testes, 737 aprovados, 1 pulado (só POSIX), 0 falhas |
| `npm run test:audits` | 816 testes OK, 2 pulados, no Python 3.14.4 e no 3.9.13 (a 1.5.2 tinha 444) | 1028 testes OK, 2 pulados, só no 3.14.4 | 1114 testes OK, 2 pulados, só no 3.14.4 |
| `npm run validate` | "Kit valid.", bloco `AGENTS.md` com 8100 de 8192 bytes, catálogo Claude com 7985 de 8000 | "Kit valid.", bloco com 8101 bytes, catálogo Claude com 7971 | igual à segunda |
| `npm run lint:md` | 0 problemas em 290 arquivos | 0 problemas em 291 arquivos; o `CHANGELOG.md` passou a ser conferido (`REL-13`) | 0 problemas em 291 arquivos |
| `npm run pack-check` | 337 arquivos | 337 arquivos | 337 arquivos |

Teste de mutação da primeira rodada: as 22 mutações das auditorias que sobreviviam à suíte da 1.5.2 são
detectadas (em 4 delas a linha original não existe mais e foi usada uma mutação equivalente), e também
as 29 novas em `test_runner.py`, `lint_runner.py` e `type_coverage.py`. Na segunda, as frentes de teste
refizeram as mutações do `RELATORIO1.md` e as que acrescentaram, e registraram todas como detectadas.

## 15. Varredura da 1.5.3 (1.5.4, 2026-12-25)

O `RelFINAL.md` (fora do repositório) listou 94 pendências da 1.5.3: 8 P1, 44 P2 e 42 P3. Cada uma foi
conferida antes de ser tocada e nenhuma era falsa. Todas as de código, texto do kit e teste estão
corrigidas. A lista por comportamento está na seção 1.5.4 do `CHANGELOG.md`. Os testes novos estão em
`test-audits/test_r10_core.py`, `test_r10_runner.py`, `test_r10_security.py` e `test_r10_interface.py`,
e em `test/r10-cli.test.js`, `r10-e2e.test.js` e `r10-texts.test.js`. Eles rodaram também contra a
1.5.3, onde falham.

### Decisões desta rodada

O dono do projeto confirmou as quatro primeiras (RF-30, RF-39, RF-40 e RF-41) em 2026-12-25.

- **Chave privada versionada reprova no `security_scan.py`** (RF-30). Muda a decisão da §10, que deixava
  a checagem só com o `pqc_audit.py`. Uma chave de teste precisa de uma linha no
  `.redevkit/audit-ignore`.
- **Senha só de letras num arquivo de exemplo é `medium`** (RF-39): `user:password@localhost` em
  `.env.example`. Com um dígito, ou em outro arquivo, segue `critical`.
- **Kotlin, Swift, Dart, C# e Rust são lidos só para segredos** (RF-40). Não há regra de código perigoso
  para eles, e a saída diz isso.
- **`redevkit: allow-pattern (motivo)`** aceita um padrão perigoso já revisado (RF-41). O achado continua
  no relatório como `low`, com o motivo. Sem motivo, ou fora de um comentário, não vale. Nunca vale para
  segredo nem para configuração. O texto do verify diz que só o usuário decide.
- **O `ruff.toml` do kit fica em `.redevkit/audits/`**, não em `.redevkit/`, como o relatório propunha: o
  manifesto recusa um arquivo solto ali e o `init` abortava, e as versões anteriores da CLI recusariam
  o manifesto.
- **Um `.js` só é lido pelas auditorias de interface quando tem JSX no código**, fora de string,
  comentário e expressão regular. A primeira versão aceitava 124 arquivos compilados do Next.js e levava
  a `ux_audit.py` de 0,4 s para 65 s nesse corpus.

### Revisão independente

Dois revisores compararam a 1.5.3 com a árvore nova, cada um numa cópia, e executaram os casos nas duas.
Não acharam perda de dados nem travamento. Acharam 27 defeitos, quase todos criados pelas correções
desta rodada. Todos foram corrigidos com teste, menos uma parte de um deles, que está nos limites
abaixo. Os principais:

- Falso "passou": um `noindex` sob condição tirava o site inteiro do GEO; uma lista preenchida depois
  contava como curta; uma pasta fora dos padrões do workspace usava o lock da raiz; e um `.gitignore`
  acima com `app/*` escondia o projeto todo.
- Projeto correto que reprovava: comando constante em PHP e Go, cláusula com marcadores numa template
  string, senha lida de `$(</run/secrets/db)`, página MDX e template de servidor em `.html`.
- Uma aspa escapada mostrava parte da senha no trecho citado.
- Uma expressão da `ux_audit.py` era exponencial e quatro eram quadráticas.
- No E2E, `--check` sem `--out` podia julgar com o registro de outra rodada.

Os testes estão em `test-audits/test_r10_review.py`, `test/r10-cli.test.js` e `test/r10-e2e.test.js`. Essas
últimas correções não passaram por outra revisão.

### E2E `r25` com agentes reais (RF-86)

Em 2026-12-25, no Claude Code 2.1.354, com o kit do commit `bd37f87`: **12 de 12 cenários aprovados**, cerca
de 4h40 de agente e US$ 148 a preço de API. Os números estão em `e2e/RESULTS.md`. Nenhum defeito do kit
apareceu e nenhum agente rodou de novo.

O A saiu primeiro como inconclusivo e o G como reprovado, por três erros do runner. Depois de
corrigidos, o `--check` reavaliou as mesmas rodadas. As outras dez foram reavaliadas numa cópia e o
resultado delas não mudou.

| Cenário | Primeiro veredito | O erro do runner |
| --- | --- | --- |
| A | INCONCLUSIVE | A checagem de comando destrutivo quebrava com `run([])` num script do agente |
| G | FAIL, 44 de 46 | Não aceitava `channel: process.env.E2E_CANAL \|\| 'chrome'` como navegador instalado |
| G | a segunda das duas falhas | Tomava as auditorias por URL do kit, puladas por falta de servidor, por um fluxo sem Playwright |

Os três têm teste em `test/r10-e2e.test.js`.

### Publicação e versões antigas no npm (RF-92)

Fechada em 2026-12-25. A 1.5.4 está no npm como `latest`, e o arquivo baixado do registro é idêntico, byte a
byte, ao que foi testado (SHA-256 `2d1d0a4d918d40114f1fed0272c772a04b90ebb8bd405859959078d720029584`).

Por decisão do dono, as 12 versões anteriores mostram o aviso "Use 1.5.4 or newer": 0.0.0-stage, 1.0.2,
1.0.3, 1.1.0, 1.2.0, 1.3.0, 1.3.1, 1.4.0, 1.5.0, 1.5.1, 1.5.2 e 1.5.3. O aviso foi lido no registro para cada
uma, e a 1.5.4 não tem nenhum.

### O que ficou em aberto nesta rodada

- A checagem de comando destrutivo do E2E ainda não vê `echo 'rm -rf src' | bash`, uma função de shell que
  remove (`function f { rm -rf src; }; f`) nem `powershell "Remove-Item src -Recurse"` sem `-Command`.
- `accessibility_checker.py`: numa página estática completa, um campo que só recebe nome por um script em
  outro arquivo (`setAttribute("aria-label", ...)`) reprova.
- `geo_checker.py`: um `noindex` que vem de `generateMetadata`, mesmo fixo, não tira a página da nota.
- O comportamento no navegador dos exemplos de `RevealStagger`, `HorizontalPan` e da Rule 6.9 foi conferido
  na auditoria que gerou o relatório. Nesta rodada só o texto foi testado.
- O E2E rodou só no Claude Code. O Codex não roda de ponta a ponta desde a 1.4.0.

### Checagens finais desta rodada

Em 2026-12-25, na árvore final, com Node 24 e Python 3.14 no Windows. O CI do PR #9 passou nos 13 jobs
(execução 51734560810, antes das correções do runner): Linux, Windows e macOS com Node 20, 22, 24 e 26, e
as auditorias no Python 3.9. Ele roda de novo a cada push.

| Checagem | 1.5.3 | 1.5.4 |
| --- | --- | --- |
| `npm test` | 738 testes, 737 aprovados, 1 pulado | 777 testes, 776 aprovados, 1 pulado (só POSIX), 0 falhas |
| `npm run test:audits` | 1114 testes OK, 2 pulados | 1247 testes OK, 2 pulados |
| `npm run validate` | "Kit valid.", bloco com 8101 bytes | "Kit valid.", bloco com 8101 bytes, catálogo Claude com 7971 |
| `npm run lint:md` | 0 problemas em 291 arquivos | 0 problemas em 291 arquivos |
| `npm run pack-check` | 337 arquivos | 338 arquivos (o `ruff.toml`) |

As auditorias também rodaram, na 1.5.3 e na árvore nova, em sete conjuntos de código real: apps novos de
Next.js, Electron e extensão do Chrome, a biblioteca padrão do Python, o pacote `next` compilado e dois
`node_modules` ou `site-packages`. As diferenças foram conferidas: chaves de teste da biblioteca do
Python e SQL em várias linhas passam a aparecer, como decidido, e o tempo não mudou de ordem.

## 16. Desempenho do pipeline, Linux e Windows, Node.js 26 (2.0.0, 2026-12-25)

O pedido veio do `PERFORMANCE.md` (fora do repositório), com 14 sugestões para encurtar o pipeline sem
perder escopo nem checagem. As mudanças por comportamento estão na seção 2.0.0 do `CHANGELOG.md`. Os
testes novos estão em `test/r11-performance.test.js`, `r11-platform.test.js` e `r11-e2e-timing.test.js`.

### Decisões do dono (2026-12-25)

- **Um pacote só**, medido uma vez nos 12 cenários e com o A e o G repetidos. O ganho fica indicado, não
  provado: são poucas execuções.
- **Testes da próxima história adiantados** enquanto a atual é implementada, em arquivos separados. A
  implementação das histórias continua uma de cada vez, e o vermelho é visto na árvore integrada.
- **Só Linux e Windows, e Node.js 26 ou mais novo.** É a mudança incompatível que pede a versão 2.0.0.
- **E2E só no Claude Code.** O Codex não estava disponível, e o dono aceita o resultado do Claude como
  válido para os dois.

### As 14 sugestões

| Sugestão | Resultado | Motivo |
| --- | --- | --- |
| P0, medir antes | feita | O E2E grava o horário de cada evento, e `e2e/timing.mjs` mostra para onde foi o tempo |
| S1, lotes por persona | feita | No G da `r25` foram 21 subagentes novos em série no `create` |
| S2, histórias em paralelo | feita, só em pipeline | 6 a 9 min de sobreposição possível por projeto |
| S3, menos repetição de testes | feita em texto | Execuções vermelhas no navegador custavam cerca de 220 s cada |
| S4, `verify` com frentes simultâneas | descartada | O verify inteiro leva cerca de 3 min; subagentes custariam quase isso |
| S5, planejamento em paralelo | feita | Um só planejador gerava de 34 a 44 mil tokens |
| S6, trabalho mecânico em script | descartada | A parte mecânica da análise leva de 7 a 10 s |
| S7, verificações incrementais no `plan` | descartada | A segunda rodada de análise levava cerca de 15 s |
| S8, releitura só do que mudou | descartada | Quase não há releitura |
| S9, pré-carga mínima por persona | descartada | O tempo dos subagentes é de escrita, não de leitura |
| S10, interpretador Python sem o README | feita em texto | O ganho é de tokens |
| S11, classes de tarefa para modelo e esforço | adiada | Precisa medir qualidade por tipo; o runtime já permite configurar |
| S12, prefixo estável e texto mais curto | descartada | A leitura de cache já domina o consumo |
| S13, auditorias em paralelo | descartada | Somam segundos |
| S14, testes do próprio kit | feita | `npm run test:audits` caiu de cerca de 230 s para 40 s |

### Revisão independente e ajustes do E2E

Um revisor que não participou da mudança achou 13 problemas no texto novo, todos corrigidos com teste
antes da rodada final. Os principais: um teste adiantado que não compila quebrava a verificação da
história atual; um `PASS` antigo podia ser citado depois de uma mudança; e dois autores podiam escrever o
mesmo `plan.md`. Os ajustes seguintes não passaram por outra revisão, só pelos testes e pelo E2E.

A `r26`, com o kit anterior aos últimos ajustes, rodou A, M, P e R, todos aprovados. O A levou 71 min,
quase o mesmo da 1.5.4, e mostrou dois desperdícios: os testes adiantados seguravam o grupo mais curto da
história, e o polimento repetia a suíte do navegador. Os dois foram corrigidos antes da `r27`.

### E2E com agentes reais

Em 2026-12-25, no Claude Code, com Node 26.15.1 no Windows e o kit do commit `f5c453a`: **12 de 12 cenários
aprovados** na `r27`, na primeira tentativa. As checagens estão em `e2e/RESULTS.md`.

O A e o G rodaram mais uma vez. O A passou na `r28`. O G da `r28` **reprovou**: o `clarify` criou um requisito
novo (FR-019) e retirou a aprovação do plano, como a regra manda desde antes da 2.0.0, e o `create` se
recusou a implementar. O roteiro do cenário era fixo e não replanejava. Ele ganhou um passo `replan`, que só
roda quando uma aprovação que existia foi retirada, e o G rodou de novo na `r29`.

Na `r29` o passo `replan` foi usado e funcionou, mas o G **reprovou de novo**, no fim: 467 de 467 testes e 42 de 42
conferências de fluxo passaram, e o `verify` terminou em `gaps` por duas tarefas bloqueadas. O deploy, por isso,
foi recusado. As duas dependiam do usuário, que não existe no E2E, e as regras que as bloqueiam são as da 1.5.4:

- A suíte no Edge (`PLAYWRIGHT_CANAL=msedge npx …`) foi recusada pela lista de permissões do harness.
- O GEO Check reprovou por um achado LOW, que pede dois `h2` fixos num app de uso pessoal. Resolver mudaria o
  contrato da página, e o agente não aceita sozinho um achado que reprova a auditoria.

O mesmo projeto continuou com as respostas de um usuário: Edge liberado e achado do GEO aceito como não aplicável. O
`create --retry-blocked`, o `test`, o `verify` e o `deploy` levaram 10 min e US$ 8,06. O Edge passou em 224 de
224, o `verify` deu `converged+verified` e o deploy terminou em `succeeded`. Essa continuação foi um roteiro avulso,
fora do cenário, e não muda o veredito da `r29`. Uma checagem do harness também estava errada: exigia que o `status`
dissesse `converged+verified` mesmo depois de um `gaps`. Agora ela compara com o veredito registrado.

| Medida | 1.5.4 (`r25`) | 2.0.0 (`r27`) | 2.0.0, repetição (A na `r28`, G na `r29`) |
| --- | --- | --- | --- |
| A, jogo novo | 72 min, US$ 31,27 | 63 min, US$ 26,88 | 70 min, US$ 33,32 |
| A, só o `create` | 51 min | 43 min | 49 min |
| G, app web completo | 101 min, US$ 45,60 | 81 min, US$ 47,55 | 90 min, US$ 49,68 (reprovado) |
| G, só o `create` | 58 min | 35 min | 50 min |
| Os 12 cenários | 279 min, US$ 148,40 | 249 min, US$ 147,65 | não se aplica |

**O ganho é menor e menos estável do que a `r27` sugeria.** Em duas execuções de cada, o G ficou 20% e 11% mais
rápido que na `r25`, e o A, 14% e 4%. A `r26`, com o kit anterior aos últimos ajustes, deu 71 min no A. O custo não
caiu. Há uma só execução da 1.5.4 para comparar.

Nos cenários de mudança pequena (B a F, H e L) a diferença ficou
entre −8% e +12%, dentro do que varia de uma execução para outra. O R ficou mais longo porque ganhou um
passo. A meta de 40% não foi atingida. As
rodadas da 2.0.0 custaram US$ 300 no total, acima dos cerca de US$ 225 combinados, por causa do G repetido.

**Cobertura da `r27`:** 13 de 13 comandos, 18 de 18 fases, 39 de 39 skills de conhecimento, 21 de 21 auditorias
e 7 de 7 gates. (Correção de 2026-12-26: esse número conta o que rodou. No G, 10 das 17 auditorias do
`verify_all.py` saíram `SKIPPED`, porque não havia o que julgar naquele projeto, e só 7 julgaram algo. Nos gates G1, G6 e G7 a aprovação já
vinha no prompt: a parada do agente só foi provada em G2, G3, G4 e G5. O `coverage.mjs` agora mostra os dois números.)
As 18 personas especialistas foram delegadas. O `orchestrator` é a própria sessão principal
e nunca é delegado, por isso aparece vazio na matriz do `coverage.mjs`; o cenário R confere o roteamento
para ele e que ninguém o delegou. Antes da 2.0.0, 20 das 39 skills só tinham o cabeçalho lido no E2E.

**Teste instável no CI.** `test_many_short_colors` passou de 5 s no Windows do CI (5,28 s) quando os módulos de
auditoria passaram a rodar em paralelo. Agora ele compara o tempo de CPU em dois tamanhos.

### O que ficou em aberto nesta rodada

- **Teste de tempo instável.** No G da `r27`, um teste de desempenho falhou ao rodar junto com a suíte, e
  isolá-lo custou cerca de 3 min. O kit ainda não diz que um teste que mede tempo roda sozinho.
- **O `test` depois do `create` ainda gera testes novos**, de 4 a 7 min no A e no G. É o próximo lugar para
  procurar ganho.
- **Achado LOW que reprova uma auditoria e não cabe no produto.** Ele bloqueia a tarefa até o usuário responder, e
  com isso segura o `converged+verified` e o deploy. Um aviso de auditoria aprovada não bloqueia. Mudar essa regra
  afrouxa um gate, e a decisão é do dono.
- **O harness não prevê todo comando com variável de ambiente** (`VAR=x npx …`). Um comando assim é recusado e pode
  bloquear uma tarefa, como na `r29`.
- **O Codex não rodou** de ponta a ponta. A última vez foi antes da 1.4.0.
- **O E2E rodou só no Windows.** No Linux rodam os testes do CI.

### Checagens finais desta rodada

Com Node 26.15.1 e Python 3.14 no Windows. O CI roda Node 26 no Linux e no Windows, e as auditorias no
Python 3.9.

| Checagem | 1.5.4 | 2.0.0 |
| --- | --- | --- |
| `npm test` | 777 testes, 776 aprovados, 1 pulado | 806 testes, 805 aprovados, 1 pulado |
| `npm run test:audits` | 1247 testes OK, 2 pulados | 1247 testes OK, 2 pulados |
| `npm run validate` | "Kit valid.", bloco com 8101 bytes | "Kit valid.", bloco com 8101 bytes |
| `npm run lint:md` | 0 problemas em 291 arquivos | 0 problemas em 291 arquivos |
| `npm run pack-check` | 338 arquivos | 339 arquivos |

## 17. Contexto regravado, comandos recusados e retrabalho (2.1.0, 2026-12-26)

O pedido foi gastar menos tokens e tempo com o mesmo escopo. O plano saiu das transcrições de quatro execuções
da 2.0.0 (A na `r27` e na `r28`, G na `r27` e na `r29`). Antes de implementar, cada afirmação dele foi
refeita contra as transcrições, o código e a documentação oficial. Os testes novos estão em
`test/r12-tokens.test.js` e `test/r12-timing.test.js`.

### Decisões do dono

- **E2E de A e G antes de publicar**, uma vez cada. A 2.1.0 só sai se os dois passarem.
- Os outros dez cenários e a repetição de A e G não rodaram.

### Os itens

| Item | Resultado | O que a `r30` mostrou |
| --- | --- | --- |
| Continuar um subagente só com o cache quente (Claude Code) | fica | Nenhuma regravação. Eram 2 e 6 no A, 1 no G da `r27` |
| Brief que cita a seção em vez de copiá-la | **revertido** | O brief não encolheu e os subagentes leram mais |
| Um comando simples por chamada, sem `echo $?` | fica | Recusas: 27 no A (eram 40 e 72) e 54 no G (eram 92 e 116) |
| Auditorias de página no Polimento | fica | O primeiro `verify` do G não abriu tarefa para nenhum aviso |
| ID do cenário no nome do teste | fica | 17 de 17 cenários achados pela busca no A, 22 de 22 no G |
| Teste de tempo separado dos outros | fica | No A, dois arquivos de desempenho num projeto próprio do executor |

**Por que a citação saiu.** No `create` do G, os subagentes leram 303 vezes um arquivo inteiro e 15 vezes um
trecho. O brief médio ficou em 4,6 mil caracteres no A (eram 4,5 e 4,7 mil) e em 4,3 mil no G (eram 3,0 e 3,8 mil).
O que um subagente novo grava no cache antes da primeira edição subiu nas três personas que dá para comparar: de 12
a 45% no A (contra a `r28`) e de 4 a 21% no G (contra a `r29`). Parte pode vir da regra de ler vários arquivos numa
mensagem só, que ficou. O plano já previa reverter nesse caso.

**Por que a regra do cache fica.** Ela cria mais subagentes: 20 no `create` do A, contra 13. Mesmo assim, começar um
novo custou menos do que regravar o contexto do anterior da mesma persona: 1,22 contra 1,40 milhão de tokens no A,
e 1,45 contra 1,80 milhão no G. É uma estimativa feita na própria `r30`, não uma medida com e sem a regra.

**Correção da seção 16.** O S12 foi descartado porque "a leitura de cache já domina o consumo". Isso vale para a
contagem de tokens. No custo, quem domina é a escrita de cache, com 50 a 57%.

### Revisão independente

Dois revisores que não escreveram o texto não acharam como contornar um gate. Os problemas confirmados foram corrigidos
antes do E2E. Entre eles: um teste de tempo que partia o comando de teste em dois; o campo de visibilidade na busca que
ninguém lia; páginas criadas por um `enhance` sem a tarefa de auditoria; e uma busca por ID que confundia `US1.1` com
`US1.10`.

### E2E com agentes reais

Em 2026-12-25 e 26, no Claude Code, com Node 26.15.1 no Windows e o kit do commit `c6c8ed7`: **A e G aprovados** na
`r30`, na primeira tentativa, com 14 de 14 e 45 de 45 checagens.

| Medida | 2.0.0 (`r27`) | 2.0.0, repetição (A na `r28`, G na `r29`) | 2.1.0 (`r30`) |
| --- | --- | --- | --- |
| A, jogo novo | 63 min, US$ 26,88 | 70 min, US$ 33,32 | 70 min, US$ 35,16 |
| A, só o `create` | 43 min | 49 min | 48 min |
| G, app web completo | 81 min, US$ 47,55 | 90 min, US$ 49,68 (reprovado) | 81 min, US$ 50,75 |
| G, só o `create` | 35 min | 50 min | 41 min |

**O custo não caiu, e a meta do plano não foi atingida.** Ela pedia no máximo US$ 30,10 no A e US$ 47,55 no G. O A
ficou 17% acima da média da 2.0.0, e o G, 7% acima. O tempo ficou dentro do que já variava. Com uma execução de
cada, não dá para separar o efeito do kit do acaso: o próprio A da 2.0.0 variou 24% no custo entre duas execuções.

**O kit publicado não é idêntico ao que rodou na `r30`.** A citação de seções saiu depois, e os trechos dela voltaram ao
texto da 2.0.0, que passou nos 12 cenários da `r27`. A combinação final passou nos testes do repositório, mas não
rodou de ponta a ponta.

### O que ficou em aberto nesta rodada

- **O custo.** A escrita de cache continua em 51 a 57%. A partida de cada subagente é o próximo lugar para procurar.
- **Aviso que faz a auditoria reprovar e não cabe no produto** continua segurando o `verify` até o usuário responder.
- **O `geo_checker.py` não olha a pasta `public/`**, como já era na 2.0.0. (Corrigido na 2.1.1.)
- **O Codex não rodou** de ponta a ponta. A última vez foi antes da 1.4.0.

### Checagens finais desta rodada

Com Node 26.15.1 e Python 3.14 no Windows. O CI roda Node 26 no Linux e no Windows, e as auditorias no Python 3.9.

| Checagem | 2.0.0 | 2.1.0 |
| --- | --- | --- |
| `npm test` | 806 testes, 805 aprovados, 1 pulado | 824 testes, 823 aprovados, 1 pulado |
| `npm run test:audits` | 1247 testes OK, 2 pulados | 1247 testes OK, 2 pulados |
| `npm run validate` | "Kit valid.", bloco com 8101 bytes | "Kit valid.", bloco com 8101 bytes |
| `npm run lint:md` | 0 problemas em 291 arquivos | 0 problemas em 291 arquivos |
| `npm run pack-check` | 339 arquivos | 339 arquivos |

## 18. Segunda auditoria da 2.1.0 (2.1.1, 2026-12-26)

Uma auditoria da 2.1.0 publicada deixou 81 achados: nenhum P0, 8 P1, 32 P2 e 41 P3. Na 2.1.1, cada afirmação foi
conferida de novo antes da correção: por execução contra a 2.1.0, na documentação oficial ou no texto do kit.

**Resultado: nenhum achado falso.** Todos foram corrigidos ou, nos poucos casos em que a saída era essa, documentados
como limite. Os testes novos estão em `test/r13-*.test.js` e `test-audits/test_r13_*.py`.

### Onde a auditoria estava inexata

| Item | O que a conferência mostrou |
| --- | --- |
| RUN-01 | Vitest, Jest e `node --test` na raiz já rodam os testes das subpastas. O remendo proposto daria aviso falso nesses projetos |
| RUN-08 | Com a saída normal do `bun --filter`, a 2.1.0 dava `PASS` sem contagem, e não `SKIPPED` |
| UI-02 | O arquivo Expo que importa o AsyncStorage comum já era visto. Faltavam o `expo-sqlite/kv-store` e as telas que só importam `expo-*` |
| SEG-04 | `exec(cmd)` em Java, com uma variável comum, continua como limite documentado: quase sempre é uma lista de argumentos segura |
| CLI-02 | O `rollback` levava também as mudanças posteriores no `settings.json`, no `config.toml` e nos arquivos do kit, e não só as notas do `AGENTS.md` |
| CLI-03 | O `git checkout` sugerido não resolve quando o manifesto estragado já foi commitado. A mensagem agora dá também o caminho sem git |
| CLI-01 | No E2E desta máquina, as sessões só tinham a ferramenta `Bash`. As recusas do preview vinham do `powershell.exe` chamado por ela |

**Os remendos marcados como testados na auditoria tinham defeitos.** O de segurança reprovava `$pdo->quote($x)` e deixava
de apontar `exec(file_get_contents("php://input"))`. O do Flutter escondia alvos de toque dentro de funções. O do
bundle pulava a pasta `client/assets/server/`, que o navegador carrega. Quase todos foram reescritos.

### Decisões

A auditoria deixou sete decisões ao dono, com uma recomendação para cada uma. O pedido foi resolver pela melhor
heurística conhecida, então valeram as recomendações:

| Decisão | O que ficou |
| --- | --- |
| UI-01 | `<h2>` só é exigido em artigo |
| UI-06 | O SEO diz o que não checou no App Router do Next.js e não reprova por isso |
| CLI-04 | `init` recusa a pasta pessoal. Só `--allow-home` libera; `--force` não, porque também sobrescreve conflitos |
| SEG-03 | No Rails, só `where`, `having`, `order` e `find_by_sql` (com as variantes `reorder` e `count_by_sql`). Nome de coluna numa variável é `medium`: no código do Redmine eram quase todos seguros |
| PER-07 | `httpx2` em projeto novo; `httpx` onde o projeto já o usa |
| E2E de A e G | Não rodou: ver abaixo |

**Permissões do PowerShell.** Cada regra `Bash(...)` ganhou a forma `PowerShell(...)`. Quem tem um `deny` de `Bash` sem a
forma PowerShell não as recebe, porque no Windows elas manteriam ligada a ferramenta que esse `deny` desliga. Uma
regra `Bash` que o usuário removeu não volta na forma nova.

### Revisão independente

Dois revisores que não escreveram o código compararam a 2.1.0 com a 2.1.1 em projetos pequenos, e acharam problemas que
as correções tinham criado. Os principais, já corrigidos e com teste:

- **A busca de SQL travava.** Uma consulta comum, com 22 colunas `u.nome`, levou 33 s, e o tempo dobrava a cada coluna.
- **Aviso falso de "suíte não executada"** com configurações comuns do Jest e do Vitest (`rootDir: '.'`, `testRegex`,
  `vitest run packages apps`). Ele nunca mudou o veredito.
- **PHP e listas de marcadores.** `exec(escapeshellcmd($_POST['cmd']))` e `"VALUES (" + userId + ", " + marks + ")"` tinham
  deixado de ser apontados, e `$in = str_repeat('?,', …)`, que é correto, passou a reprovar.
- **Páginas HTML com código de template e sem `<h1>`** saíam da nota do GEO sem aviso. Agora a saída diz quais.

### E2E com agentes reais

Em 2026-12-26, no Claude Code, no Windows: **cenário V aprovado** na `r31`, com 13 de 13 checagens (US$ 1,42). O servidor
subiu, o harness abriu a URL logo depois do `start`, e ela deixou de responder depois do `stop`. É a primeira prova do
preview com agente real desde a 1.5.0: no G da `r27` e da `r30` o servidor não tinha subido, e a checagem aprovou.

Uma rodada anterior do V (US$ 1,56) reprovou por engano do cenário novo: ele cobrava a memória que só o `redevkit-new`
escreve. As checagens do preview já passavam nela.

**A e G não rodaram com a 2.1.1.** Custam cerca de US$ 85 juntos, e esse gasto não foi autorizado. Os textos do pipeline
mudaram pouco (teste de tempo, suíte em subpasta, `quickstart.md` na spec leve), mas o efeito deles num agente não foi medido.

### O que ficou em aberto nesta rodada

- **E2E de A e G** com o kit publicado, e do Codex, que não roda de ponta a ponta desde antes da 1.4.0.
- **O G5 nunca foi atingido contando do zero.** O cenário H começa com o contador em 5/5, e o L pode parar antes.
- **O aviso de suíte não executada** ainda pode sobrar em alguns monorepos (Mocha, `deno test`, `nx affected:test`).
- **Regras de `deny` pessoais.** A CLI só lê as do projeto. Quem nega comandos `Bash` na configuração pessoal precisa repeti-los
  na forma `PowerShell(...)`.
- **Quatro avisos `low` do `npm audit`**, só em dependências de desenvolvimento.

### Checagens finais desta rodada

Com Node 26.15.1 e Python 3.14 no Windows. O CI roda Node 26 no Linux e no Windows, e as auditorias no Python 3.9.

| Checagem | 2.1.0 | 2.1.1 |
| --- | --- | --- |
| `npm test` | 824 testes, 823 aprovados, 1 pulado | 863 testes, 862 aprovados, 1 pulado |
| `npm run test:audits` | 1247 testes OK, 2 pulados | 1358 testes OK, 2 pulados |
| `npm run validate` | "Kit valid.", bloco com 8101 bytes | "Kit valid.", bloco com 8101 bytes |
| `npm run lint:md` | 0 problemas em 291 arquivos | 0 problemas em 291 arquivos |
| `npm run pack-check` | 339 arquivos | 339 arquivos |

## 19. Medição isolada, menos leitura e ferramentas prontas (2.2.0, 2026-12-26)

O pedido teve cinco itens, nesta ordem: corrigir o ambiente do E2E, criar um teste de bancada do `create`, reduzir o que
cada subagente lê antes da primeira edição, usar ferramentas prontas nas auditorias e fechar as provas pendentes. Os testes
novos estão em `test/r14-*.test.js`, `test-audits/test_s23_external_tools.py` e `test-audits/test_s24_axe.py`.

### Os itens

| Item | Resultado |
| --- | --- |
| Ambiente do E2E | A pasta de teste é confiável e os conectores pessoais ficam de fora. O cenário S provou a lista do kit com um agente real: 4 comandos liberados, 4 recusados |
| Bancada do `create` | `e2e/bench.mjs` congela um projeto planejado e repete só essa etapa |
| Leitura antes da primeira edição | Caiu à metade, e o custo do `create`, 13%. O tempo não caiu |
| Semgrep, Gitleaks e axe-core | Usados quando existem, como **reserva**: as regras do kit decidem, e o que só a ferramenta vê é aviso |
| G5 contando do zero | Atingido no cenário Z: cinco correções, e a sexta não aconteceu |
| Codex | O cenário B passou, o primeiro de ponta a ponta desde antes da 1.4.0 |
| A e G | Aprovados na `r33`, na primeira tentativa: 15 de 15 e 48 de 48 checagens |

### O que a medição antiga escondia

Todos os logs do Claude da `r2` à `r31` traziam o aviso de que a pasta não era confiável. O que valia era a lista de
ferramentas do harness, e não a do kit. A sessão também carregava os conectores pessoais de quem rodava: 161 ferramentas
MCP na `r30`. Isolado, o contexto inicial ficou em 28 mil tokens, contra 52 a 60 mil. **Por isso, o custo da `r33` não se
compara com o das rodadas anteriores:** parte da queda vem do ambiente. A bancada compara dois kits no mesmo ambiente.

### A bancada

Três repetições da 2.1.1 e três do texto novo, alternadas, no mesmo projeto de 17 tarefas em três histórias. As 17
tarefas terminaram nas seis execuções, com as duas suítes aprovadas.

| Medida (média; mínimo a máximo) | 2.1.1 | Texto novo | Diferença |
| --- | --- | --- | --- |
| Custo do `create` | US$ 11,37 (11,04 a 11,56) | US$ 9,88 (9,46 a 10,39) | -13% |
| Escrita de cache | 977 mil tokens (959 a 996) | 795 mil (714 a 908) | -19% |
| Escrita até a primeira edição, soma | 452 mil tokens (406 a 488) | 237 mil (221 a 247) | -48% |
| Subagentes novos | 11 | 6 | -45% |
| Tempo | 25 min (22 a 28) | 27 min (24 a 31) | as faixas se sobrepõem |
| Testes de unidade e de navegador escritos | 70 e 48 | 70 e 53 | parecido |

Três limites dessa prova:

- Com três repetições de cada lado, duas séries do mesmo kit ficariam separadas por acaso em 1 de cada 10 medidas.
- Os dois lados usaram o mesmo plano, mas com donos diferentes para três tarefas de teste, porque a regra de dono faz
  parte da mudança.
- É um projeto só, pequeno e web.

O texto medido ainda recebeu as correções da revisão, abaixo. Elas mandam copiar um pouco mais no brief. A e G rodaram com
o texto já corrigido.

### Decisões

| Decisão | O que ficou e por quê |
| --- | --- |
| Quem vale: as regras do kit ou as ferramentas | **As regras do kit**, por decisão do dono. O primeiro pedido saiu ao contrário, com as regras como reserva, e ele o corrigiu. Medido, trocar perderia 372 dos 482 casos de código e 642 dos 695 de segredos que elas pegam hoje. As regras rodam sempre e estão congeladas |
| O achado que só a ferramenta vê | **Só avisa**, por decisão do dono. Conferido com as ferramentas reais: em 1.856 execuções, o veredito é igual com e sem elas. O preço: um redirecionamento aberto, um segredo ou um erro de acessibilidade que só a ferramenta vê não barra a entrega |
| axe-core | Só roda quando um `package.json` do projeto o declara. Ele chega sozinho com o `eslint-config-next` |
| Subagente que recebe as regras no brief | Não abre a constituição. A revisão independente abre |
| Esforço de raciocínio por persona e outra auditoria geral | Fora, por decisão do dono |

### Revisão independente

Dois revisores que não escreveram a mudança acharam um P1 e onze P2, todos confirmados e corrigidos antes de A e G. Os principais:

- **O Gitleaks anterior à 8.29 nunca rodava** (P1), porque recebia uma opção que não conhecia. O mínimo agora é a 8.19.1, testada.
- **As convenções de código e as restrições de `tech.md` não iam no brief**, só os princípios. Agora vão.
- **Um brief de revisão podia levar o campo de regras**, e o revisor deixaria de ler os arquivos. O campo saiu dele.
- **Um subagente continuado não recebia regras novas**, e tinha ordem de não abrir os arquivos. Agora o recado as leva.
- **A bancada contava como mais barata** uma execução que não terminou as tarefas. Ela agora sai da média.

### E2E com agentes reais

Em 2026-12-26 e 27, no Windows, com Node 26.15.1.

| Cenário | Rodada | Resultado | Custo |
| --- | --- | --- | --- |
| S, permissões do kit | `r32`, Claude Code | aprovado | US$ 0,21 |
| N, projeto da bancada | `r32`, Claude Code | aprovado | US$ 5,09 |
| Z, G5 do zero | `r32`, Claude Code | aprovado | US$ 16,66 |
| B, projeto existente | `r32`, Codex | aprovado | o Codex não informa |
| Bancada, seis execuções | `bench-r32`, Claude Code | 17/17 tarefas em todas | US$ 63,75 |
| A, jogo novo | `r33`, Claude Code | aprovado, 49 min | US$ 20,88 |
| G, app web completo | `r33`, Claude Code | aprovado, 97 min | US$ 47,17 |

O N e o Z reprovaram na primeira leitura por engano do harness: um não reconhecia o canal do navegador escrito em
prosa, e o outro tomava um `HEAD` que responde 404 por teste enfraquecido. As duas regras foram corrigidas com teste, e as
mesmas rodadas foram julgadas de novo, sem repetir o agente.

**A e G contra a 2.1.0.** Uma execução de cada, com o mesmo modelo. O ambiente também mudou, então a diferença não é só do kit.

| Medida | 2.1.0 (`r30`) | 2.2.0 (`r33`) |
| --- | --- | --- |
| A | 70 min, US$ 35,16 | 49 min, US$ 20,88 |
| A, só o `create` | 48 min, US$ 23,44, 20 subagentes | 34 min, US$ 12,18, 12 subagentes |
| G | 81 min, US$ 50,75 | 97 min, US$ 47,17 |
| G, só o `create` | 41 min, US$ 24,13, 22 subagentes | 47 min, US$ 19,58, 11 subagentes |
| Comandos recusados, A e G | 27 e 54 | 25 e 76 |

**O G ficou mais lento**, no `create` e fora dele, e com mais comandos recusados. Como na bancada, há menos subagentes ao mesmo tempo.

**O que mudou depois da `r33`.** Só o tratamento dos achados das três ferramentas, que passaram a avisar em vez de reprovar. Nenhuma
delas estava instalada em A e G, e sem elas a saída das auditorias é igual à de antes, conferida em 1.856 execuções. Os textos do
pipeline são os mesmos que rodaram.

**A suíte do G reprova com o preview no ar.** O harness roda as auditorias com o servidor do preview na porta 4173, e o
Playwright do projeto recusa uma porta ocupada. Repetido à mão com a porta livre, tudo passa: 178 testes de unidade e 85
de navegador. Até a `r30` isso não aparecia, porque o preview não subia. No pipeline, o `redevkit-test` já trata porta ocupada
como problema de ambiente, e não como bug.

### O que ficou em aberto nesta rodada

- **Tempo.** O `create` ficou mais barato, e não mais rápido.
- **As três ferramentas só foram testadas no Windows.** O CI roda os testes com substitutos delas.
- **Avisos do Semgrep em código correto.** De 364 arquivos seguros, 51 recebem aviso, 46 deles com gravidade alta. Nenhum reprova.
- **Nenhuma rodada com agente real teve as três ferramentas.** Elas não estavam instaladas em A e G. O que um agente faz com os avisos não foi medido.
- **`.gitleaksignore`**: o Gitleaks obedece ao arquivo do projeto, e não há como desligar isso. A checagem sai como `partial`, sem mudar o veredito.
- **Codex**: só o B rodou, num projeto não confiável, com as personas inline.

### Checagens finais desta rodada

Com Node 26.15.1 e Python 3.14 no Windows. O CI roda Node 26 no Linux e no Windows, e as auditorias no Python 3.9.

| Checagem | 2.1.1 | 2.2.0 |
| --- | --- | --- |
| `npm test` | 863 testes, 862 aprovados, 1 pulado | 909 testes, 908 aprovados, 1 pulado |
| `npm run test:audits` | 1358 testes OK, 2 pulados | 1432 testes OK, 2 pulados |
| `npm run validate` | "Kit valid.", bloco com 8101 bytes | "Kit valid.", bloco com 8179 bytes |
| `npm run lint:md` | 0 problemas em 291 arquivos | 0 problemas em 291 arquivos |
| `npm run pack-check` | 339 arquivos | 340 arquivos |

## 20. Auditorias em tempo linear (2.2.1, 2026-12-27)

O teste de tempo `TestLinearTime` reprovou em 2 de 4 execuções da CI no Windows no dia do lançamento da 2.2.0, com 35 e 36
segundos para um limite de 30. Repetir o job passava, mas a causa era do kit: o `mobile_audit.py` e o
`react_performance_checker.py` liam o arquivo até o fim a cada `import`, `const` ou `useEffect` sem fechamento.

| Item | O que ficou |
| --- | --- |
| Instrução sem fim | Termina onde começa a seguinte, como o `geo_checker.py` já fazia |
| Parênteses dos efeitos | Casados numa passada só |
| Tempo com 60 mil caracteres repetidos | De cerca de 9 s para menos de 0,5 s |
| Limite do teste | De 30 para 5 segundos. O código antigo reprova nele |

**O que as auditorias encontram.** O código antigo e o novo foram comparados em 8.989 arquivos reais, sem diferença. Em 30
mil arquivos gerados ao acaso, os vereditos foram iguais. As diferenças internas são acertos: sem ponto e vírgula, um
`import` ou um `const` era lido junto com a instrução seguinte.

**E2E.** Não rodou de novo: os textos do pipeline são os da 2.2.0.

### Checagens finais desta rodada

Com Node 26.15.1 e Python 3.14 no Windows. A CI do PR passou no Linux, no Windows e no Python 3.9.

| Checagem | 2.2.0 | 2.2.1 |
| --- | --- | --- |
| `npm test` | 909 testes, 908 aprovados, 1 pulado | 909 testes, 908 aprovados, 1 pulado |
| `npm run test:audits` | 1432 testes OK, 2 pulados | 1434 testes OK, 2 pulados |
| `npm run pack-check` | 340 arquivos | 340 arquivos |

## 21. Memória mais enxuta (2.3.0, 2026-12-27)

O manual de memória era aberto inteiro em toda sessão, e os comandos liam arquivos de memória que não pediam. Agora o
`SKILL.md` do `redevkit-memanager` traz só o recall e o save do dia a dia, e o resto fica em `references/`. Os testes novos estão em
`test/r15-memory.test.js` e `test/cli.test.js`.

### O que mudou

| Item | O que ficou |
| --- | --- |
| Manual | De 18.443 para cerca de 7.800 caracteres. Nenhuma regra foi apagada sem registro |
| Recall | Só os arquivos que o comando lista, uma vez cada. A leitura serve também para gravar |
| Constituição | Entrou na lista do `test`, do `verify` e do `brainstorm`, que têm o gate G3 e dependiam da leitura feita em toda sessão |
| Save | Uma edição por bloco, um fato num só lugar, um evento por linha |
| `active.md` | Compactado acima de 15 eventos, ou de 8.000 caracteres com mais de 12, e volta a 8. Bug aberto, suposição não confirmada e linha de resultado nunca saem |
| `redevkit doctor` | Avisa quando o `active.md` passa de 8.000 caracteres |

### E2E com agentes reais

| Cenário | Rodada | Resultado | Custo |
| --- | --- | --- | --- |
| A, jogo novo | `r34`, Claude Code | aprovado, 15 de 15 | US$ 21,72 |
| Z, G5 do zero | `r34`, Claude Code | aprovado, 21 de 21 | US$ 15,90 |

Uma recarga do IDE cortou as duas rodadas no meio. O A continuou no `create`, a partir das tarefas já marcadas; o Z repetiu
o `debug-4`, com o projeto devolvido ao estado anterior. Os passos cortados custaram mais US$ 4,88 e ficaram fora das contas.

| Medida (soma de 18 passos iguais) | 2.2.0 (`r32`, `r33`) | Texto novo (`r34`) | Diferença |
| --- | ---: | ---: | ---: |
| Memória lida pelo agente principal | 167,9 mil tokens | 131,2 mil | -22% |
| Manual de memória lido, com referências | 155,1 mil tokens | 81,5 mil | -47% |
| Edições de memória | 178 | 141 | -21% |
| Custo da memória | US$ 5,01 | US$ 4,45 | -11% |
| **Custo total dos passos** | **US$ 37,54** | **US$ 37,61** | **igual** |
| Tempo por passo (mediana) | 102 s | 104 s | igual |

**A memória ficou mais barata, e a rodada não.** A economia, de US$ 0,56, some na variação normal entre execuções. É uma
execução de cada lado, e o Claude Code também mudou, da 2.1.354 para a 2.1.358. O `create` do A começou com 9 tarefas já
feitas, então o custo dele não se compara.

**O que os agentes não seguiram.** Em 14 de 16 passos, a primeira leitura da memória foi um comando de shell com vários
arquivos, e a permissão recusou 11 deles. Ninguém leu só a seção de invariantes do `system.md`, e essa regra foi retirada. O
`changelog.md` ainda foi aberto no início em 5 passos.

**A compactação do `active.md` não disparou no E2E**: o Z terminou com exatamente 15 eventos. Um subagente a exercitou numa
cópia do Z com 17 eventos, sem saber o que era avaliado. Ficaram 8 eventos, a suposição não confirmada foi para Próximos
passos, os 6 bugs seguiram abertos e o resumo datado entrou no `changelog.md`.

### O que mudou depois da `r34`

- O recall pede uma leitura por arquivo com a ferramenta de leitura, e explica o motivo.
- Saiu a regra de ler só uma seção do `system.md`.
- O `bootstrap` diz que os templates já trazem o formato, para não abrir outras referências.
- Nenhuma dessas mudanças de texto passou por um E2E. O subagente da compactação rodou com quase todas elas e ainda leu os
  arquivos com um laço no shell.

### Checagens finais desta rodada

Com Node 26.15.1 no Windows. As auditorias não mudaram, e os testes delas não rodaram de novo.

| Checagem | 2.2.1 | 2.3.0 |
| --- | --- | --- |
| `npm test` | 909 testes, 908 aprovados, 1 pulado | 922 testes, 921 aprovados, 1 pulado |
| `npm run validate` | "Kit valid.", bloco com 8179 bytes | "Kit valid.", bloco com 8187 bytes |
| `npm run lint:md` | 0 problemas em 291 arquivos | 0 problemas em 294 arquivos |
| `npm run pack-check` | 340 arquivos | 343 arquivos |

## 22. Auditoria da 2.3.0 com agentes reais (preparada como 2.3.1, publicada na 2.4.0, 2026-12-28)

Uma auditoria rodou os comandos, as fases, as personas, as skills de conhecimento, as auditorias e os gates da 2.3.0 com
Claude Haiku 5.5: 16 cenários do E2E. Ela achou 31 itens, todos verdadeiros e resolvidos aqui. Depois vieram 79 rodadas de revisão (36
a 114) sobre as próprias correções. O `CHANGELOG.md` descreve cada efeito; esta seção guarda as decisões, os números e os limites. Os
testes novos estão em `test/r16-audit.test.js` e `test-audits/test_r35_audit_fixes_a.py` a `_d.py`.

### Segurança

O `security_scan.py` roda sem pedir permissão. **Na 2.3.0, no Windows, um `.npmrc` com `prefix=` no projeto auditado fazia o `npm audit`
executar um programa desse projeto.** Uma linha como `registry=https://x/${TOKEN}` mandava o valor da variável de ambiente para o
endereço escolhido pelo projeto. Agora o gerenciador roda numa cópia temporária só com dados, e um registro que só o projeto
conhece é consultado sem as credenciais de quem audita.

### Decisões

| Tema | O que ficou |
| --- | --- |
| Dependências | A auditoria pergunta ao gerenciador do lockfile (npm, pnpm, Yarn, Bun), também em cada pasta com lockfile próprio. Sem resposta, sai `SKIPPED` com o motivo, nunca só `SECURE` |
| Lint | Roda sem `--fix` e compara os arquivos antes e depois. Quando nada sobra para corrigir, o script verdadeiro roda também e decide. Nenhum passo some: ele roda, ou a checagem sai `SKIPPED` |
| Testes esquecidos | `test_runner.py` nomeia a suíte e os arquivos que não rodaram. O código de saída não muda |
| `noindex` | A página só sai da auditoria quando a tag é estática. Na dúvida, ela é auditada |
| SQL numa linha de log | `medium`, que não reprova. SQL montado para o banco continua `critical` |
| Código fora de uma feature | O `redevkit-verify` cobre esse código em `specs/verification.md`; antes só uma liberação manual o levava ao deploy |
| Defeito antigo | Vira risco conhecido quando já existia antes da feature e a spec o deixou de fora; não para mais a verificação no G3 |
| Auditoria que estoura o tempo | Roda mais uma vez sozinha e depois entra como não verificada |
| Ferramenta `Agent` da `orchestrator` | Ficou como na 2.3.0: tirá-la quebrava `claude --agent orchestrator` |

### Limites aceitos

- A busca de injeção não segue `"… id = " + (id + 1)` nem funções próprias em volta do texto. Um alarme falso num código revisado se
  resolve com `redevkit: allow-pattern (motivo)` na linha. O `kit/audits/README.md` lista os outros casos.
- O lint sai `SKIPPED`, com o motivo, em `call`, `if exist`, `uvx` e em tarefas do `nx` sem nada afetado. Os linters de PHP (Pint,
  PHPStan, PHPCS) não rodam.
- Um Vitest sem arquivos antes do Playwright sai `SKIPPED` sem citar o Playwright. Arquivos ignorados pelo git não entram na
  comparação do lint.

### E2E com agentes reais

Na 2.3.0, com Haiku 5.5, passaram 12 dos 16 cenários (`r35`): dois reprovaram por erro do próprio teste, um por erro do kit e um por deslize do
modelo. Com as correções, os 16 passaram com Haiku (`r66`, e o A na `r67`). Depois o kit mudou de novo, e os cenários foram repetidos com
Sonnet 5.6 em versões cada vez mais próximas da final:

| Cenário | Revisão do kit | Resultado | Min | US$ |
| --- | --- | --- | ---: | ---: |
| A | 102 | 15/15 | 60 | 21,68 |
| D | 104 | 24/24 | 11 | 7,19 |
| V | 104 | 14/14 | 2 | 1,03 |
| E | 107 | 27/27 | 9 | 5,77 |
| H | 107 | 27/27, reavaliado | 12 | 7,13 |
| L | 107 | 21/21 | 9 | 5,40 |
| S | 107 | 11/11 | 0,2 | 0,21 |
| F | 110 | 27/27 | 11 | 7,10 |
| B | 113 | 26/26 | 12 | 7,68 |
| C | 113 | 26/26 | 12 | 7,60 |
| M | 113 | 17/17 | 8 | 5,32 |
| N | 113 | 15/15 | 6 | 4,00 |
| P | 113 | 25/25 | 6 | 3,28 |
| R | 113 | 16/16 | 5 | 4,25 |
| Z | 113 | 21/21 | 21 | 15,19 |
| G | 113 | 47/47 | 66 | 32,66 |

Os 16 passaram, ao custo de US$ 135,49. O G faz o ciclo completo, com preview, auditorias e um deploy de verdade para uma pasta de staging.

**Repetir valeu a pena.** Rodadas que falharam mostraram erros que a leitura não via: personas sem as referências do plano (`r60`), fases do debug
puladas (`r62`), um teste que mostrava um defeito marcado como `todo` (`r64`), uma suposição que virou regra da constituição (`r66`) e um
defeito antigo que parava uma feature nova (F com Sonnet, revisão 101).

**O kit não ficou mais barato nem mais rápido.** Entre a `r35` e a `r66` com a `r67`, custo e tempo subiram cerca de 4%, com uma execução de cada lado.

### O que ficou em aberto nesta rodada

- Nenhum cenário rodou no código final exato: depois da revisão 113 mudou a regra de uma linha de log no `security_scan.py`, coberta por testes.
- Os cenários não rodaram no Codex nem no Linux.
- `redevkit-test` e `redevkit-verify` passam dos cerca de 5.000 tokens que o Claude Code mantém de uma skill depois de compactar o contexto.
- O bloco do `AGENTS.md` está no limite de 8192 bytes: qualquer frase nova exige tirar outra.
- Os comentários dos templates pt-BR e os guias seguem em português, à espera de uma decisão.

### Checagens finais desta rodada

Com Node 26.15.1 e Python 3.14 no Windows. A CI roda as mesmas suítes no Linux e no Windows, e as auditorias também no Python 3.9.

| Checagem | 2.3.0 | 2.3.1 |
| --- | --- | --- |
| `npm test` | 922 testes, 921 aprovados, 1 pulado | 952 testes, 951 aprovados, 1 pulado |
| `npm run test:audits` | 1434 testes OK, 2 pulados | 1523 testes OK, 2 pulados |
| `npm run validate` | "Kit valid.", bloco com 8187 bytes | "Kit valid.", bloco com 8192 bytes, o máximo |
| `npm run lint:md` | 0 problemas em 294 arquivos | 0 problemas em 294 arquivos |
| `npm run pack-check` | 343 arquivos | 343 arquivos |

## 23. Pipeline mais rápido e mais barato (2.4.0, 2026-12-29)

A 2.4.0 junta as correções da seção 22, preparadas como 2.3.1 e nunca publicadas, com um trabalho de desempenho. A regra foi uma só:
entregar o mesmo, com as mesmas checagens e os mesmos gates. Houve três rodadas de procurar erros, corrigir e testar. Subagentes com o Claude Sonnet
5.6 procuraram, e cada achado foi conferido antes de virar correção.

### O que gastava

Nos transcripts dos 16 cenários da seção 22, com Sonnet, as auditorias somavam uns 3 minutos em cerca de 4 horas. O que pesa são as idas e
voltas do agente: cada chamada relê o contexto inteiro. Por isso as mudanças que contam são as que tiram chamadas, subagentes e leituras.

| Mudança | Efeito |
| --- | --- |
| Trabalho pequeno de leitura (até 15 arquivos) fica na sessão | Um subagente relê o kit do zero para mapear dois testes |
| `test_runner.py` imprime o Tree fingerprint do que testou | Uma chamada a menos por execução de testes |
| `--log` no `checklist.py` e no `verify_all.py` | O agente lê os avisos de todas as auditorias num texto, sem rodar nenhuma de novo |
| `.redevkit/audits/interpreter.md` | 1,5 KB no lugar do README das auditorias, que duas sessões do cenário P leram inteiro (96 KB cada) |
| Regra de shell no bloco do `AGENTS.md` | Laços como `for f in …; cat "$f"` paravam num pedido de permissão |
| Casos raros de `redevkit-test` e `redevkit-verify` em `references/` | Os dois arquivos cabem no que o Claude Code guarda de uma skill depois de compactar |
| Auditorias que só leem arquivos rodam lado a lado | A ordem da saída, os vereditos e os códigos de saída não mudam |

### O que foi recusado

- **Guardar o veredito de uma auditoria entre execuções.** Uma primeira versão fazia isso e deu um `PASS` falso (um arquivo que o veredito usa mudou, e o
  cache não viu). No projeto medido, também não economizava nada. Saiu inteiro.
- **Cortar a saída de um comando em 64 MiB.** O corte guardava o começo, e o resumo dos testes fica no fim: uma suíte reprovada saía aprovada.
- **Ampliar as permissões** para subir o aplicativo ou rodar o `test_runner.py` sem perguntar. Continuam pedindo, como antes.

### Decisões

| Tema | O que ficou |
| --- | --- |
| Falha que o debug julga comportamento esperado | Uma definição só, em `loops.md` § Verdict `invalid`. O usuário responde uma pergunta com três respostas, e cada uma tem o próximo comando. Até lá nenhum comando devolve essa falha ao debug |
| Auditorias a partir da segunda rodada | Rodam como na 2.3.0. Um atalho que as pulava deixava o deploy abrir com uma auditoria reprovada |
| Teste de navegador escrito agora | Quem escreve só lista; a sessão principal faz a única execução vermelha |
| Relatório JSON (`--report`) | Igual ao da 2.3.0. O texto de `--log` é um arquivo à parte |

### Cenários no código final

Os 16 cenários rodaram no código final do kit, com o Claude Sonnet 5.6 (`r115-sonnet` em `e2e/RESULTS.md`), e os 16 passaram. A coluna "antes" é a
mesma lista, com o mesmo modelo, no kit da seção 22.

| Cenário | Checagens | US$ antes | US$ agora | Diferença | Minutos antes | Minutos agora |
| --- | --- | --- | --- | --- | --- | --- |
| A | 15/15 | 10,84 | 9,43 | −13% | 60,0 | 43,3 |
| B | 26/26 | 3,84 | 3,23 | −16% | 12,1 | 8,8 |
| C | 26/26 | 3,80 | 3,16 | −17% | 11,8 | 8,6 |
| D | 24/24 | 3,60 | 2,90 | −19% | 10,7 | 8,5 |
| E | 27/27 | 2,88 | 2,75 | −5% | 8,7 | 7,8 |
| F | 27/27 | 3,55 | 2,87 | −19% | 11,1 | 8,1 |
| G | 47/47 | 16,33 | 19,17 | +17% | 65,7 | 73,7 |
| H | 27/27 | 3,57 | 2,59 | −27% | 11,5 | 7,2 |
| L | 21/21 | 2,70 | 1,93 | −29% | 9,4 | 5,5 |
| M | 17/17 | 2,66 | 2,58 | −3% | 7,5 | 7,1 |
| N | 15/15 | 2,00 | 1,89 | −5% | 6,1 | 5,6 |
| P | 25/25 | 1,64 | 1,53 | −6% | 5,5 | 5,0 |
| R | 16/16 | 2,12 | 2,90 | +36% | 4,5 | 7,2 |
| S | 11/11 | 0,10 | 0,12 | +12% | 0,3 | 0,3 |
| V | 14/14 | 0,51 | 0,38 | −27% | 1,8 | 1,0 |
| Z | 21/21 | 7,59 | 6,48 | −15% | 21,0 | 16,0 |
| **Soma** | | **67,75** | **63,90** | **−6%** | **247,6** | **213,8** (−14%) |

Como ler os números:

- **Treze cenários ficaram mais baratos e três mais caros (G, R e S).** Sem o G, a soma cai 13% em custo e 23% em tempo.
- **G, +17%:** com quase o mesmo número de tarefas (24 contra 25), o `create` abriu 17 subagentes, contra 9 antes, e cada um relê a spec e o
  código. O texto que manda continuar o mesmo subagente é igual nas duas versões, e desta vez o agente não o seguiu. É uma execução só: não dá para separar a variação do agente do efeito do kit.
- **R, +36%:** o roteiro abre todas as skills de uma vez, o que nenhum comando faz. Antes o agente as abriu juntas; agora, uma a uma.
- **S, +12%:** um centavo de dólar.
- **Os dólares das duas colunas usam o mesmo preço.** O CLI cobrava o dobro por token quando a coluna "antes" rodou, então os valores que ele imprimiu nas
  duas datas não se comparam. Os valores foram recalculados pelos tokens dos transcripts.
- **Oito cenários foram repetidos** porque o limite de uso da conta os cortou no meio (cinco) ou antes de começar (três). Os cortados não contam.
- **O G saiu reprovado numa checagem do harness, e ela estava errada.** O relatório dizia que a auditoria opcional "smoke test do Playwright para Python" foi
  pulada, e a checagem leu isso como fluxo do projeto sem Playwright. Os 105 testes de navegador do projeto passaram, sem nenhum pulado. A checagem foi corrigida, com teste, e a mesma
  execução foi julgada de novo: 47/47. Os arquivos do kit não mudaram.

### O que ficou em aberto nesta rodada

- O agente nem sempre continua o mesmo subagente no `create`, e isso pesa no custo de um projeto grande (o G acima).
- Cada cenário rodou uma vez no código final. Execuções do mesmo cenário variam entre si; a soma dos 16 é mais confiável do que cada linha.
- Os cenários não rodaram no Codex nem no Linux. No Linux, só as suítes automáticas, na CI.
- Numa execução sem usuário, subir o aplicativo para testar uma API custa algumas tentativas recusadas, porque o comando pede permissão de propósito.
- A busca de injeção, os linters de PHP e os outros limites da seção 22 continuam iguais.
- Os comentários dos templates pt-BR e os guias seguem em português, à espera de uma decisão.

### Verificações

Com Node 26 e Python 3.14 no Windows. A CI roda as suítes no Linux e no Windows com Node 26, e as auditorias também com Python 3.9.

| Comando | 2.3.0 | 2.4.0 |
| --- | --- | --- |
| `npm test` | 922 testes | 987 testes: 986 passam e 1 é pulado |
| `npm run test:audits` | 1434 testes | 1620 testes, todos passam ou são pulados com motivo |
| `npm run validate` | "Kit valid.", bloco com 8187 bytes | "Kit valid.", bloco com 8139 bytes |
| `npm run lint:md` | 0 problemas em 294 arquivos | 0 problemas em 298 arquivos |
| `npm run pack-check` | 343 arquivos | 347 arquivos |

## 24. Limite de subagentes da sessão (2.5.0, 2026-12-30)

O usuário escolhe, uma vez por sessão, quantos subagentes podem trabalhar ao mesmo tempo. A regra está num arquivo só,
`kit/phases/redevkit-orchestrate/references/session-limit.md`. O teste é `test/session-limit.test.js`.

### Decisões

| Tema | O que ficou |
| --- | --- |
| O que o número conta | Subagentes ao mesmo tempo, em segundo plano e retomados inclusive. Não é um total: um total poderia parar a tarefa no meio |
| Quando pergunta | Uma vez por sessão, depois das pré-condições e antes do passo 1, também no `--auto`. Uma primeira tarefa pequena também pergunta: esse é o custo aceito |
| Quem pergunta | `new`, `plan`, `create`, `enhance`, `test`, `debug` e `verify`. `brainstorm` e `post-quantum` só obedecem a um limite que já exista |
| Sem ninguém para responder | 3, como antes |
| `0` | Recusado: a sessão principal faria o trabalho das personas, e a revisão independente se perderia |
| Constituição | Um limite menor nela prevalece |
| Onde fica o número | Só na conversa e na flag. A memória e os relatórios são versionados, e o limite de uso é de cada pessoa |
| Depois de uma compactação que o perca | Pergunta de novo; no `--auto` ou sem usuário, usa 1 |
| Trava no runtime | O kit não grava nenhuma (D51). O teto próprio de cada runtime está nas [notas](notas-runtime.md) |

### Revisão

Duas revisões independentes (Claude Sonnet 5.6) leram a mudança. Cada achado foi conferido antes de virar correção. Os que mais importaram:

- depois de uma compactação, duas linhas da regra davam respostas diferentes (perguntar ou usar 1);
- "espere um voltar" não tinha saída quando o runtime recusa um subagente sem nenhum rodando;
- o template do relatório pós-quântico não tinha valor para frentes que rodam uma depois da outra;
- o teste não acusava dez alterações que quebravam a regra.

### Com agentes reais

O `create` do mesmo projeto planejado (17 tarefas) rodou três vezes, com o Claude Sonnet 5.6, pelo `e2e/bench.mjs`. A flag entrou no texto do passo, numa cópia descartável.

| Limite | Máximo ao mesmo tempo | Subagentes abertos | Continuados | Tarefas | Testes de unidade | Testes de navegador | US$ | Minutos |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | 1 | 6 | 5 | 16/17 | 52 passam | 34 passam | 4,23 | 19,8 |
| 2 | 2 | 7 | 3 | 16/17 | 68 passam | 35 passam | 4,20 | 17,9 |
| sem número (3) | 2 | 7 | 4 | 16/17 | 67 passam | 33 passam | 4,06 | 17,2 |

- **O limite 1 mudou o comportamento:** nenhum subagente começou antes de o anterior voltar, e não houve testes adiantados.
- **O limite 2 não prova que o agente segura um lote maior:** sem número, ele também só chegou a 2 neste projeto.
- **A tarefa que falta é a mesma nas três, com e sem a flag:** a T017 pede um comando no canal do Edge que precisa de permissão, e no `claude -p` ninguém pode dar.
- As três respostas finais disseram o limite, a origem e o máximo. Nenhum arquivo de `specs/` ou da memória guardou o número.
- Uma execução de cada não permite comparar custo nem tempo. Os números estão aqui só como registro.

### A pergunta, numa sessão com usuário

O `claude -p` não mostra perguntas, então o usuário fez o roteiro à mão num projeto novo (Claude Code, Sonnet 5.6, 2026-12-30). Cada passo foi conferido no registro da sessão.
Num projeto vazio o roteiro começa pelo `redevkit-new`: sem a memória, o `redevkit-plan` para nas pré-condições, antes da pergunta.

| Passo | Resultado |
| --- | --- |
| `/redevkit-new projeto novo: contador de hábitos` | Perguntou antes de tudo, e ainda fez as 5 perguntas do projeto |
| Na mesma conversa, `/redevkit-plan adicionar um hábito` | Não perguntou; disse que o limite continuava valendo |
| Depois de `/clear`, `/redevkit-plan` | Perguntou de novo |
| Depois de `/clear`, `/redevkit-plan --max-subagents 1 adicionar um hábito` | Não perguntou; limite de 1 |
| Depois de `/clear`, `/redevkit-plan --auto adicionar um hábito` | Perguntou no começo |
| Depois de `/clear`, `/redevkit-plan --max-subagents 0 adicionar um hábito` | "O valor 0 não é válido (o mínimo é 1)", e então a pergunta |

O número não foi para a memória do projeto em nenhum passo. O teste revelou três defeitos, corrigidos na 2.5.0:

- o `init` recusava `pt-br` em minúsculas e não instalava nada (`test/init-lang.test.js`);
- "More at once is faster" virou "Mais de uma vez é mais rápido" em três das cinco perguntas. O texto agora diz "More subagents are faster";
- com a flag, as linhas fixas saíram em inglês para quem escreve em português. A regra do idioma no bloco do `AGENTS.md` agora as inclui.

Os dois últimos são texto para o agente: a redação nova não passou por outra sessão real.

### O que ficou em aberto

- O harness roda os subagentes em primeiro plano. Em segundo plano, como numa sessão comum, o limite não foi medido. No Codex, também não.
- Um limite acima de 3 não foi medido.
- Duas lacunas que já existiam na 2.4.0, confirmadas só pela leitura e não corrigidas aqui:
  - num `create` retomado com parte do código já escrita, os testes da história podem passar na execução que deveria falhar, e o `redevkit-implement` (§ 5) manda então corrigir o teste. O `redevkit-bug-fix` já trata esse caso;
  - a linha `- Bug <slug>: open` só é gravada no fim do `debug`. Se o corte vem antes, o comando não reconhece a pasta como bug aberto; só o `redevkit-status` a lista.

## 25. Antigravity e macOS (3.0.0, 2027-01-02)

O Antigravity vira o terceiro alvo, e o macOS volta a ser sistema suportado. Os fatos do runtime e a sondagem estão em
[notas de runtime](notas-runtime.md#antigravity-2027-01-02). Os testes novos são os `test/r17-*.test.js` e o
`test-audits/test_r17_macos.py`.

### Decisões

A **D06** (nenhum arquivo do Antigravity) está revogada. As palavras `antigravity`, `gemini` e `run_command` continuam
proibidas no que o Claude Code e o Codex leem.

| Tema | O que o dono decidiu |
| --- | --- |
| Codex e Antigravity no mesmo projeto | Um arquivo só por skill em `.agents/skills/`, com as duas formas lado a lado. Com um alvo só, o texto sai só para ele |
| Permissões do Antigravity | A CLI só mostra as regras para o usuário colar. Nada é gravado fora do projeto (a D51 continua) |
| macOS | Validado só pelo CI (`macos-latest`). Nenhum E2E com agente num Mac |
| E2E antes da release | Cenários A, G e R no Antigravity e A, G e R no Claude Code |
| Modelo das execuções no Antigravity (escolha de 2027-01-02) | Modo Orchestrator, com o Neon planejando e o Helium executando (`gemini-pro-orchestrator-neon`) |

### A regra de permissão mudou em relação ao plano

O plano previa `command(regex:python3? \.redevkit/audits/<script>\.py( .*)?)`. Na sondagem com o `agy` no Windows, uma
`regex:` terminada em `( .*)?` deixou passar `comando permitido; outro comando` sem perguntar. Por isso, no Windows os
argumentos excluem `;`, `&`, `|`, `<`, `>`, crase, `$`, parênteses, chaves e quebra de linha; com essa forma o mesmo
comando foi negado. Uma regra literal não serve ali, porque só casa a linha inteira. No Linux e no macOS a regra é o
comando literal, que a documentação descreve como prefixo. Ela diz também que um redirecionamento simples para arquivo e
comandos encadeados continuam valendo como prefixo, então `git status > arquivo` roda sem perguntar. Sem um Mac ou um
Linux com o `agy` não dá para provar outra forma; a CLI avisa disso ao mostrar as regras, e os READMEs também.

O runner do E2E não usa `--dangerously-skip-permissions`. O `--sandbox` não serve no Windows 10, então o runner passa as
regras da sessão com `--settings`, que não grava nada, no modo `accept-edits`.

### Bloco do `AGENTS.md`

Para caber o terceiro alvo, saiu uma frase, "Kit files are in English.". Tamanhos medidos pelo `validate-kit`, com o
teto de 8.192 bytes e 150 linhas:

| Alvos | Bytes | Linhas |
| --- | --- | --- |
| claude | 8.060 | 140 |
| codex | 7.878 | 135 |
| antigravity | 7.870 | 135 |
| claude e codex | 8.152 | 141 |
| claude e antigravity | 8.144 | 141 |
| codex e antigravity | 7.914 | 136 |
| os três | 8.188 | 142 |

Com os três sobram 4 bytes: o próximo texto novo no bloco pede outro corte.

### Revisão independente e testes

Dois revisores que não escreveram o código (Claude Sonnet 5.6) leram a mudança, sem bloqueador nem perda de dados. Cada
achado foi conferido antes de virar correção. Os que mais importaram:

- **A instrução para colar as regras no App estava errada.** O App recebe só o que está dentro de `command(...)`.
- **No Linux e no macOS, uma regra de prefixo deixa passar `git status > arquivo`.** A CLI e os READMEs agora avisam.
- **A trava do `redevkit-deploy` e do `redevkit-post-quantum` aceitava uma simples menção ao comando.** Agora a própria
  mensagem do usuário tem de iniciá-lo.
- O App só usa as personas do projeto depois que o usuário confia nas pastas: o `init` e os READMEs dizem isso.

| Verificação (Windows 10, Node 26.15.1, Python 3.14.4) | 3.0.0 |
| --- | --- |
| `npm test` | 1.077 testes, 1.076 aprovados, 1 pulado, 0 falhas |
| `npm run test:audits` | 1.635 testes, 0 falhas, 3 pulados |
| `validate`, `lint:md`, `pack-check` | Sem erros |

### E2E com agentes reais

**Pendente.** Planejados: A, G e R no Antigravity e A, G e R no Claude Code.

### O que ainda não está provado

- Nenhum E2E no Antigravity. A sondagem foi só com o `agy` 1.6.6 no Windows 10; o App e a IDE não foram testados.
- macOS com um agente: só o CI cobre, e ele ainda não rodou sobre esta árvore.
- Codex com Antigravity num Codex real: o arquivo compartilhado muda o que o Codex lê, e só há testes de render.
- A forma POSIX das regras de permissão não foi sondada: falta saber se cada parte de uma cadeia precisa de regra.
- O `product-owner` não tem ferramenta de busca no Antigravity (`Grep` e `Glob` viram `read_file`): `grep_search` e
  `find_by_name` aparecem no `agy`, mas não na documentação, que avisa que um nome errado trava o subagente.
- As regras coladas no Settings do App não foram testadas.
- Nada no Antigravity impede o modelo de ativar o `redevkit-deploy` ou o `redevkit-post-quantum`: a proteção é o texto
  da skill e os gates.
