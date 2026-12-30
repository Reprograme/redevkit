# Notas de runtime (reconfirmações RC1–RC5)

Itens que o plano de implementação da 1.0 (§16, documento interno que não acompanha o
repositório) mandou reconfirmar durante a implementação. Datas e versões são as
da verificação.

| ID | Item | Resultado (2026-11-06) | Efeito no REDEVKIT |
| --- | --- | --- | --- |
| RC1 | Orçamento total do catálogo de skills no Claude Code | A listagem de skills cabe em 1% da janela de contexto, com fallback de 8.000 caracteres (`SLASH_COMMAND_TOOL_CHAR_BUDGET` ou `skillListingBudgetFraction` mudam isso). Quando estoura, todos os nomes continuam listados e as descrições das skills menos usadas são descartadas. | O validador mantém o limite de 12.000 do plano e avisa acima de 8.000. As skills finas de persona usam uma descrição curta (o subagente já aparece na ferramenta Agent) e as fases têm descrições curtas. Total atual: só as descrições somam menos de 8.000 nos dois alvos e, somadas aos nomes, continuam abaixo de 8.000 (reconferido em 2026-12-28; um teste limita essa soma a 7.900). Essa soma não inclui a pontuação de cada linha da listagem nem as skills do usuário e de plugins, que dividem o mesmo orçamento com as do kit. O `validate-kit` mostra os dois números. |
| RC2 | Chaves TOML do Codex | Confirmadas no Codex CLI 0.162.1: a feature `default_mode_request_user_input` (estado "under development") e `SkillsConfig.max_context_tokens` (`[skills]`). | `kit/runtime/codex-config.toml` usa exatamente essas chaves. Como a feature continua "under development" na 0.179.0, o Codex avisa ao iniciar que há um recurso instável ligado: é esperado (reconferido em 2026-12-26). O REDEVKIT não grava `suppress_unstable_features_warning`, que esconderia também os avisos de outros recursos. |
| RC3 | O Codex descobre `SKILL.md` aninhado? | Irrelevante depois da D46: o kit não tem `SKILL.md` aninhado. | O `validate-kit` falha se houver `SKILL.md` aninhado no kit. O `doctor` só valida os arquivos que o kit instalou: um `SKILL.md` aninhado que você criar em `.claude/skills` ou `.agents/skills` não é apontado. |
| RC4 | Subagente do Claude pré-carrega skill com `user-invocable: false`? | Não documentado. A documentação diz que só `disable-model-invocation: true` impede o pré-carregamento, porque o pré-carregamento usa o mesmo conjunto de skills que o modelo pode invocar; `user-invocable: false` só esconde do menu `/`. | Personas pré-carregam fases (`redevkit-orchestrate`, `redevkit-tasks` etc.). Nenhuma persona pré-carrega o `redevkit-deploy` (o validador impede). Os corpos das personas também citam o caminho da skill para leitura sob demanda, então o comportamento não depende só do pré-carregamento. |
| RC5 | O Codex substitui `$ARGUMENTS`? | Não há substituição documentada; o parser lê só `name`, `description` e `metadata.short-description`. | O render usa a frase "the request the user wrote alongside this skill invocation" no Codex. |

Outros fatos confirmados na mesma verificação (documentação do Claude Code):

- Regras de permissão: a forma atual é `Bash(npm test *)`; `Bash(npm test:*)` é equivalente. O
  REDEVKIT grava a forma com espaço.
- A ferramenta PowerShell tem regras próprias, com a mesma forma: `PowerShell(npm test *)`. Uma regra
  `Bash` não vale para ela, que é a principal no Windows. Cada entrada do REDEVKIT existe nas duas
  formas, em todos os sistemas: o `settings.json` vai para o git, e uma lista por sistema mudaria a
  cada `update` de uma equipe mista. No Windows com Git Bash, uma regra `Bash` em `permissions.deny`
  desliga a ferramenta PowerShell, e uma regra `PowerShell` a mantém ligada: por isso a CLI não grava
  as entradas `PowerShell` num arquivo que nega um comando Bash sem ter regra `PowerShell`
  (reconferido em 2026-12-26).
- `skills` (subagente) e `paths` (skill) aceitam lista YAML; o render grava listas.
- `@imports` dentro do `AGENTS.md` importado pelo `CLAUDE.md` são expandidos (até 4 saltos).
- Comentários HTML de bloco são removidos antes de o conteúdo entrar no contexto, então os
  marcadores `<!-- REDEVKIT:BEGIN/END -->` não custam contexto.

## Subagentes ao mesmo tempo (2026-12-29)

Lido na documentação de cada runtime em 2026-12-29, para o limite de subagentes da sessão
([metodo.md](metodo.md#subagentes-ao-mesmo-tempo)). O kit não grava nenhuma destas chaves: a D51 restringe o que a CLI escreve.

- **Claude Code, teto próprio:** `CLAUDE_CODE_MAX_CONCURRENT_SUBAGENTS` (v2.1.217 ou mais nova) aceita um inteiro positivo.
  O padrão é 64, ou 32 com até 4 GB de memória; antes da v2.1.349 podia ser de só 20. No teto, a ferramenta
  Agent recusa outro subagente até um terminar. Um subagente retomado e um fork do `/subtask` contam, mas não
  são barrados: a trava não é completa.
- **Claude Code, total da sessão:** `CLAUDE_CODE_MAX_SUBAGENTS_PER_SESSION` saiu na v2.1.224 e não faz mais nada.
- **Claude Code, segundo plano:** por padrão, o subagente aberto pela sessão principal roda em segundo plano. Mandar uma
  chamada por mensagem não garante um por vez: por isso a regra do kit conta os que ainda não voltaram.
- **Claude Code, `--agents`:** já é uma opção da CLI, que define subagentes por JSON. Por isso a flag do kit é `--max-subagents`.
- **Codex:** `max_concurrent_threads_per_session`, em `[agents]`, limita as threads de agentes abertas ao mesmo tempo, sem contar a
  principal. Sem ela, o Codex escolhe o padrão. `max_threads` é o nome antigo.
- **Janela de uso do plano:** no Claude Code, `/usage` a mostra ao usuário. O modelo não a lê, e nenhum texto do kit diz que lê.

Fontes: `code.claude.com/docs/en/sub-agents`, `code.claude.com/docs/en/env-vars`,
`learn.chatgpt.com/docs/config-file/config-reference`.
