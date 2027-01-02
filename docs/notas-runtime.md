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

## Antigravity (2027-01-02)

Lido na documentação (fontes no fim da seção; o `.md` no fim do endereço devolve o texto da página) e sondado com o
`agy` 1.6.6 no Windows 10, num projeto descartável, com o modelo `gemini-pro-orchestrator-neon` (Neon planeja, Helium executa).

| Pergunta | Resultado da sondagem | No REDEVKIT |
| --- | --- | --- |
| `agy -p "/skill texto"` ativa a skill? | Sim. O agente lê o `SKILL.md` e recebe o texto do usuário na mensagem, sem substituição de argumentos. | `{{ARGS}}` é a mesma frase do Codex. |
| Skill com `disable-slash-command: true` | Não abre por `/nome`, mas continua na lista que o modelo vê. | As fases usam o campo. Nenhum campo impede o modelo de ativar uma skill. |
| `SKILL.md` com `metadata` | Carrega sem erro. | O arquivo de `.agents/skills/` que Codex e Antigravity dividem mantém o campo. |
| `invoke_subagent` no modo `-p` | Funciona com um agente de `.agents/agents/`, pelo campo `TypeName`. O processo espera o subagente terminar. Além das ferramentas da lista `tools`, ele recebe `send_message`. | `{{DELEGATE}}` cita `TypeName`. |
| Pergunta ao usuário | Existe `ask_question`: `questions[]` com `question`, `options[]` e `is_multi_select`. A documentação a cita só na página dos hooks. | `{{ASK}}` a usa quando disponível; senão, pergunta em texto. |
| `--mode auto --sandbox` no Windows | O sandbox exige o Windows 11 24H2. Sem ele o `agy` avisa, segue no modo padrão e nega todo comando sem regra; a execução sai com código 0. | O E2E passa as regras da sessão com `--settings`, que não grava nada. |
| Regra literal no Windows | `command(node a.js)` não cobre `node a.js x`: a linha inteira tem de ser igual. | No Windows as regras usam `regex:`. |
| `regex:` que termina em `( .*)?` no Windows | Deixa passar `comando permitido; outro comando` **sem perguntar**. | A regra do kit exclui `;`, `&`, `\|`, `<`, `>`, crase, `$`, parênteses, chaves e quebra de linha dos argumentos. Com ela o mesmo comando foi negado. |
| Regra em shell POSIX | Não sondado. A documentação diz que a regra casa o prefixo, palavra por palavra, e que redirecionamento simples para arquivo e comandos encadeados continuam valendo como prefixo. Não diz se cada parte da cadeia precisa de regra. | No Linux e no macOS a regra é o comando literal, sem `regex:`, e a CLI avisa desses dois casos. |
| `--conversation <id>` | Continua a conversa. | O runner do E2E continua assim os passos. |
| `result.response` | Junta o texto de todas as mensagens do agente, não só o da última. | O runner do E2E monta a última mensagem pelos `text_delta` depois da última ferramenta. |
| `agy --version` | Imprime só o número (`1.6.6`). | O `doctor` mostra a saída. |

Outros fatos da documentação:

- Lê `AGENTS.md` e `GEMINI.md` da pasta de trabalho até a raiz do repositório. Cada arquivo de regra é cortado em
  24.000 bytes.
- A raiz de personalização do projeto é `.agents/`; também lê `.agent/`, `_agents/` e `_agent/`.
- Skill: `.agents/skills/<nome>/SKILL.md`, um nível só. Campos `name` (igual à pasta), `description` (obrigatório) e
  `disable-slash-command`. Invoca-se com `/<nome>` no App, na IDE e na CLI, sem substituição de argumentos
  documentada.
- Subagente: `.agents/agents/<nome>.md`, com `name`, `description`, `tools`, `subagent` e `mainAgent` (os dois com
  padrão `true`) e `model` (`inherit`, `flash`, `pro`; padrão `inherit`). O corpo é o prompt de sistema.
- Ferramentas: `read_file`, `edit_file`, `write_file`, `run_command`, `manage_task`, `search_web`, `send_message`.
- Delegação: `invoke_subagent`. Os subagentes rodam em segundo plano, vários ao mesmo tempo, e não há chave de teto.
  Nomes embutidos: `self`, `browser`, `research`, `image-generator`.
- Permissões são só globais: `permissions.allow`, `ask` e `deny` de `~/.gemini/antigravity-cli/settings.json` na CLI,
  e Settings no App. Regra: `command(git)` ou `command(regex:...)`.
- Skills, subagentes e ferramentas MCP dividem 20.000 tokens para nome, caminho e descrição. Ao passar, as
  maiores entradas viram só nome.
- Um agente sem `tools` recebe só um conjunto pequeno de leitura: por isso o kit sempre grava a lista.
- Sem interação: `agy -p`, com `--output-format stream-json`, `--conversation` ou `--continue`, `--mode`, `--sandbox`,
  `--model` e `--dangerously-skip-permissions`. Um pedido sem permissão é negado, a execução segue e sai com código 0.
- Eventos do `stream-json`: `init`, `step_update` (ferramenta, subagente e uso) e `result` (conversa, estado, resposta
  e uso em tokens, sem custo em dinheiro).
- A CLI tem `/compact`, `/clear` (ou `/new`), `/usage`, `/skills` e `/agents`.
- Roda em macOS, Windows e Linux.

Fontes: `antigravity.google/docs` (`skills.md`, `subagents.md`, `customization-discovery.md`, `permissions.md`,
`cli/reference.md`, `cli/headless.md`) e a skill embutida `agy-customizations` do `agy` 1.6.7
(`~/.gemini/antigravity/builtin/skills/`), lidos em 2027-01-02. O App e a IDE não foram sondados.
