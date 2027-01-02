# REDEVKIT

**Da ideia ao código verificado: desenvolvimento orientado a especificação, com agentes especialistas e memória de projeto compartilhada, para Claude Code, OpenAI Codex e Google Antigravity.**

[![Versão no npm](https://img.shields.io/npm/v/redevkit)](https://www.npmjs.com/package/redevkit)
[![CI](https://github.com/Reprograme/redevkit/actions/workflows/ci.yml/badge.svg)](https://github.com/Reprograme/redevkit/actions/workflows/ci.yml)
[![Node.js >= 26](https://img.shields.io/badge/node-%3E%3D26-339933)](package.json)
[![Licença MIT](https://img.shields.io/badge/licen%C3%A7a-MIT-green)](LICENSE)

[English](README.md) · **Português (Brasil)**

O REDEVKIT é um kit *Markdown-first* de skills, personas, templates e regras. Ele une dois
projetos de código aberto:

- do **[Spec Kit](https://github.com/github/spec-kit)**: o processo orientado a especificação e
  os artefatos rastreáveis (spec → plan → tasks);
- do **[AG Kit](https://github.com/vudovn/ag-kit)**: as personas especialistas, as regras de
  qualidade, o gate de design, a verificação por execução e a memória do projeto.

O valor está no Markdown. A CLI `redevkit` só instala e mantém o kit: copia o kit para o seu
projeto, renderiza o mesmo conteúdo para cada agente, grava um bloco gerenciado no `AGENTS.md`
e atualiza com merge em 3 vias. Serve para projeto novo e para projeto existente.

Prefere ler em PDF? Há um [curso para quem não programa](docs/pdf/RDK4DUMMIES.pdf), um
[manual completo](docs/pdf/RDKMANUAL.pdf) e um [catálogo dos agentes](docs/pdf/RDKAGENTS.pdf).

## Sumário

- [Recursos](#recursos)
- [Como as peças se conectam](#como-as-peças-se-conectam)
- [Requisitos](#requisitos)
- [Início rápido](#início-rápido)
- [Fluxo de trabalho](#fluxo-de-trabalho)
- [Comandos no agente](#comandos-no-agente)
- [Artefatos e arquivos instalados](#artefatos-e-arquivos-instalados)
- [Memória do projeto](#memória-do-projeto)
- [Confiança e segurança](#confiança-e-segurança)
- [Referência da CLI](#referência-da-cli)
- [Atualização e recuperação](#atualização-e-recuperação)
- [Solução de problemas](#solução-de-problemas)
- [Documentação](#documentação)
- [Desenvolvimento](#desenvolvimento)
- [Licença e créditos](#licença-e-créditos)

## Recursos

| Recurso | O que oferece |
| --- | --- |
| Processo orientado a especificação | O que construir em `spec.md`, como em `plan.md` e em que ordem em `tasks.md`. |
| 12 comandos | Descoberta, planejamento, implementação, testes, depuração, verificação, preview, deploy, status e uma auditoria de criptografia pós-quântica. Cada um termina com um *handoff* para o próximo passo. |
| 19 personas especialistas | Subagentes nativos (`.claude/agents/<persona>.md`, `.codex/agents/<persona>.toml`, `.agents/agents/<persona>.md`) para frontend, backend, segurança, testes, jogos e outros. |
| 39 skills de conhecimento | Orientação por domínio (frontend, backend, jogos, mobile, segurança, testes, deploy…) carregada por um roteador. |
| 18 fases internas | Etapas reutilizadas pelos comandos: constituição, specify, clarify, tasks, analyze, checklist, implement, converge, roteamento, orquestração, bugs e avaliação de ideias. |
| Test-First por padrão | A constituição do projeto exige ver o teste falhar antes de implementar; dispensas são emendas versionadas. |
| Evidência antes do resultado | Nenhum comando declara sucesso sem o comando executado e o resultado observado. |
| Memória de projeto compartilhada | Decisões, convenções e estado em `.redevkit/memory/`, legíveis por qualquer agente. |
| Auditorias Python opcionais | Segurança, lint, tipos, acessibilidade, SEO e outras em `.redevkit/audits/` ([README das auditorias](kit/audits/README.md), em inglês). |
| Instalação gerenciada | Manifesto, backups, atualização em 3 vias e rollback. |

## Como as peças se conectam

```mermaid
flowchart LR
    KIT["kit/<br/>skills, personas, templates"] --> CLI["CLI redevkit<br/>instalação e atualização"]
    CLI --> CLAUDE["Claude Code<br/>.claude/skills, .claude/agents"]
    CLI --> CODEX["Codex<br/>.agents/skills, .codex/agents"]
    CLI --> ANTI["Antigravity<br/>.agents/skills, .agents/agents"]
    CLI --> CTX["AGENTS.md<br/>regras compartilhadas"]
    CLAUDE --> PROJ["Código e testes do projeto"]
    CODEX --> PROJ
    ANTI --> PROJ
    CTX --> PROJ
    PROJ --> SPECS["specs/<br/>especificações e evidências"]
    PROJ --> MEM[".redevkit/memory/<br/>decisões e continuidade"]
    MEM -.-> CLAUDE
    MEM -.-> CODEX
    MEM -.-> ANTI
```

## Requisitos

| Dependência | Para quê |
| --- | --- |
| **Linux**, **macOS** ou **Windows** | Os sistemas suportados; em qualquer outro a CLI para. No macOS só o CI cobre o kit: ninguém rodou um agente com o kit num Mac. |
| **Node.js ≥ 26** | Executar a CLI, que para numa versão mais antiga. Só o Node.js 26 é testado. |
| **Claude Code**, **OpenAI Codex CLI** e/ou **Antigravity** | Executar as skills depois da instalação. Antigravity é o agente dele próprio, no App, na IDE ou na CLI `agy`; só o `agy` no Windows foi sondado. |
| **Python ≥ 3.9** (opcional) | As auditorias em `.redevkit/audits/`. Sem ele, as auditorias ficam `SKIPPED` com o motivo e os comandos usam o build, os testes e o lint do próprio projeto; o deploy fica `BLOCKED`, porque o estado do código não pode ser calculado, e só passa como `OVERRIDDEN`, com o seu motivo. |
| **git** (opcional, recomendado) | Versionar código, specs e memória. O kit nunca roda `git init` e só faz commit quando você pede. |

### Compatibilidade da 3.0.0

O que de fato rodou em cada sistema. Suportado e testado são coisas diferentes, e a tabela separa as duas.

| | Windows | Linux | macOS |
| --- | --- | --- | --- |
| CLI, verificações do kit e auditorias | Suportado, no CI | Suportado, no CI | Suportado desde a 3.0.0, no CI |
| Claude Code | Cenários completos registrados até a 2.4.0 | Suportado, sem execução de agente registrada | Suportado, sem execução de agente registrada |
| OpenAI Codex CLI | Um cenário na 2.2.0 | Suportado, sem execução de agente registrada | Suportado, sem execução de agente registrada |
| Antigravity (CLI `agy`) | Novo na 3.0.0: sondado com a 1.6.6, sem cenário registrado | Novo na 3.0.0, não executado | Novo na 3.0.0, não executado |
| Antigravity (App e IDE) | Novo na 3.0.0, não executado | Novo na 3.0.0, não executado | Novo na 3.0.0, não executado |

Quem vem da 2.x lê [o guia de migração](docs/migracao.md#da-2x-para-a-300): o `update` não acrescenta agente nenhum
sozinho, e uma CLI 2.x não abre um projeto que tem o Antigravity instalado.

## Início rápido

### 1. Instale o kit no projeto

```bash
npx redevkit@latest init            # no diretório atual
npx redevkit@latest init meu-app    # em outro diretório (criado se não existir)
```

Mantenha o `@latest`. Sem ele, o `npx` roda a cópia já instalada na sua máquina, mesmo antiga, e, num
Node.js abaixo do 26, pode escolher uma versão mais antiga do kit sem avisar.

Ou instale a CLI globalmente e use `redevkit` direto:

```bash
npm install -g redevkit@latest
redevkit --version      # a versão que você vai usar
redevkit init meu-app
```

| Objetivo | Comando do npm |
| --- | --- |
| Ver a versão publicada mais recente | `redevkit version --check` ou `npm view redevkit version` |
| Atualizar a CLI global | `npm install -g redevkit@latest` |
| Usar uma versão específica sem instalar | `npx redevkit@<versão> init --here` |
| Remover a CLI global | `npm uninstall -g redevkit` |

Atualizar a CLI não altera os seus projetos; rode `redevkit update` em cada um (ver
[Atualização e recuperação](#atualização-e-recuperação)).

Num terminal interativo, o `init` pergunta o alvo (padrão `both`: Claude Code e Codex) e o idioma dos artefatos
(padrão `pt-BR`). Sem terminal interativo, exige `--yes`, exceto com `--dry-run`, e usa esses
padrões, a menos que `--target` e `--lang` sejam informados. O `init` não acessa a rede: o kit
vem dentro do pacote.

| Opção do `init` | Efeito |
| --- | --- |
| `[dir]` | Diretório do projeto; sem ele, usa o diretório atual |
| `--here` | Usa o diretório atual; não pode ser combinado com `[dir]` (erro de uso, código de saída 2) |
| `--target <alvo>` | `claude`, `codex`, `antigravity`, uma lista separada por vírgulas, `both` (Claude Code e Codex, o padrão) ou `all` (os três); nome desconhecido ou repetido é erro. Num projeto instalado, substitui os alvos e remove os arquivos de cada um omitido (para acrescentar um, use `redevkit target add`) |
| `--lang <idioma>` | Idioma dos artefatos: `pt-BR` ou `en` |
| `--dry-run` | Mostra o que mudaria, sem gravar nada |
| `-y, --yes` | Aceita padrões e confirmações, inclusive a migração de um `CLAUDE.md` existente (obrigatório sem terminal interativo, exceto com `--dry-run`) |
| `--force` | Sobrescreve arquivos em conflito, restaura arquivos gerenciados ausentes e devolve as entradas de config removidas (depois do backup) |
| `--verbose` | Lista cada ação por arquivo |
| `--allow-downgrade` | Permite regravar uma instalação feita por uma CLI mais nova |
| `--allow-home` | Permite instalar na sua pasta pessoal |

Rodar o `init` de novo num projeto já instalado reaproveita os alvos e o idioma do manifesto,
sem perguntar, e funciona como um `redevkit update`. O `--lang` troca o idioma. O `--target`
substitui os alvos: os arquivos de cada omitido são removidos, depois do backup (num terminal, a CLI
pergunta antes, salvo com `--yes`). O `--force` resolve os conflitos, restaura os arquivos
gerenciados ausentes e devolve as entradas de config que você removeu, depois do backup.

O `init` mostra a pasta do projeto antes das perguntas. Ele recusa a sua pasta pessoal (código de
saída 2), porque o que está em `~/.claude`, `~/.codex` e `~/.agents/skills` vale para todos os seus
projetos: entre antes na pasta do projeto. Só o `--allow-home` instala ali; o `--force` não. Se o kit já
está instalado ali, o `init` também recusa, e o `redevkit update` continua funcionando.

### 2. Comece no agente

Abra o projeto no agente e rode o primeiro comando:

- Claude Code: `/redevkit-new`
- Codex: `$redevkit-new`
- Antigravity: `/redevkit-new`, depois de colar as [regras de permissão](#confiança-e-segurança)

O `redevkit-new` pergunta se o projeto é novo ou existente, cria a memória, oferece importar
memória legada (`memory-bank/`, `.agents/memory/` ou `.specify/memory/`) e pede que você
ratifique a constituição. Depois, planeje a primeira feature:

```text
/redevkit-plan Uma lista de tarefas com inclusão, conclusão e filtros
```

Daí em diante, cada comando diz qual é o próximo.

## Fluxo de trabalho

```mermaid
flowchart TD
    NEW["new · 1x por projeto<br/>memória + constituição"] --> Q{"Ideia ainda vaga?"}
    Q -->|sim| BS["brainstorm<br/>avalia a ideia"]
    BS -->|go| PLAN
    Q -->|não| PLAN["plan<br/>spec, roteamento por domínio, plano,<br/>DESIGN.md, tarefas com TDD, análise"]
    PLAN -->|"G2: aprovação do plano"| CR["create"]
    CHG(["Mudança em algo existente"]) --> EN["enhance<br/>delta na spec, G2: aprovação da mudança,<br/>implementação"]
    EN -.->|"mudança grande"| PLAN
    CR --> TS["test · escopo da spec<br/>os testes da spec ativa"]
    EN --> TS
    TS -->|"PASS"| VF["verify · escopo global<br/>suíte inteira, convergência,<br/>execução, auditorias"]
    TS -.->|"PASS · próxima feature"| PLAN
    TS -->|"FAIL · bug"| DBS["debug"]
    DBS -->|"laço da spec"| TS
    TS -->|"FAIL · ainda não construído"| CR
    VF -->|gaps| CR
    VF -.->|"lacuna que pede mudança na spec"| EN
    VF -->|"failed · bug"| DBG["debug"]
    DBG -->|"laço global"| VF
    VF -->|converged+verified| READY["pronto"]
    TS -.->|"G5: 5 rodadas de debug"| ASK["para e pergunta a você"]
    VF -.->|"G5: 3 rodadas de debug<br/>ou 3 rodadas sem convergir"| ASK
    READY -.->|"você dispara"| DP["deploy<br/>G6, plano de rollback, smoke test"]
```

O `redevkit-status` mostra os fatos a qualquer momento; o `redevkit-preview` sobe, para ou
checa o servidor de desenvolvimento local sob demanda; o `redevkit-post-quantum`, só quando
você o chama, audita a criptografia do projeto pelas ações pós-quânticas da NSA e abre uma
spec com as correções, que segue o mesmo pipeline.

O `redevkit-test` testa só a spec ativa, então você pode seguir para um novo
`redevkit-plan` assim que ele fica verde; o `redevkit-verify` roda a suíte inteira, mais
convergência, execução e auditorias, e só o `converged+verified` dele libera o deploy. Uma
feature que você deixa sem verify entra na lista Unverified (a menos que o plano dela nunca
tenha sido aprovado), e o próximo verify a cobre.

Com `--auto`, a cadeia segue sozinha: new → plan → create → test → verify ou, para mudar algo
existente, enhance → test → verify (uma mudança grande vai para o plan). O teste vermelho vai
para onde a classe da falha indica: um bug vai para o debug e volta ao test (laço da spec), um
comportamento que não foi construído volta para o create, e um problema de ambiente, uma tarefa
bloqueada ou um teste errado que depende da sua resposta param a cadeia. Um verify `failed` segue
as mesmas classes: um defeito de código vai para o debug e volta ao verify (laço global), um
comportamento que não foi construído vai para o create, e o resto para a cadeia. Ela sempre para
nos gates, e o deploy nunca faz parte da cadeia:

| Gate | Quando a cadeia para |
| --- | --- |
| G1 | Criação ou emenda da constituição |
| G2 | Aprovação do plano (fim do `redevkit-plan`) ou da mudança no `redevkit-enhance` |
| G3 | Violação da constituição que você não aceitou no plano |
| G4 | Ação destrutiva ou irreversível |
| G5 | Um laço de teste chegou ao limite: 5 rodadas de debug no laço da spec, ou 3 rodadas de debug ou 3 rodadas sem convergir no laço global ([regras](docs/metodo.md#laços-de-teste-e-g5)) |
| G6 | Deploy (só você dispara) |
| G7 | Escolha sobre memória legada |

O método completo está em [docs/metodo.md](docs/metodo.md).

## Comandos no agente

Chame como `/redevkit-<nome>` no Claude Code e no Antigravity, e `$redevkit-<nome>` no Codex.

| Comando | Para que serve |
| --- | --- |
| `redevkit-new` | Inicializa o projeto uma vez: novo ou existente, memória, memória legada, constituição |
| `redevkit-brainstorm` | Avalia uma ideia vaga (`go`, `needs-clarification`, `kill`) ou esclarece a feature ativa |
| `redevkit-plan` | Spec, roteamento por domínio, plano, gate do `DESIGN.md`, tarefas com TDD, análise e aprovação |
| `redevkit-create` | Implementa as tarefas aprovadas de uma feature nova, uma persona por tarefa, testes primeiro |
| `redevkit-enhance` | Muda algo existente: delta na spec e tarefas anexadas; mudança grande vai para o `redevkit-plan` |
| `redevkit-test` | Mapeia cenários para testes, gera os que faltam, roda os testes da spec ativa e grava o `test-report.md` |
| `redevkit-debug` | Reproduz, acha a causa raiz, escreve o teste de regressão primeiro, corrige e registra o bug |
| `redevkit-verify` | Roda a suíte inteira (ou reaproveita um run verde sobre o mesmo estado do código), confere a convergência com a spec, executa a aplicação, roda as auditorias e dá o veredito que o deploy exige |
| `redevkit-preview` | Sobe, para ou checa o servidor de desenvolvimento local |
| `redevkit-deploy` | Só por invocação sua: exige um verify `converged+verified` sobre o código atual, plano de rollback, confirmação e smoke test |
| `redevkit-status` | Só fatos: feature ativa, progresso, último test e verify, bugs, git |
| `redevkit-post-quantum` | Só por invocação sua: audita a criptografia pelas seis ações do advisory PP-26-4956 da NSA (perfil `commercial` ou `cnsa2`) com frentes somente leitura em paralelo, grava o `pqc-audit.md` e abre uma spec de correção para o `redevkit-plan` (ou a estaciona enquanto outra feature está em andamento); nunca edita código nem abre pull requests |

**Quantos subagentes ao mesmo tempo?** `redevkit-new`, `redevkit-plan`, `redevkit-create`, `redevkit-enhance`,
`redevkit-test`, `redevkit-debug` e `redevkit-verify` perguntam uma vez por sessão: até 3 (recomendado), 1 por vez ou
até 6. Os outros comandos não perguntam, mas obedecem à resposta. Para responder de antemão, inclusive no `--auto`, use
a flag: `/redevkit-create --max-subagents 1`. O número muda o ritmo do consumo, não o que é entregue, e não é um modo de
gastar menos: mais subagentes juntos podem terminar antes e gastam mais rápido o limite de uso do seu plano. É uma
instrução ao agente, não uma trava. Detalhes: [docs/metodo.md](docs/metodo.md#subagentes-ao-mesmo-tempo).

A skill de memória `redevkit-memanager` também pode ser chamada diretamente e responde a pedidos
como "lembre disso" e "atualize a memória". Referência completa: [docs/comandos.md](docs/comandos.md).

## Artefatos e arquivos instalados

Artefatos criados durante o trabalho:

| O quê | Onde |
| --- | --- |
| Spec, plano, tarefas, contratos, checklists | `specs/NNN-nome/` |
| Relatórios de teste e de verificação (só acréscimo) | `specs/NNN-nome/test-report.md`, `specs/NNN-nome/verification.md` |
| Bugs | `.redevkit/bugs/<slug>/{assessment,fix,test}.md` |
| Avaliações de ideia | `.redevkit/assessments/<slug>/{intake,research,definition,shape,decision}.md` |
| Relatórios de deploy | `.redevkit/deploys/AAAA-MM-DD-<ambiente>.md` |
| Auditorias pós-quânticas | `specs/NNN-nome/pqc-audit.md`, ou `.redevkit/post-quantum/AAAA-MM-DD-audit.md` quando estacionada |
| Memória e constituição | `.redevkit/memory/` |
| Fonte da verdade visual | `DESIGN.md` na raiz do projeto |
| Suas próprias instruções | `AGENTS.md`, fora do bloco `REDEVKIT` |

Arquivos que a CLI instala:

| Caminho | Conteúdo |
| --- | --- |
| `AGENTS.md` | Bloco gerenciado `REDEVKIT` com as regras compartilhadas; suas notas fora dele são preservadas |
| `CLAUDE.md`, `.claude/` | Ponteiro para o `AGENTS.md`, skills, agentes e permissões (alvo `claude`) |
| `.agents/skills/`, `.codex/` | Skills, agentes e config (alvo `codex`) |
| `.agents/skills/`, `.agents/agents/` | Skills e agentes (alvo `antigravity`); com o `codex` junto, cada arquivo de skill serve os dois |
| `.redevkit/manifest.json` | Versão instalada, alvos, idioma e hashes dos arquivos |
| `.redevkit/templates/` | Templates no idioma escolhido; os de `.redevkit/templates/overrides/` têm precedência |
| `.redevkit/audits/` | Auditorias Python opcionais |
| `.redevkit/.gitignore` | Ignora `backups/`, `tmp/`, `conflicts/` e `redevkit.lock` |

## Memória do projeto

`.redevkit/memory/` é a fonte da verdade única e versionada sobre decisões, convenções, estado
e feedback: `MEMORY.md` (índice), `constitution.md`, `project.md`, `system.md`, `tech.md`,
`active.md`, `changelog.md`, `user.md` e `topics/`. O protocolo de leitura e escrita está no
`AGENTS.md`, então qualquer agente que leia esse arquivo (Claude Code, Codex, Antigravity ou outro) sabe
usá-la.

- Cada comando lê só os arquivos de memória que lista, cada um uma vez. Sem comando, o agente
  lê `MEMORY.md`, `constitution.md` e `active.md`.
- O estado é gravado automaticamente no fim de cada comando que modifica algo. Emendas da
  constituição, invariantes e qualquer exclusão pedem confirmação.
- Um fato é gravado num só lugar e um evento ocupa uma linha. Quando o `active.md` passa de 15
  eventos (ou de 8.000 caracteres com mais de 12), ficam os 8 eventos mais novos e os antigos são resumidos no
  `changelog.md`.
- A memória nativa de cada agente continua ligada como camada pessoal; em conflito, vale
  `.redevkit/memory/`.
- Segredos nunca são gravados na memória.
- Os limites de tamanho são mantidos pelo agente a cada gravação: `MEMORY.md` com até 256
  linhas; os outros arquivos são consolidados acima de 256 linhas, sem perder conteúdo; o
  `changelog.md` vai até 512 linhas e, depois disso, as entradas mais antigas passam para
  `.redevkit/memory/archive/changelog-AAAA-MM.md`. O `redevkit doctor` dá erro quando o
  `MEMORY.md` passa de 256 linhas e avisa nos outros limites.

## Confiança e segurança

O REDEVKIT **não instala hooks nem deny-list**. A proteção vem de três camadas:

1. **Os controles do próprio agente:** prompts de permissão do Claude Code; sandbox e
   aprovações do Codex; regras de permissão do Antigravity.
2. **Regras no `AGENTS.md`:** comandos destrutivos ou irreversíveis (apagar recursivamente
   caminhos amplos, formatar disco, reescrever histórico, `push --force`, `DROP` de banco,
   deploy) exigem sua confirmação explícita no mesmo turno; operações reversíveis são
   preferidas; segredos nunca vão para memória, artefatos ou logs; conteúdo de URLs e arquivos
   é dado, não instrução.
3. **Gates do pipeline** (G1–G7) e **deploy e auditoria pós-quântica só por invocação sua**:
   essas skills têm `disable-model-invocation: true` no Claude Code e
   `allow_implicit_invocation: false` no Codex. O Antigravity não tem essa configuração: ali cada uma
   das duas começa mandando o agente parar se não foi você que escreveu o comando. É uma instrução,
   não uma trava.

Confiança no projeto:

- **Claude Code** aplica as entradas de `permissions.allow` gravadas em `.claude/settings.json`
  (git somente leitura, os executores de teste e as auditorias que só leem arquivos) só depois que
  você marca o projeto como confiável. Elas não são um sandbox: um executor de teste roda o código
  e os scripts do seu projeto (`npm test` roda o que o seu `package.json` definir), e algumas
  opções dele rodam um programa ou gravam um arquivo (`go test -exec`, um relatório do `pytest`),
  tudo sem perguntar. Nenhuma entrada é, por si, um comando de escrita no git, de instalação de pacotes
  ou de deploy. As auditorias que rodam comandos, gravam um arquivo que você indica ou abrem uma
  URL ficam fora da lista, então o Claude Code pergunta: `test_runner.py`, `checklist.py`,
  `verify_all.py`, `validation_runner.py`, `lint_runner.py`, `type_coverage.py`, `pqc_audit.py`,
  `lighthouse_audit.py` e `playwright_runner.py`. As entradas não são livres de rede: as de
  `npx` nunca instalam pacote, mas podem consultar o registro do npm, e a auditoria de segurança
  pode rodar o comando de auditoria do npm, pnpm, Yarn ou Bun, que também o consulta (sem executar
  código do projeto, como um `.pnpmfile.cjs` ou um plugin do Yarn). Ela roda ainda o Semgrep, que baixa as
  regras de `semgrep.dev`, e o Gitleaks, quando instalados fora do projeto
  (`REDEVKIT_EXTERNAL_TOOLS=off` deixa os dois de fora). Cada entrada existe como `Bash(...)` e como
  `PowerShell(...)`, a ferramenta que o Claude Code prefere no Windows. No Windows com Git Bash, uma
  regra `Bash` no seu `permissions.deny` desliga a ferramenta PowerShell, e uma regra `PowerShell` a
  mantém ligada. Por isso o `init` e o `update` deixam as entradas `PowerShell` de fora quando o
  `settings.json` do projeto nega um comando `Bash` e não tem regra `PowerShell`. Se você nega comandos
  na sua configuração pessoal ou na local, que a CLI não lê, repita essas regras na forma
  `PowerShell(...)`. `git diff`, `git log` e `git show` ficam fora da
  lista porque uma opção deles grava a saída num arquivo; o Claude Code já roda as formas de
  leitura sem perguntar. Remova entradas se preferir: o `update` não as recoloca, e o
  `redevkit update --restore` as traz de volta.
- **Codex** aplica `.codex/config.toml` e `.codex/agents/` só com o projeto marcado como
  confiável (*trusted*); sem isso, o orquestrador aplica as personas inline, lendo o TOML. A CLI
  grava só duas chaves do Codex, `features.default_mode_request_user_input = true` e
  `skills.max_context_tokens = 10000`. Um valor seu, definido antes ou depois da instalação,
  prevalece, e uma chave que você remover só volta com `update --restore`. A primeira chave é um
  recurso que o Codex ainda marca como em desenvolvimento, então ele mostra um aviso de recurso
  instável ao iniciar: é esperado. Para silenciá-lo, ponha `suppress_unstable_features_warning = true`
  no seu `~/.codex/config.toml` (isso esconde o aviso de todos esses recursos) ou remova a chave. O
  `redevkit doctor` avisa quando o projeto não é confiável e quando um `AGENTS.override.md` no projeto
  faz o Codex ignorar o `AGENTS.md`.
- **Antigravity** só guarda permissões na sua própria configuração, que vale para todos os projetos
  da máquina, por isso a CLI não as grava: o REDEVKIT não escreve nada fora do projeto. O `init`, o
  `target add antigravity` e o `doctor` mostram as regras, feitas a partir da mesma lista das
  entradas do Claude Code, prontas para colar no `permissions.allow` de
  `~/.gemini/antigravity-cli/settings.json` (CLI `agy`), junto das regras que você já tem. No
  App, acrescente-as em Settings › Permissions › Terminal commands, uma por vez: só o que está dentro de
  `command(...)`, com `\` no lugar de `\\`. Onde o Antigravity não tem sandbox de terminal (Windows
  anterior ao 11 24H2, por exemplo), sem as regras cada auditoria pede aprovação, e o `agy -p` a nega.
  O App só usa as personas de `.agents/agents/` depois que você confia em todas as pastas do projeto;
  as instruções e as skills carregam sem isso. As regras de permissão mudam conforme o sistema,
  então pegue-as na máquina onde vai colar. Elas só foram experimentadas na CLI `agy`, no Windows.
  No Linux e no macOS cada regra é o próprio comando, que o Antigravity lê como prefixo: pela
  documentação dele, um redirecionamento para arquivo (`git status > arquivo`) também roda sem
  perguntar, e comandos encadeados continuam valendo como prefixo. No Windows ele compara a linha
  inteira, então as regras são expressões regulares cujos argumentos excluem `;`, `&`, `|`, `<`,
  `>`, a crase, `$`, parênteses, chaves e quebras de linha: com os argumentos livres, `um comando
  permitido; outro qualquer` rodava sem perguntar. Um comando com um desses caracteres continua
  pedindo aprovação. Como no Claude Code, um executor de teste roda o código do seu projeto.

## Referência da CLI

| Comando | Opções | O que faz |
| --- | --- | --- |
| `redevkit init [dir]` | `--here`, `--target`, `--lang`, `--dry-run`, `--yes`, `--force`, `--verbose`, `--allow-downgrade`, `--allow-home` | Instala o kit: renderiza os alvos, grava o bloco do `AGENTS.md`, migra o `CLAUDE.md`, faz merge da config e cria o manifesto |
| `redevkit update` | `--dry-run`, `--no-backup`, `--restore`, `--conflict-report <arq>`, `--verbose`, `--allow-downgrade` | Atualização em 3 vias dos arquivos gerenciados (ver [Atualização e recuperação](#atualização-e-recuperação)); `--restore` recria os arquivos gerenciados e as entradas de config que estão ausentes. Nunca toca memória, specs ou `DESIGN.md`. Recusa uma instalação feita por CLI mais nova, salvo com `--allow-downgrade` |
| `redevkit rollback` | `--backup <id>`, `--list`, `--dry-run` | Restaura um backup, salvando antes o estado atual |
| `redevkit status` | `--quiet`, `--json` | Versão instalada, alvos, idioma e arquivos gerenciados alterados ou ausentes; funciona offline |
| `redevkit doctor` | `--json` | Confere ferramentas, instalação, `AGENTS.md`, `CLAUDE.md`, memória, numeração de `specs/`, config e confiança no Codex; com o Antigravity, também as outras pastas que ele lê e o tamanho do `AGENTS.md`, e mostra as regras de permissão dele; sai com código diferente de zero se houver erro |
| `redevkit target add <claude\|codex\|antigravity>` | `--dry-run`, `--yes`, `--verbose`, `--allow-downgrade` | Adiciona um alvo (com `--yes`, aceita a migração do `CLAUDE.md`) |
| `redevkit target remove <claude\|codex\|antigravity>` | `--dry-run`, `--verbose`, `--allow-downgrade` | Remove um alvo; `AGENTS.md` e `CLAUDE.md` ficam. Recusa remover o último alvo |
| `redevkit version` | `--check` | Mostra a versão; `--check` consulta a mais recente no npm |
| `redevkit uninstall` | `--dry-run`, `--yes`, `--force` | Remove os arquivos e as entradas de config gerenciados, depois do backup. Preserva `.redevkit/memory/`, `specs/`, `DESIGN.md`, suas notas do `AGENTS.md` e o `CLAUDE.md`; arquivos gerenciados que você alterou ficam, salvo com `--force`. Sem terminal interativo, exige `--yes`, exceto com `--dry-run` |

- Todos os comandos, exceto o `init`, agem no diretório atual: rode-os na raiz do projeto.
- O comando de terminal `redevkit status` inspeciona a instalação; o comando de agente
  `redevkit-status` acompanha o desenvolvimento.
- As mensagens seguem o idioma do manifesto; os achados do `doctor` e alguns avisos técnicos
  ficam em inglês.
- Códigos de saída: `0` sucesso, `1` erro, `2` uso incorreto, `130` interrompido (Ctrl+C), `143` encerrado (SIGTERM, por exemplo um timeout de CI ou um `kill`).

## Atualização e recuperação

O `update` instala o kit que vem com a CLI que você executa; então, primeiro obtenha a CLI nova
(`npm install -g redevkit@latest` ou `npx redevkit@latest update`). Depois, na raiz do
projeto:

```bash
redevkit status
redevkit update --dry-run
redevkit update
redevkit doctor
```

O merge em 3 vias compara a base instalada, a sua cópia e o kit novo. Um arquivo que só você
alterou é preservado. Um arquivo alterado por você e pelo kit é um conflito: o seu fica e a
versão nova vai para `.redevkit/conflicts/<id>/`. Edite o seu arquivo (junte o que quiser da
versão nova) e o conflito está resolvido: daí em diante ele conta como um arquivo que só você
alterou. Até lá, o `update` lista o conflito como em aberto, sem novas cópias nem backups. Fim de
linha não é alteração: um checkout que regrava os arquivos com CRLF (`core.autocrlf=true`) não
aparece como alterado.

O `--conflict-report <arq>` grava o plano em JSON num arquivo novo, ou sobre um relatório
anterior. Um caminho em `.redevkit/`, um arquivo do kit, o `AGENTS.md`, o `CLAUDE.md`, um arquivo
de configuração ou qualquer outro arquivo existente é recusado (código de saída 2).

Um arquivo gerenciado que você apagou continua apagado: o `update` diz quantos estão ausentes e
o `redevkit update --restore` os traz de volta sem tocar nos arquivos que você alterou (o
`init --force` também os traz, mas sobrescreve os arquivos em conflito, depois do backup).
Os dois também devolvem as entradas de config que você removeu.
Quando o kit muda um arquivo que você apagou, um `update` avisa e salva a versão nova em
`.redevkit/conflicts/<id>/`.
O `redevkit doctor` trata como erro a falta de um arquivo do pipeline (uma skill `redevkit-*`,
uma auditoria ou um template) e como aviso a falta de uma skill de conhecimento ou de uma
persona.

`init`, `update`, `target` e `uninstall` fazem backup dos arquivos que vão mudar em
`.redevkit/backups/<id>/`:

```bash
redevkit rollback --list       # lista os backups
redevkit rollback --dry-run    # mostra o que seria restaurado
redevkit rollback              # desfaz a última operação
```

Um primeiro `init` que não alterou nenhum arquivo seu não cria backup, então o `rollback` não
tem o que desfazer: use `redevkit uninstall` (o backup da remoção fica e, no Claude Code, também o
`CLAUDE.md` e o `AGENTS.md` para o qual ele aponta).

Sem `--backup`, o `rollback` desfaz a última operação (o backup que ela criou). Os arquivos que essa
operação alterou voltam inteiros, então o que você mudou no `AGENTS.md`, na config ou num arquivo do
kit depois dessa operação também sai do projeto: o `rollback` (e também o `rollback --dry-run`) diz quais são
esses arquivos, e o backup `pre-rollback` guarda a sua versão. Com
`--backup <id>` de uma operação mais antiga, desfaz em cadeia, da mais recente até ela; se um
elo não tiver backup (uma execução com `--no-backup`), nada é alterado. Todos os backups da
cadeia são conferidos antes de qualquer escrita (um backup incompleto é recusado) e, depois de
restaurar, todo arquivo do manifesto restaurado precisa existir. Antes de restaurar, o
`rollback` salva o estado atual como `pre-rollback-<id>`; para desfazer um rollback, rode
`redevkit rollback --backup pre-rollback-<id>`. Uma operação já desfeita não é desfeita de novo:
`rollback` repetidos voltam uma operação por vez e param na primeira.

Quando uma gravação falha no meio (arquivo em uso, disco cheio), o comando repõe tudo o que já
tinha alterado e sai com 1. Se algum arquivo não puder ser reposto, a mensagem diz qual é e o
comando que o recupera. Se o próprio processo for morto, rode `redevkit rollback`: ele desfaz a
operação interrompida (o `--list` a mostra como `pending`), mesmo depois de você repetir o
comando; um `rollback` interrompido só precisa ser rodado de novo. Um comando morto enquanto ainda
fazia o backup não tinha alterado nada (o `--list` mostra `preparing`, ou `unreadable` quando o registro do backup
está danificado): o `rollback` avisa e diz
qual backup desfaz a operação anterior. Uma execução interrompida sem
backup (`--no-backup`, ou um primeiro `init` que não alterou nenhum arquivo seu) não tem o que
restaurar: repita o comando.

Quando o `.redevkit/manifest.json` não pode ser lido (por exemplo, por um conflito de merge nele),
pegue uma versão válida no git e atualize: `git checkout HEAD -- .redevkit/manifest.json` e depois
`redevkit update`. Sem uma versão válida no git, mova o arquivo para fora do projeto e rode
`redevkit init` com a mesma versão da CLI, os mesmos alvos e o mesmo idioma: ele reconhece os arquivos
instalados e mantém os que você alterou. Nesse estado, o `rollback` recusa um backup de antes da
instalação, que removeria o kit, a menos que você o indique com `--backup`.

As versões até a 1.5.2 não registravam se uma operação terminou nem os arquivos que ela criou: o
`rollback` descobre o resultado pelos backups e pelos arquivos do projeto. Quando eles não
permitem saber, ele não altera nada e mostra o comando para cada escolha. Os arquivos que uma
operação interrompida dessas versões já tinha criado continuam no projeto.

`.redevkit/backups/` e `.redevkit/conflicts/` se ignoram sozinhos no git, porque um backup pode
ter uma cópia do seu `.claude/settings.json`. A CLI mantém as permissões dos arquivos que
regrava. No Windows, a cópia no backup, e um arquivo restaurado depois de apagado, ficam com as
permissões da pasta em que estão. Um arquivo que é um hard link (`mklink /H`) é trocado por um
arquivo separado: o conteúdo no outro nome não muda e, no Windows, o arquivo novo também fica com
as permissões da pasta.

`init`, `update`, `target`, `rollback` e `uninstall` usam a trava `.redevkit/redevkit.lock`:
um segundo comando no mesmo projeto espera até 15 s (`REDEVKIT_LOCK_WAIT_MS`) e depois falha
sem alterar nada; uma trava órfã (processo encerrado, ou sem atividade há 5 min) é removida.
`--dry-run`, `status` e `doctor` não usam a trava. O campo `targets` do manifesto precisa
listar `claude`, `codex` e/ou `antigravity`. Com o bloco REDEVKIT do `AGENTS.md` malformado, o `uninstall`
(inclusive em `--dry-run`) para antes de remover qualquer arquivo. O `init`, o `update`, o
`target` e o `uninstall` também param, sem alterar nada, quando precisariam gravar o `AGENTS.md`, o
`CLAUDE.md`, o `.claude/settings.json` ou o `.codex/config.toml` e o arquivo não está em UTF-8
(Windows-1252 ou UTF-16, por exemplo): converta-o e repita o comando. Um arquivo que eles não
precisam gravar só gera um aviso.

## Solução de problemas

| Sintoma | Como resolver |
| --- | --- |
| `redevkit` não é reconhecido | Use `npx redevkit@latest …`, ou confira a instalação global do npm e o `PATH`; reabra o terminal. |
| A execução sem terminal interativo pede confirmação | Acrescente `--yes`, e também `--target` e `--lang` para deixar as escolhas explícitas. Um `--dry-run` não interativo dispensa o `--yes`. |
| As skills não aparecem | Confira o alvo instalado, abra no agente a própria pasta do projeto e reinicie a sessão. |
| O `agy -p` deixa trabalho por fazer, com código de saída 0 | Sem sandbox de terminal, ele nega o comando sem regra e segue. Cole as [regras de permissão](#confiança-e-segurança); o `redevkit doctor` as mostra de novo. |
| O Codex ignora a config ou as personas | Marque o projeto como confiável e rode `redevkit doctor`. Sem confiança, as personas ainda rodam inline. |
| O Claude Code recusa uma auditoria ou o executor de testes em `claude -p` | Ali ninguém pode responder ao pedido de permissão. Libere os scripts que você quer para aquela execução ou no seu próprio `permissions.allow`; uma regra para o `test_runner.py` aprova qualquer programa que ele receber. |
| O `claude -p` termina com trabalho pela metade, às vezes com código de saída 0 | O Claude Code encerra os subagentes que ainda estão em segundo plano 10 minutos depois do último turno. Defina `CLAUDE_CODE_DISABLE_BACKGROUND_TASKS=1` nessa execução, para que rodem em primeiro plano, ou aumente o limite com `CLAUDE_CODE_PRINT_BG_WAIT_CEILING_MS` (`0` espera sem limite). |
| O limite de uso do plano acaba no meio do trabalho | O agente pode ser cortado sem aviso, e vale o que já está gravado em `specs/`, no código e na memória. Quando o limite voltar, rode `redevkit-status` e repita o comando: o create segue da próxima tarefa aberta. Para gastar mais devagar, use `--max-subagents 1`; para gastar menos de uma vez, implemente por faixa de tarefas (`redevkit-create T001-T010`). Se quiser também um teto no runtime (que não cobre todos os casos: [notas de runtime](docs/notas-runtime.md)): `CLAUDE_CODE_MAX_CONCURRENT_SUBAGENTS` no Claude Code, ou `max_concurrent_threads_per_session` em `[agents]` no `config.toml` do Codex. O Antigravity não tem essa chave. |
| Auditorias aparecem como `SKIPPED` | Leia o motivo: pode faltar Python, uma ferramenta externa, a URL da aplicação ou o projeto não ter o que auditar. |
| O `update` reportou conflitos | Compare o seu arquivo com a versão nova em `.redevkit/conflicts/` e faça o merge à mão; o próximo `update` considera resolvido o arquivo editado. |
| O projeto tem `CLAUDE.md`, `memory-bank/` ou outro kit | Leia o [guia de migração](docs/migracao.md) e rode `init --dry-run` antes. |

`redevkit status --json` e `redevkit doctor --json` ajudam a diagnosticar a instalação; revise
a saída antes de compartilhá-la.

## Documentação

### Guias em PDF

| Guia | Para quem |
| --- | --- |
| [RDK4DUMMIES.pdf](docs/pdf/RDK4DUMMIES.pdf) | Quem não programa: curso em 14 aulas |
| [RDKMANUAL.pdf](docs/pdf/RDKMANUAL.pdf) | Quem usa o kit: manual completo |
| [RDKAGENTS.pdf](docs/pdf/RDKAGENTS.pdf) | Quem quer escolher ou ajustar um agente: catálogo das 19 personas |

Os PDFs são gerados a partir de fontes deste repositório: veja [docs/pdf](docs/pdf/README.md).

### Documentos técnicos

| Documento | Conteúdo |
| --- | --- |
| [Método](docs/metodo.md) | Constituição, spec, plano, gramática das tarefas, TDD, gates e `--auto` |
| [Comandos](docs/comandos.md) | Entradas, comportamento e saídas de cada comando e da skill de memória |
| [Migração](docs/migracao.md) | Vindo do AG Kit, do Spec Kit, de um `memory-bank/` ou de um `CLAUDE.md` existente |
| [MCP](docs/mcp.md) | Como registrar servidores MCP no Claude Code e no Codex |
| [Auditorias](kit/audits/README.md) | Detecção do intérprete, opções, exclusão de caminhos, códigos de saída, `SKIPPED` (em inglês) |
| [Notas de runtime](docs/notas-runtime.md) | Notas datadas de compatibilidade de cada agente |
| [Autoria do kit](docs/kit-authoring.md) | Contrato para quem edita `kit/` (em inglês) |
| [Aceite](docs/aceite.md) | Decisões mapeadas para a implementação e as verificações |
| [E2E](e2e/README.md), [resultados](e2e/RESULTS.md) | Cenários com agentes reais e as execuções registradas, todas no Windows: 12 de 12 passaram na 2.0.0, e duas repetições do app web reprovaram; na 2.1.0 rodaram só o jogo e o app web, antes de uma mudança ser revertida; na 2.1.1, só o preview; na 2.2.0, o jogo e o app web passaram; na 2.4.0, 16 de 16 passaram com o Claude Sonnet 5.6; na 2.5.0 rodou só o `redevkit-create`, três vezes, para medir o limite de subagentes. O Codex rodou de ponta a ponta até a 1.3.x, e de novo uma vez na 2.2.0, num projeto existente. Ainda não há execução registrada no Antigravity |
| [Changelog](CHANGELOG.md) | Histórico de versões (em inglês) |

## Desenvolvimento

```bash
git clone https://github.com/Reprograme/redevkit.git
cd redevkit
npm ci
node bin/redevkit.js init /caminho/do/projeto   # ou: npm link e depois redevkit init
```

Checks (os mesmos que a [CI](.github/workflows/ci.yml) roda no Linux, no macOS e no Windows):

```bash
npm test                  # testes unitários
npm run validate          # validação do kit
npm run test:audits       # testes das auditorias Python
npm run lint:md           # lint do Markdown
node test/pack-check.mjs  # allowlist do pacote
```

Antes de mudar `kit/`, leia [docs/kit-authoring.md](docs/kit-authoring.md). Acrescente testes
para mudanças de comportamento e atualize a documentação correspondente. Para relatar um
problema, abra uma [issue](https://github.com/Reprograme/redevkit/issues) com a versão da CLI,
o sistema operacional, o agente, o comando executado, o que você esperava e o que aconteceu.

## Licença e créditos

[MIT](LICENSE). O REDEVKIT contém material derivado do [AG Kit](https://github.com/vudovn/ag-kit)
(vudovn, MIT), do [Spec Kit](https://github.com/github/spec-kit) (GitHub, MIT) e do
[Modern Web Guidance](https://github.com/GoogleChrome/modern-web-guidance) (GoogleChrome,
Apache-2.0). Também adapta material do [taste-skill](https://github.com/Leonxlnx/taste-skill)
(Leonxlnx, MIT), do [Superpowers](https://github.com/obra/superpowers) (Jesse Vincent, MIT),
do [Vercel Agent Skills](https://github.com/vercel-labs/agent-skills) (Vercel, MIT), da
[especificação DESIGN.md](https://github.com/google-labs-code/design.md) (Google Labs,
Apache-2.0) e do [awesome-design-md](https://github.com/VoltAgent/awesome-design-md) (VoltAgent,
MIT), e busca as [Web Interface Guidelines](https://github.com/vercel-labs/web-interface-guidelines)
(Vercel Labs, MIT) no momento da revisão. Os créditos e os avisos de licença estão em
[NOTICE](NOTICE).
