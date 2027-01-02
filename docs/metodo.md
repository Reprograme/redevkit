# Método: desenvolvimento orientado a especificação no REDEVKIT

Este documento descreve o método que os comandos do REDEVKIT seguem. Ele foi escrito a
partir dos templates que o kit realmente instala (`kit/templates/pt-BR/` e
`kit/templates/en/`, copiados para `.redevkit/templates/`) e das skills dos comandos. Todo
termo de processo citado aqui existe nesses arquivos. Um teste automático
(`test/docs.test.js`) confere uma lista de termos que os templates não têm, os gates G1–G7, a
linha do TDD e a gramática das tarefas.

Os nomes de seção aparecem em português, como nos templates pt-BR, com o equivalente dos
templates em inglês entre parênteses quando ajuda.

## Visão geral

O trabalho de cada feature passa por artefatos em `specs/NNN-nome/`, nesta ordem:

| Etapa | Pergunta | Artefato | Quem conduz |
| --- | --- | --- | --- |
| Constituição | Quais são as leis do projeto? | `.redevkit/memory/constitution.md` | `redevkit-new` (fase `redevkit-constitution`) |
| Spec | O QUE construir e POR QUÊ | `spec.md`, `checklists/requirements.md` | `redevkit-plan` (fase `redevkit-specify`) |
| Plano | COMO, com qual stack e estrutura | `plan.md`, `research.md`, `data-model.md`, `contracts/`, `quickstart.md` | `redevkit-plan` |
| Design | Qual linguagem visual | `DESIGN.md` na raiz | `redevkit-plan` (gate do `DESIGN.md`) |
| Tarefas | EM QUE ORDEM e QUEM faz | `tasks.md` | `redevkit-plan` (fase `redevkit-tasks`) |
| Análise | O conjunto é consistente? | relatório na resposta | `redevkit-plan` (fase `redevkit-analyze`) |
| Implementação | Construir, testes primeiro | código e testes | `redevkit-create` ou `redevkit-enhance` |
| Teste | A feature cumpre a spec? | `test-report.md` | `redevkit-test` |
| Verificação | O código converge com a spec e roda de verdade? | `verification.md` | `redevkit-verify` |

A spec diz o quê e por quê, nunca como: stack, APIs e estrutura de código ficam no plano.
Nenhum código de aplicação é escrito antes da aprovação do plano (gate G2).

## Constituição

A constituição fica dentro da memória, em `.redevkit/memory/constitution.md`. Ela é criada
pelo `redevkit-new` a partir do template `constitution.md` e só muda por emenda.

Estrutura do template:

- **Princípios Fundamentais** (Core Principles): princípios numerados em algarismos romanos.
  O princípio I vem preenchido; os slots II a V são guias, e você pode ter mais ou menos
  princípios. Cada princípio usa DEVE/DEVERIA (MUST/SHOULD) e traz o motivo.
- **Restrições Técnicas** (Technical Constraints): stack, plataformas, metas de desempenho e
  conformidade, vindas do `tech.md` e das skills de domínio.
- **Design e Interface** (Design and User Interface): o `DESIGN.md` como fonte única da
  verdade visual e o Purple Ban ligado por padrão. É removida quando o projeto não tem
  interface.
- **Fluxo de Desenvolvimento** (Development Workflow).
- **Governança** (Governance): precedência, conformidade, emendas e versionamento.
- Linha final: `**Versão**: … | **Ratificada em**: … | **Última emenda**: …`.

### Test-First por padrão

O princípio I é **Test-First (INEGOCIÁVEL)** e traz uma linha estrutural, que não é
traduzida:

```markdown
**TDD**: required
```

Enquanto essa linha disser `required`, toda história de usuário começa com testes que
expressam os cenários de aceite, e esses testes precisam ser executados e vistos falhando
antes da implementação (vermelho, verde, refatorar). Para dispensar o TDD, por exemplo num
protótipo, é preciso uma emenda aprovada por você que troca a linha para
`**TDD**: waived`, registra o motivo e o alcance e incrementa a versão MAJOR. As fases
`redevkit-tasks` e `redevkit-implement` leem essa linha.

### Emendas e versionamento

- Toda criação ou emenda é mostrada a você e só é gravada depois da confirmação (gate G1).
- A versão segue semver: **MAJOR** para remover ou redefinir um princípio de forma
  incompatível (inclusive dispensar o TDD); **MINOR** para um princípio ou seção novos, ou
  orientação ampliada de forma relevante; **PATCH** para redação e esclarecimentos. A criação
  gera a versão `1.0.0`.
- Cada emenda anexa um **Sync Impact Report** à seção de emendas da constituição em
  `.redevkit/memory/changelog.md`: mudança de versão, motivo, princípios e seções alterados,
  templates a revisar, artefatos ativos a revisar e pendências.
- A fase de constituição **não edita** templates, specs nem código: o Sync Impact Report só
  lista o que depende do princípio alterado, para você ou o próximo comando revisar.

### Precedência

Pedido do usuário > constituição > `AGENTS.md` > skill de comando > persona > skill de
conhecimento. Um pedido que viola um princípio da constituição (código sem os testes do
Test-First, por exemplo) nunca o dispensa: para no G3 até você emendar a constituição (G1) ou
mudar o pedido.

## Spec

O `redevkit-plan` cria a spec quando não há feature ativa ou quando o pedido descreve outra
feature.

### Numeração NNN

- O diretório é `specs/NNN-nome-curto/`. `NNN` é o **maior** prefixo numérico existente em
  `specs/` mais 1, com 3 dígitos (`001` quando `specs/` está vazio ou não existe). Lacunas
  nunca são reaproveitadas; depois de `999` vem `1000`.
- O nome curto tem de 2 a 4 palavras em kebab-case ASCII, sem acentos, com até 40
  caracteres (por exemplo `autenticacao-usuario`).
- Antes de criar o diretório, o agente lista `specs/` de novo. Se dois diretórios tiverem o
  mesmo número (por exemplo depois de juntar branches), ele relata e oferece renumerar o mais
  recente, com sua confirmação. O `redevkit doctor` também detecta números duplicados.

### Conteúdo

O template `spec.md` tem:

- **Cenários de Usuário e Testes** (User Scenarios & Testing): histórias de usuário com
  prioridade (P1 é a mais crítica), cada uma testável de forma independente, com
  **Teste independente** e **Cenários de aceite** no formato Dado/Quando/Então; e **Casos de
  Borda**.
- **Requisitos**: requisitos funcionais `FR-001…` e, quando há dados, **Entidades-Chave**.
- **Critérios de Sucesso**: resultados mensuráveis `SC-001…`, independentes de tecnologia.
- **Suposições** (Assumptions): os padrões escolhidos onde a descrição não disse nada e as
  recomendações adotadas sem resposta no `--auto`.
- **Esclarecimentos** (Clarifications): vazia na primeira versão; a fase de clarify acrescenta
  uma subseção por sessão (`### Sessão AAAA-MM-DD`).
- **Melhorias** (Enhancements): vazia na primeira versão; o enhance acrescenta uma subseção por
  mudança (`### AAAA-MM-DD — título`).

Onde algo não está claro, o agente faz uma suposição informada e a registra em Suposições. O
marcador `[NEEDS CLARIFICATION: pergunta]` só é usado quando a escolha muda escopo,
segurança ou experiência, tem várias leituras razoáveis e nenhum padrão razoável. São **no
máximo 3 marcadores por spec**, resolvidos na hora pela fase de clarify, uma pergunta por
vez.

Depois de escrita, a spec passa pelo laço de qualidade de `checklists/requirements.md` (até
3 iterações). O checklist avalia a qualidade do que está escrito (completo, claro,
consistente, mensurável), não a implementação.

### Branch opcional

A spec **não depende de branch**. Dentro de um repositório git, o plan oferece criar a
branch `NNN-nome-curto`; a resposta fica salva em `.redevkit/memory/active.md` › Preferências
de fluxo (sempre, só desta vez não, ou nunca). Fora de um repositório git, a oferta é pulada.
O kit nunca roda `git init` e nunca faz commit sem você pedir. Só a
oferta escreve a linha `**Branch**` na spec, depois de criar a branch; sem branch nova, a spec não
tem essa linha.

### Feature ativa

A feature em andamento é registrada em `.redevkit/memory/active.md`, na linha
`- Feature: specs/NNN-nome`, junto com a fase atual. Todos os comandos leem esse ponteiro.

## Plano

O `plan.md` é escrito pela persona `project-planner` a partir do template:

- **Resumo** (Summary).
- **Contexto Técnico** (Technical Context): linguagem, dependências, armazenamento, testes,
  plataforma, **Tipo de projeto** (Project Type), metas de desempenho, restrições e escala.
  Valores desconhecidos ficam como `NEEDS CLARIFICATION` até a Fase 0. O verify escolhe as
  auditorias pelo Tipo de projeto.
- **Roteamento por Domínio** (Domain Routing): área → persona → skills e referências →
  motivo. As tarefas tiram o `@persona` desta tabela. A escolha segue a fase
  `redevkit-route`.
- **Verificação da Constituição** (Constitution Check): uma linha por princípio, com o que ele
  exige aqui, status `PASS`, `VIOLATION` ou `N/A` e a evidência. O template marca a seção
  como GATE: ela precisa passar antes da pesquisa da Fase 0 e é repetida depois do design da
  Fase 1.
- **Estrutura do Projeto**: a árvore de documentação da feature e o layout real do código.
- **Design Source-of-Truth**: os deltas desta feature no `DESIGN.md` (ver abaixo).
- **Fases de Execução**: Fase 0 (Pesquisa), Fase 1 (Design e Contratos) e Fase 2
  (Planejamento de Tarefas).
- **Riscos** (Risks): o que pode dar errado, o impacto e a mitigação.
- **Controle de Complexidade** (Complexity Tracking): preenchido só quando a Verificação da
  Constituição tem uma violação que precisa ser justificada.
- **Relatório do Plano**: artefatos, resultado da verificação e contagens da análise. A aprovação
  (gate G2) fica só no front matter (`status`) e no `active.md` (`- Plan approved:`).

As fases do plano:

1. **Fase 0, Pesquisa:** cada `NEEDS CLARIFICATION` vira um item de pesquisa, consolidado em
   `research.md` com **Decisão**, **Motivo** e **Alternativas consideradas**. Num app novo,
   a skill `app-builder` escolhe a stack e o template de scaffolding.
2. **Fase 1, Design e Contratos:** `data-model.md` (entidades, campos, validações, estados),
   `contracts/` (só quando a feature expõe interfaces) e `quickstart.md` (cenários de
   validação executáveis, que o test e o verify percorrem).
3. **Fase 2, Planejamento de Tarefas:** o `tasks.md`, descrito adiante.

Uma violação da constituição interrompe o plano (gate G3) até ser corrigida ou virar uma violação
aceita: justificada no Controle de Complexidade e aceita por você, com a data, nunca por
suposição no `--auto`. A partir daí a análise, a implementação e o verify não param mais por ela,
só pelo que passar do que a linha descreve. O Test-First nunca admite essa exceção. Um princípio
nunca é enfraquecido no plano: mudá-lo é uma emenda separada.

Se o `plan.md` já existe, o plan pergunta se deve atualizar (recomendado) ou recriar.

### Gate do `DESIGN.md`

Quando a feature tem interface (telas, componentes, páginas, HUD, views mobile), o plan
segue a skill `design-spec`: cria o `DESIGN.md` na raiz a partir do template `design.md`, ou
o atualiza no lugar. Existe **um único** `DESIGN.md` por projeto, com tokens nomeados (cores,
tipografia, layout, elevação, formas, movimento, componentes) que o código de interface usa
no lugar de valores avulsos. O Purple Ban vale por padrão: roxo e violeta como cor primária
ou destaque padrão só quando a marca ou o `DESIGN.md` pedirem. O `ux_audit.py` não sabe o papel de
uma cor e reprova todo roxo forte; um uso intencional (uma série de gráfico) se declara com o hex no
`DESIGN.md`.

O `plan.md` ganha a seção **Design Source-of-Truth** com os deltas da feature (tokens,
componentes, telas, estados) e as metas de acessibilidade. Sem interface, a seção diz que
não se aplica.

## Tarefas

O `tasks.md` organiza as tarefas em fases, nesta ordem:

| Fase (pt-BR) | Fase (en) | Conteúdo |
| --- | --- | --- |
| `## Fase 1: Setup` | `## Phase 1: Setup` | Estrutura do projeto e ferramentas; o scaffolding de um app novo |
| `## Fase 2: Fundação` | `## Phase 2: Foundational` | Pré-requisitos que bloqueiam todas as histórias |
| `## Fase 3: US1 - … (Prioridade: P1)` | `## Phase 3: US1 - … (Priority: P1)` | Uma fase por história, em ordem de prioridade |
| `## Fase N: Polimento` | `## Phase N: Polish` | Melhorias que afetam várias histórias |

Trabalho novo entra sempre como uma fase nova no fim (por exemplo `Fase N: Convergência`,
vinda do verify, ou `Fase N: Melhoria AAAA-MM-DD`, do enhance). Tarefas nunca são renumeradas
nem reordenadas.

Dentro de cada fase de história, com TDD ligado, a subseção **Testes (escrever primeiro,
devem falhar)** vem antes de **Implementação**: cada tarefa de teste tem um VERIFY que diz que
o teste falha antes da implementação, e a última tarefa de implementação tem um VERIFY que
diz que os testes da história passam. Com `**TDD**: waived`, a subseção de testes fica
opcional, mas toda tarefa continua com VERIFY.

### Gramática da linha de tarefa

```text
- [ ] T012 [P] [US1] descrição — caminho — @persona — VERIFY: critério
```

| Parte | Regra |
| --- | --- |
| `- [ ]` | Caixa de seleção. Concluída é `- [X]`, marcada só depois de observar o VERIFY |
| `T012` | ID sequencial com 3 dígitos, em ordem de execução; nunca reutilizado |
| `[P]` | Opcional: a tarefa mexe em arquivos disjuntos das outras tarefas da fase e não depende de tarefa inacabada da fase |
| `[US1]` | Obrigatório nas fases de história; ausente em Setup, Fundação e Polimento |
| descrição | Imperativa, específica, um resultado só |
| caminho | Arquivo ou diretório que a tarefa altera, relativo ao repositório |
| `@persona` | Quem executa, escolhida pelo roteamento |
| `VERIFY:` | Critério observável: um comando e o resultado esperado, ou uma checagem concreta |

Os separadores são ` — ` (espaço, travessão, espaço). `T001`, `[P]`, `[US1]`, `@persona` e
`VERIFY:` são tokens estruturais e ficam iguais em qualquer idioma; só a descrição e o
critério são escritos no idioma do projeto.

## Análise

Antes da aprovação, a fase `redevkit-analyze` lê `spec.md`, `plan.md` e `tasks.md` sem
alterar nada e procura duplicação, ambiguidade, lacunas de cobertura e conflitos com a
constituição. Os achados têm severidade `CRITICAL`, `HIGH`, `MEDIUM` ou `LOW`. Violar um
princípio DEVE (inclusive faltar o teste que falha primeiro com TDD ligado) é
`CRITICAL`, exceto uma violação que você já aceitou no Controle de Complexidade. O plan corrige os achados críticos e roda a análise de novo, até 3 rodadas.

Quando o risco pede (autenticação, pagamentos, dados pessoais, API pública, interface
pesada), o plan também gera um checklist de domínio em `checklists/<domínio>.md`.

O plan termina na **aprovação do plano** (gate G2): resumo da feature, stack e Tipo de
projeto, resultado da Verificação da Constituição, deltas de design, tarefas por fase,
resultado da análise e suposições.

## Implementação

O `redevkit-create` (feature nova) e o `redevkit-enhance` (mudança no que existe) usam o
mesmo motor:

- As fases rodam em ordem: Setup → Fundação → US1..n → Polimento; uma fase começa quando
  todas as tarefas da anterior estão `[X]`, bloqueadas (`[!]`) ou puladas por dependerem de
  uma tarefa bloqueada (a pulada continua `[ ]`).
- Cada tarefa é delegada à persona do campo `@persona`: no Claude Code pela ferramenta Agent
  com o subagente da persona; no Codex por `spawn_agent` ou, se o projeto não for confiável,
  aplicando a persona inline a partir do TOML; no Antigravity por `invoke_subagent` ou, sem o
  subagente, inline a partir de `.agents/agents/<persona>.md`.
- Tarefas seguidas da mesma persona vão num só brief, cada uma com seu VERIFY, sua evidência e sua
  marca. Quando o runtime permite, o mesmo subagente continua com o próximo grupo dela, se o grupo
  roda sozinho; o que roda em paralelo usa subagentes novos. No Claude Code, só continua se o
  relatório dele tem menos de 4 minutos: o cache do subagente expira em 5, e retomá-lo depois disso
  regrava o contexto inteiro.
- O orquestrador lê a memória uma vez, por todos: o brief copia as regras da constituição, os
  invariantes e os comandos que valem para aquelas tarefas, e a persona não abre esses arquivos de novo.
  Uma revisão independente lê os arquivos por conta própria.
- Tarefas `[P]` com arquivos disjuntos rodam em paralelo; o resto roda em ordem. Enquanto uma
  história é implementada, os testes das duas próximas já podem ser escritos, em arquivos próprios e num
  só brief. A implementação continua sendo de uma história por vez.
- Os testes de uma história, unitários e de navegador, ficam com uma persona só (`test-engineer`). O
  `qa-automation-engineer` cuida da infraestrutura de testes, dos fluxos que atravessam histórias e do quickstart.
- Com TDD ligado, os testes da história são escritos, executados e vistos falhando pelo motivo
  esperado antes da implementação. Os testes adiantados também: o orquestrador os roda na árvore
  integrada, depois que a história anterior fica verde. A execução que deve falhar usa limites de
  tempo curtos na linha de comando, para não esperar o timeout inteiro de cada teste de navegador.
- Trabalho de interface usa os tokens do `DESIGN.md`.
- Uma tarefa vira `[X]` só depois que o critério VERIFY foi observado.
- Uma parte do VERIFY que só uma pessoa pode fazer (cronometrar um fluxo, um leitor de tela
  real, uma revisão visual) não bloqueia a tarefa: ela vira `[X]` quando o resto é observado,
  com uma linha `MANUAL AAAA-MM-DD: a checagem manual; o que o agente observou` logo abaixo.
  Essa parte nunca conta como `PASS`: o test e o verify a listam em Não verificado. O mesmo
  vale para uma checagem que precisa de uma ferramenta não instalada (a CLI do Lighthouse, o
  Firefox): a tarefa vira `[X]` com uma linha `SKIPPED AAAA-MM-DD: …; install: <comando>` e a
  evidência da ausência (o comando tentado e a saída). Uma ferramenta instalada que falha, ou
  uma checagem que rodou e falhou, é falha (tentativas, depois `[!]`).
- Uma tarefa de Convergência de um achado consultivo de auditoria (que não faz a auditoria dar
  `FAIL`) nunca fica `[!]` só porque o achado continua: quando o código não pode resolvê-lo, ela
  termina `[X]`, com uma linha `MANUAL` que diz quem resolve ou aceita o achado e a evidência.
- Uma feature com páginas web tem no Polimento uma tarefa que roda as auditorias de página (SEO,
  acessibilidade, UX e GEO), uma de cada vez. O que o código resolve é corrigido ali. O que fica
  ganha uma nota `MANUAL` com o motivo, e o verify não cria tarefa de novo para um achado
  consultivo já anotado. Um achado que faz a auditoria dar `FAIL` continua sendo lacuna.
- Uma tarefa que continua falhando depois do limite de tentativas vira `[!]` (bloqueada), com
  uma linha `BLOCKED AAAA-MM-DD: motivo; needs: o que a desbloqueia` logo abaixo. As tarefas
  que dependem dela são puladas. Nenhum comando tenta uma tarefa bloqueada de novo sozinho: ela
  só roda outra vez com `redevkit-create --retry-blocked` (ou quando você a nomeia), e a
  cadeia `--auto` para enquanto houver tarefa bloqueada.

### Subagentes ao mesmo tempo

Quantos subagentes podem trabalhar juntos é escolha sua, feita uma vez por sessão
([a pergunta e a flag](comandos.md)). A regra está em
`kit/phases/redevkit-orchestrate/references/session-limit.md`.

| Limite | O que muda |
| --- | --- |
| `1` | Um subagente por vez, inclusive em segundo plano: sem lote `[P]`, sem testes adiantados e com um só brief no plano. É o mais lento e o de consumo mais regular. Como cada grupo roda sozinho, o mesmo subagente pode continuar com o próximo grupo da persona enquanto o cache dele está quente |
| `3` | O padrão: lotes `[P]` e testes das próximas histórias rodam juntos, até três subagentes na soma |
| Mais de `3` | Só acelera quando há bastante trabalho independente. É um teto: o agente nunca abre um subagente para completar o número |

As tarefas, as personas, os testes, as auditorias e os gates são os mesmos com qualquer número, e uma
tarefa com `@persona` nunca passa para a sessão principal por causa do limite.

O limite controla o **ritmo** do consumo. Não é um modo de economia: o total também pode mudar com o número,
e o kit não promete quanto nem para que lado. Se o trabalho não cabe na janela de uso do seu
plano, o que ajuda é dividir a entrega: um plano menor, ou o `redevkit-create` por faixa de tarefas. O kit não
lê quanto resta da janela. E o limite é uma instrução ao agente, não uma trava: o Claude Code e o Codex têm
um teto próprio, opcional, e o Antigravity não tem ([notas de runtime](notas-runtime.md)).

O número não é gravado na memória nem nos relatórios, que são versionados: ele é de quem está na sessão.
Se uma compactação o perder, o comando pergunta de novo; no `--auto` ou sem usuário, usa `1`.

### Mudança no que já existe

O enhance registra a mudança como delta datado na spec (`## Melhorias` (Enhancements) ›
`### AAAA-MM-DD — título`) e anexa as tarefas numa fase nova
(`## Fase N: Melhoria AAAA-MM-DD`); se não houver feature correspondente, cria uma
spec leve. Uma mudança grande (nova história de usuário, mudança de modelo de dados ou de
arquitetura, mudança incompatível de contrato público, ou cerca de 10 tarefas ou mais) é
redirecionada para o plan; um acréscimo compatível pequeno, como um endpoint ou um campo
opcional, não conta como grande. Antes de implementar, o enhance apresenta o delta e as tarefas e pede a sua aprovação,
que vale como o G2 (também no `--auto`); sem ela, grava o delta e as tarefas, mantém
`- Plan approved: no` e não implementa nada.

**De quem é a aprovação.** A aprovação do G2 vale para uma feature e para o texto que você viu. Ela fica no front matter da
spec (e do plano) dessa feature, em `status: approved`, e na linha `- Plan approved:` do
`active.md`, que só fala da feature ativa. Uma mudança que você não aprovou derruba a aprovação e
deixa na spec o campo `pending`, com o comando que pode aprová-la: `pending: enhance` para uma
melhoria (ou spec leve) já escrita com as tarefas, `pending: plan` para uma revisão do plano ou um
esclarecimento que o altera. O campo continua na feature quando outra vira a ativa, e só a
aprovação ou o descarte o tira. O descarte é a sua outra resposta à pergunta de aprovação: o texto e
as tarefas voltam ao que estava aprovado (o de um `pending: plan` vem do git), e o `changelog.md`
guarda o motivo. Enquanto ele existe, o create não roda e o verify de outra feature não
transforma a mudança em tarefa: ela aparece em Não verificado.

Create, enhance e debug terminam com uma **verificação leve** nos arquivos alterados: build ou
checagem de tipos, os testes tocados e o lint. No debug, quando nenhum arquivo mudou depois do
bug test, as checagens que o `test.md` e o `fix.md` já registraram são citadas em vez de
rodadas de novo (o bug test, por sua vez, cita as do `fix.md` do mesmo debug, mas sempre roda
a reprodução original). No create e no enhance, uma falha causada pelo
próprio trabalho é corrigida na hora, dentro do limite de tentativas do motor; o que continua
falhando vai para `active.md` › Known issues e fica para o test. A verificação completa é o
`redevkit-verify`.

## Verificação por execução

Nenhum comando declara sucesso sem evidência: o comando que rodou e o resultado observado
(código de saída, contagens de teste, status HTTP). Uma checagem que não rodou aparece como
`SKIPPED (motivo)`, nunca como `PASS`.

- **Test** (`redevkit-test`): testa **só a spec ativa** (escopo `spec`). Mapeia cada cenário
  de aceite da spec (e do `quickstart.md`) para um teste, gera os que faltam sem mexer no
  código da aplicação e roda o **conjunto de testes da spec**: os testes mapeados, os gerados
  nesta execução, os arquivos de teste das tarefas e os testes de regressão dos bugs da
  feature. Roda pelo `test_runner.py --paths` quando há Python (com `--cmd` quando o `tech.md`
  registra o comando de teste, o que serve para qualquer suíte), ou pelo comando de teste do
  projeto, sempre de forma não interativa e com limite de tempo; quando o comando de teste não
  aceita arquivos, roda a suíte inteira e registra o escopo `spec (full suite)`. O comando de
  teste registrado no `tech.md` roda a suíte inteira: sem filtros, listas de testes pulados,
  subconjuntos de caminhos ou flags que transformem falha em sucesso, e nunca é reduzido para
  conseguir um verde; uma mudança nele vai para o `changelog.md` com o motivo, e rodar menos
  testes é decisão sua. O veredito é `PASS` só quando nenhum teste do escopo da execução
  falhou (todos os comandos saíram com 0, ou as únicas falhas estão em **Fora da spec**, no
  escopo `spec (full suite)`, ou são `baseline`, no escopo `global`), todas as suítes do escopo rodaram
  (inclusive a de uma segunda stack do projeto) e todo cenário
  automatizável mapeia para um teste que passa; qualquer outra coisa é `FAIL`. Um cenário
  que não dá para automatizar no ambiente fica `SKIPPED (motivo)` em **Não verificado**: não
  reprova a execução e nunca conta como `PASS`. O mesmo vale para o que você ainda não aprovou
  na spec, que fica `SKIPPED (waiting for approval)`: não ganha teste, e um teste vermelho que só
  confere esse conteúdo não reprova a execução. Toda falha recebe uma classe, e o handoff
  segue a classe (ver [Classes de falha](#classes-de-falha)). Um `PASS` prova a feature, não o
  projeto: o próximo passo é o verify (o único caminho para o deploy) ou um novo plan.
- **Debug** (`redevkit-debug`): reproduz o problema, testa hipóteses com evidência, escreve
  primeiro o teste de regressão que falha, aplica a menor correção e confirma. O resultado do
  bug é `verified`, `partial` ou `failed`. Qualquer que seja o resultado, o debug devolve para
  o laço que mandou a falha: o test (escopo `spec`) ou o verify (escopo `global`); chamado fora
  de um laço, pergunta para onde ir e recomenda pelo contexto. Quando a causa não é um bug do
  código (o teste está errado, o comportamento nunca foi construído, o ambiente não deixa a
  suíte rodar), o debug para sem corrigir e devolve ao laço de origem (test ou verify, que
  julga o teste de novo), ao create ou a você. Quando julga a falha de um laço como comportamento
  esperado, pergunta a você o que está errado: a spec (`redevkit-enhance`), o fluxo do
  `quickstart.md` ou o código; só com a sua resposta de que o código está errado ele volta a
  corrigir essa falha.
- **Verify** (`redevkit-verify`): verifica no **escopo global**. Começa pela **suíte
  inteira**: se a última execução da suíte inteira no `test-report.md` (escopo `global`, ou um
  `PASS` em `spec (full suite)`) foi sobre o mesmo estado do código atual (o mesmo Tree
  fingerprint) e os mesmos cenários (a tabela de cobertura dela ainda descreve a spec: todo ID de
  cenário tem linha, nenhuma com texto mais novo), ela é reaproveitada: um `PASS` global segue; um
  `PASS` em `spec (full suite)`
  segue só se não listou falhas fora da spec; um `FAIL` nunca é reaproveitado, qualquer que seja a classe,
  nem um `PASS` seguido de uma execução `FAIL`, nem um `PASS` que pulou conteúdo já aprovado depois. Senão,
  o verify executa o procedimento do `redevkit-test` no escopo `global` e grava a execução no
  `test-report.md`; o mapeamento parte da tabela da última execução, e só o que mudou é mapeado
  de novo. Com os testes verdes, a fase `redevkit-converge` compara o código com
  spec, plano e tarefas da feature ativa e de cada feature da lista
  [Unverified](#features-não-verificadas), e cada lacuna vira uma tarefa anexada na fase de
  Convergência (uma seção só, no `tasks.md` da feature ativa, para todas as features da
  execução). O verify decide a rodada de convergência uma vez por execução, antes da primeira
  feature, e a repassa a todas. Achados LOW viram tarefa só na primeira rodada de convergência
  da spec (o `tasks.md` ainda não tem fase de Convergência); da segunda rodada em diante um achado LOW
  novo vai para a lista **Polimento (não bloqueia)** do `verification.md`, não é lacuna e não
  impede o `converged+verified`; achados CRITICAL, HIGH e MEDIUM viram tarefa em toda rodada.
  Depois vêm a execução real (build e, quando o Tipo de projeto tem runtime,
  subir a aplicação e percorrer os fluxos críticos do `quickstart.md`, sem rodar a suíte de
  novo) e as auditorias (uma execução de `verify_all.py` ou `checklist.py`, ou `SKIPPED` sem
  Python). As auditorias julgam o código que as features no escopo escreveram: só os achados
  em arquivos que elas criaram ou alteraram viram tarefa ou `failed` (avisos e achados que não fazem
  a auditoria dar `FAIL` são consultivos e seguem a regra dos achados LOW: tarefa só na primeira
  rodada, depois Polimento); achados no resto do
  projeto são **linha de base** (dívida que já existia) e achados em código de terceiros ou
  gerado ficam fora do escopo, e nenhum dos dois muda o veredito. O veredito é
  `converged+verified`, `gaps` ou `failed`, e só um `converged+verified` libera o deploy. Uma
  spec leve do enhance (sem `plan.md`) também é verificada: o contexto técnico vem do
  `tech.md`.

### Classes de falha

Um teste vermelho tem mais de uma causa, e cada causa tem um dono. O `redevkit-test` dá uma
classe a cada falha e a registra no relatório (**Failure class**); o handoff segue a classe:

| Classe | Quando | Para onde vai |
| --- | --- | --- |
| `environment` | A suíte não rodou ou não terminou: dependência ou ferramenta ausente, quebra antes de qualquer teste, tempo esgotado (`[TIMEOUT]`), porta ocupada | Não é bug. Corrige-se o ambiente e roda-se o test de novo; nunca vai para o debug |
| `baseline` | Só no escopo `global`, enquanto o projeto nunca teve uma execução da suíte inteira toda verde (`PASS` global sem nenhuma falha de baseline nem falha à espera de aprovação, ou `PASS` em `spec (full suite)` sem falha em Fora da spec, também quando o verify o reaproveitou): um teste num arquivo que as features no escopo não criaram nem alteraram, cuja falha não aponta para código que elas mudaram e, quando já houve um run `global` que executou a suíte, que o mais recente deles listou em Falhas de baseline | Já falhava antes. Fica listado em **Falhas de baseline** e em Não verificado; não vira tarefa, não vai ao debug e não reprova a execução. Depois da primeira execução da suíte inteira toda verde, todo teste vermelho é regressão |
| `test-defect` | O teste está errado: contradiz a spec ou falha por erro próprio; ou falta: um cenário automatizável continua `MISSING` depois da geração | O próprio test corrige o teste (nunca o código), citando o cenário da spec como evidência, e roda a suíte mais uma vez; um teste ausente ganha mais uma tentativa de geração. Quando a correção depende de você (decisão de spec, ou como testar o cenário), pergunta; a resposta vai para os Esclarecimentos da `spec.md` e as próximas execuções a seguem. No `--auto` ou numa execução não interativa, o agente nunca responde essa pergunta sozinho: a falha continua `test-defect`, nada vai para os Esclarecimentos e a execução para. Depois de responder, rode de novo o comando que roda aquele teste (o test, ou o verify quando a execução é `global`): o verify nunca reaproveita um `FAIL` |
| `not-implemented` | O comportamento pertence a uma tarefa aberta `[ ]` ou bloqueada `[!]` | `redevkit-create` |
| `product-defect` | O teste bate com a spec e o código se comporta de outro jeito | `redevkit-debug`, que devolve ao laço de onde veio |

O veredito da execução continua sendo `PASS` ou `FAIL`: uma suíte que não rodou nunca é
verde. O que muda é o caminho de saída.

### Laços de teste e G5

A definição exata está em `redevkit-test/references/loops.md`. Há dois laços, um por escopo:

| Escopo | Comando | O que roda | Laço | Limite |
| --- | --- | --- | --- | --- |
| `spec` | `redevkit-test` | Só os testes da spec ativa | test → debug → test | 5 rodadas de debug → G5 |
| `global` | `redevkit-verify` | A suíte inteira, convergência, execução e auditorias | verify → debug → verify | 3 rodadas de debug, ou 3 rodadas sem convergir → G5 |

Só defeitos de código entram num laço: uma falha `product-defect` e, no verify, um build que
quebra, uma aplicação que não sobe, um fluxo quebrado ou uma auditoria bloqueante. O estado
dos laços fica em `.redevkit/memory/active.md` › Últimos resultados, em linhas da feature
ativa (os rótulos ficam em inglês):

- `- Failing scope:` (`spec`, `global` ou `none`): o test grava `spec` quando a falha é do
  debug, o verify grava `global` (também quando o G5 segura o handoff); o debug lê a linha para saber se devolve ao test ou
  ao verify. Sem linha (debug chamado por você fora de um laço), o debug pergunta.
- `- Test cycle:` (laço `spec`): o debug soma 1 rodada sempre que devolve ao test (corrigiu
  código ou testes, ou devolveu dizendo que o teste está errado) e quando manda ao create um
  comportamento que nunca foi construído, para que test → debug → create → test também tenha
  limite; um test `PASS` zera. Se o
  test discorda de um debug que disse "o teste está errado", vira uma pergunta de spec para
  você, e a falha não volta ao debug. Com 5 rodadas e o test ainda vermelho, em vez de ir para o debug
  de novo, dispara o G5.
- `- Correction cycle:` (laço `global`): o debug soma 1 rodada quando devolve ao verify ou
  manda ao create um comportamento que nunca foi construído (zera com `converged+verified` ou
  `gaps`; um test `PASS` não zera); o verify soma 1 rodada sem convergir a cada `gaps` e a
  cada `failed` que vai para o create (só zera com `converged+verified`). Um `failed` que vai
  para o debug é contado pelas rodadas de debug, para que o limite de 3 debugs valha. Execuções de testes não
  mexem nesse contador, então o ciclo gaps → create → test → verify também chega ao limite. Um
  `failed` só por `environment` não altera os contadores, e um teste devolvido como
  errado numa falha `global` volta ao verify e conta como rodada de debug. O G5 dispara num
  `failed` que iria para o debug com 3 rodadas de debug, ou com 3 rodadas sem convergir; um
  `failed` por `environment` ou `test-defect` aponta a correção ou a pergunta, nunca o G5.

No G5 a cadeia para, mesmo no `--auto`, e pergunta:

1. Revisar o plano (recomendado): zera os contadores do laço e segue para o `redevkit-plan`.
2. Continuar: zera os contadores do laço e segue o handoff do veredito (o debug para um
   defeito de código, o create para lacunas).
3. Parar: o G5 fica pendente; o próximo comando do laço pergunta de novo.

Assim, nenhum caminho do pipeline fica em loop. A linha `- Verify pending:` das versões até a
1.1 não existe mais: o deploy passou a exigir um verify, e a linha é apagada na próxima
gravação.

### Features não verificadas

Depois de um test `PASS` você pode seguir direto para um novo `redevkit-plan`. Quando a
feature ativa muda, a anterior entra na linha `- Unverified:` do `active.md`, a menos que o
último verify dela seja `converged+verified` sobre o código atual e sem tarefa aprovada ainda
aberta (um enhancement aprovado e não implementado conta), ou que o plano dela nunca
tenha sido aprovado (`- Plan approved: no` e nenhuma tarefa `[X]` no `tasks.md`): essa fica fora
da lista, para que o verify não transforme o escopo dela em tarefas sem o G2, e você é avisado
numa linha. O próximo verify converge
e audita a feature ativa e todas as da lista (se a ativa espera aprovação, ele antes torna ativa uma
da lista), e a esvazia (`none`) quando termina em
`converged+verified`. Uma lacuna de uma feature da lista vira tarefa de Convergência no
`tasks.md` da feature ativa (citando a spec de origem), porque o create e o test trabalham só
na feature ativa. Enquanto a lista não está vazia, o deploy fica `BLOCKED`; uma feature
abandonada sai da lista quando você pede ao `redevkit-memanager`, com o motivo no
`changelog.md`. Assim nenhuma feature pula a convergência e as auditorias.

Um teste fora do conjunto da spec não decide o test: os testes que você pede para
comportamento fora da spec são gerados, mas ficam em **Fora da spec**, e no escopo
`spec (full suite)` (o comando de teste não seleciona arquivos) o mesmo vale para o resto da
suíte. Quem julga a suíte inteira é o verify.

### Estado do código

Os relatórios de test e verify registram o **estado do código** de cada execução: commit
(HEAD), branch, árvore de trabalho (clean ou dirty), arquivos alterados e o **Tree
fingerprint**, calculado por `.redevkit/audits/code_state.py`. O fingerprint é um hash do
conteúdo dos arquivos do projeto. Ficam de fora `.redevkit/`, `specs/`, as pastas dos agentes e
os arquivos não rastreados que são dependência, saída de build ou relatório gerado, ou que o git
ignora (um `.env`, por exemplo): mexer neles depois do verify não bloqueia o deploy. Ele muda
quando qualquer outro arquivo é criado, apagado ou editado, rastreado pelo git ou não, também
numa pasta de código que se chama `build/` ou `vendor/`; um arquivo rastreado conta mesmo quando
casa com o `.gitignore`. Não depende do shell nem do histórico de commits, e só se compara com
outro calculado do mesmo jeito (com git ou sem git). Dois estados são o mesmo quando o
fingerprint é igual; um commit feito depois do teste não o altera. O verify usa esse valor para decidir se reaproveita a última execução da suíte
inteira. Sem Python o fingerprint fica `n/a`, nada é reaproveitado e o deploy pede que você
instale o Python ou confirme por override. A referência do deploy é sempre o **último verify**
da feature ativa (sem feature ativa, ou com uma em que nada foi construído ainda, o verify mais
recente entre todas), nunca uma execução de teste (o test cobre só a spec ativa): ele precisa ser
`converged+verified`, ter o mesmo estado do código atual, nenhuma execução do
`test-report.md` posterior à que ele usou pode ser `FAIL` (um test vermelho depois do verify o
invalida, mesmo sobre o mesmo código, e o test marca a linha `- Verify:` como `invalidated by
test FAIL`), e a lista `- Unverified:` precisa estar vazia.

Qualquer outra situação deixa o deploy `BLOCKED`. A única saída é um override com o motivo
registrado no relatório (`OVERRIDDEN`), e mesmo assim a confirmação do gate G6 continua.

## Relatórios

| Relatório | Onde | Regra |
| --- | --- | --- |
| Testes | `specs/NNN-nome/test-report.md` | Somente acréscimo: uma seção datada por execução, com escopo (`spec`, `spec (full suite)` ou `global`), estado do código, comandos, resultados, cobertura dos cenários e veredito `PASS` ou `FAIL` |
| Verificação | `specs/NNN-nome/verification.md` | Somente acréscimo: estado do código, features no escopo, evidência de testes (execução da suíte inteira usada e se foi reaproveitada), convergência, evidência de execução, auditorias, lista do que não foi verificado e veredito |
| Bug | `.redevkit/bugs/<slug>/assessment.md`, `fix.md`, `test.md` | Avaliação (reprodução, hipóteses, causa raiz), correção (teste de regressão escrito primeiro) e confirmação |
| Avaliação de ideia | `.redevkit/assessments/<slug>/intake.md`, `research.md`, `definition.md`, `shape.md`, `decision.md` | Decisão `go`, `needs-clarification` ou `kill` |
| Auditoria pós-quântica | `specs/NNN-nome/pqc-audit.md`, ou `.redevkit/post-quantum/AAAA-MM-DD-audit.md` quando estacionada | Inventário pelas seis ações do advisory da NSA, achados e a spec de correção que o `redevkit-post-quantum` abre |
| Deploy | `.redevkit/deploys/AAAA-MM-DD-<ambiente>.md` | Pré-condições, pré-voo, plano de deploy, plano de rollback, confirmação de produção, execução, smoke test e desfecho `succeeded`, `failed`, `rolled-back` ou `aborted` |

Os vereditos e status (`PASS`, `FAIL`, `SKIPPED`, `converged+verified`, `gaps`, `failed`,
`verified`, `partial`, `go`, `kill` e os demais) ficam em inglês em qualquer idioma, para
que outros comandos consigam lê-los.

## Gates

Gate é um ponto onde a cadeia sempre para e espera você, inclusive com `--auto`:

| Gate | Quando |
| --- | --- |
| G1 | Criação ou emenda da constituição |
| G2 | Aprovação do plano (fim do `redevkit-plan`) ou do delta do `redevkit-enhance` |
| G3 | Violação da constituição, em qualquer fase, que você não aceitou no plano |
| G4 | Ação destrutiva ou irreversível |
| G5 | Limite de um laço de teste: 5 rodadas de debug no escopo da spec; no global, 3 rodadas de debug ou 3 rodadas sem convergir (ver [Laços de teste e G5](#laços-de-teste-e-g5)) |
| G6 | Deploy (só você dispara) |
| G7 | Escolha sobre memória legada |

Fora dos gates, as perguntas seguem uma política única: só o que muda escopo ou arquitetura,
uma pergunta por vez, no máximo 3 opções com a recomendada primeiro, no máximo 5 perguntas
por comando, e toda suposição registrada.

## Modo `--auto`

`redevkit-new`, `redevkit-brainstorm`, `redevkit-plan`, `redevkit-create`,
`redevkit-enhance`, `redevkit-test`, `redevkit-debug` e `redevkit-verify` aceitam `--auto`.
Com ele, a cadeia segue sozinha:

```text
feature nova:                new → plan → create → test
mudança em algo existente:   enhance → test  (mudança grande: enhance → plan)
  tarefa bloqueada no create ou no enhance → para e lista o que cada uma precisa
  test PASS (escopo spec) → verify
  test FAIL, por classe de falha:
    product-defect  → debug → test (laço spec; G5 com 5 rodadas de debug)
    not-implemented → create → test
    environment     → para e diz o que corrigir no ambiente
    test-defect     → para quando a correção depende da sua resposta
  verify (suíte inteira):
    converged+verified → para antes do deploy
    gaps   → create → test → verify (G5 na 3ª rodada sem convergir)
    failed, por classe de falha:
      defeito de código → debug → verify (laço global; G5 com 3 rodadas de debug)
      not-implemented   → create → test → verify (conta como rodada sem convergir)
      environment, test-defect ou só tarefas bloqueadas → para
  G5 (limite de um laço) → para e pergunta
```

No `--auto`, a descrição dada ao `redevkit-new` vira a primeira feature (MVP) do plan, e as
perguntas fora dos gates são respondidas com a recomendação e registradas como suposições
(na seção Suposições da spec ou no relatório), exceto as duas que o comando guarda para você: a
de um `test-defect`, que para a cadeia, e a redução do comando de teste do `tech.md` (o agente
mantém o comando atual). Mais uma pergunta continua sua: quantos subagentes podem trabalhar ao mesmo
tempo, feita uma vez, pelo primeiro comando da cadeia que pergunta (se ela começa no `redevkit-brainstorm`, é o plan ou
o enhance), que passa a resposta adiante com `--max-subagents`.
A cadeia para em todos os gates: o plano precisa da sua aprovação (G2)
mesmo no `--auto`. O deploy nunca faz parte da cadeia.

## Handoff

Todo comando termina com uma seção de handoff: o próximo comando e o motivo. Por exemplo, o
test verde aponta para o verify (o único caminho para o deploy) ou para um novo plan; o test
vermelho aponta para o comando que a classe da falha indica; o debug devolve ao test ou ao
verify, conforme o laço de onde a falha veio; e o verify `converged+verified` aponta para o
deploy (que só você dispara). O `redevkit-status` sugere o próximo comando a
partir dos fatos que leu.

Nenhum comando aponta para o `redevkit-post-quantum`: como o deploy, ele só roda quando você o
chama, nunca entra no `--auto` e nunca aponta para si mesmo. A saída dele entra no pipeline
pela porta de sempre: a spec que ele abre segue para o `redevkit-plan`, e achados novos de uma
reauditoria vão para o `redevkit-enhance` da feature pós-quântica.
