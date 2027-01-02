# Referência dos comandos

Os 11 comandos do pipeline, o comando de auditoria pós-quântica (`redevkit-post-quantum`), a
skill de memória e a skill de autoria `skillify`. Cada seção
resume a skill instalada (o `SKILL.md` em `kit/commands/`, `kit/memory/` ou `kit/skills/`); em
caso de dúvida, vale a skill.

Como invocar:

- **Claude Code:** `/redevkit-<nome>`, seguido do texto livre. Exemplo:
  `/redevkit-plan --auto login com e-mail e senha`.
- **Codex:** `$redevkit-<nome>`, seguido do texto livre. Exemplo:
  `$redevkit-plan --auto login com e-mail e senha`.
- **Antigravity:** `/redevkit-<nome>`, como no Claude Code. Quais agentes estão instalados vem dos
  [alvos](#alvos-e-permissões-na-cli).

Regras comuns a todos os comandos:

- **Início:** fase 1 da memória: o comando lê só os arquivos de memória que lista, todos de
  uma vez, cada um uma vez e inteiro. Sem comando ou sem lista, lê `MEMORY.md`, `constitution.md` e `active.md`.
  Linha canônica: `📖 Memória carregada. Último registro: AAAA-MM-DD.` (`n/a` quando a data
  não é conhecida).
- **Fim:** fase 3 da memória nos comandos que modificam algo (linha `💾 Memória atualizada
  (arquivos).`) e uma seção de **handoff** com o próximo comando e o motivo.
- **Perguntas:** só o que muda escopo ou arquitetura, uma por vez, no máximo 3 opções com a
  recomendada primeiro, no máximo 5 por comando. Subagentes nunca perguntam. No `--auto` ou
  em execução não interativa, a recomendação é adotada e registrada como suposição, exceto nos
  gates e nas perguntas que o comando guarda para o usuário (por exemplo, se um teste está
  errado, no `redevkit-test`, ou reduzir o comando de teste do `tech.md`).
- **Subagentes ao mesmo tempo:** na primeira chamada da sessão, `redevkit-new`, `redevkit-plan`,
  `redevkit-create`, `redevkit-enhance`, `redevkit-test`, `redevkit-debug` e `redevkit-verify` perguntam
  quantos subagentes podem trabalhar juntos: até 3 (recomendado), 1 por vez ou até 6. Qualquer inteiro
  a partir de 1 vale; `0` não. A pergunta vem depois das pré-condições e antes do passo 1, também no
  `--auto`, não conta nas 5 do comando e não se repete na sessão. `--max-subagents <n>`, ou o número dito
  em palavras, responde sem perguntar e troca o limite no meio da sessão. Sem ninguém para responder
  (`claude -p`, `codex exec`, `agy -p`) e sem número, vale 3. Um limite menor na constituição prevalece, e o
  número vale acima de todo "em paralelo" deste documento. O
  `redevkit-brainstorm` e o `redevkit-post-quantum` não perguntam, mas obedecem a um limite que a sessão já
  tenha. O número muda o ritmo, não o trabalho ([o que muda com cada limite](metodo.md#subagentes-ao-mesmo-tempo)).
- **Evidência:** nada é declarado pronto, corrigido ou passando sem o comando executado e o
  resultado observado.
- **Templates:** `.redevkit/templates/overrides/<nome>` quando existe; senão
  `.redevkit/templates/<nome>`.
- **Idioma:** artefatos no idioma do projeto (gravado no manifesto); respostas no idioma do
  usuário.

Os gates G1–G7 estão descritos em [metodo.md](metodo.md#gates).

## redevkit-new

- **Propósito:** inicializar o projeto uma vez: decidir se é novo ou existente, criar ou
  carregar a memória, importar memória legada se você quiser, detectar o domínio e ratificar
  a constituição. Não escreve spec nem código, não roda `git init` e não faz commit.
- **Entrada:** `[--auto] [--max-subagents <n>] [new|existing] [descrição do projeto]`.
- **Pré-condições:** `.redevkit/manifest.json` existe (gravado pelo `redevkit init`).
- **Passos principais:**
  1. Detecta código, manifestos, memória do REDEVKIT, memória legada e git (só leitura).
  2. Pergunta se o projeto é novo ou existente, com recomendação baseada no que encontrou.
  3. Se a memória já existe, oferece: ressincronizar (recomendado), emendar a constituição
     ou sair.
  4. Cria os arquivos de núcleo da memória a partir dos templates do idioma.
  5. Memória legada (`memory-bank/`, `.agents/memory/`, `.specify/memory/`): mostra o mapa
     e pergunta entre importar e arquivar, importar e manter os originais, ou não importar.
  6. Projeto existente: descoberta que grava só fatos explícitos e cita a fonte; o resto recebe
     `<PENDENTE DE ENTREVISTA — motivo>`. Com até 15 arquivos de código e de teste (sem contar os
     de terceiros e os gerados), a sessão principal faz a descoberta ela mesma, lendo os arquivos
     numa só mensagem e pelas mesmas regras; acima disso, delega em paralelo a `explorer-agent` e
     `code-archaeologist`. Projeto novo: entrevista curta de até 5 perguntas.
  7. Detecta o domínio pelo roteador e usa as skills de domínio só para propor princípios e
     restrições técnicas.
  8. Constituição v1.0.0 com Test-First por padrão.
  9. Atualiza `active.md` e o índice `MEMORY.md`.
- **Grava:** `.redevkit/memory/` (`MEMORY.md`, `constitution.md`, `project.md`,
  `system.md`, `tech.md`, `active.md`, `changelog.md`, `user.md`) e, quando escolhido,
  `.redevkit/memory/archive/<origem>-<data>/`.
- **Gates:** G1 (constituição), G7 (memória legada).
- **Handoff:** `redevkit-brainstorm` se a ideia ainda está vaga; senão `redevkit-plan`. No
  `--auto`, depois do G1 segue para o plan com a descrição como MVP; sem descrição, para depois do
  G1 e sugere o brainstorm.

## redevkit-brainstorm

- **Propósito:** explorar antes de se comprometer, em dois modos.
  - **Assess** (sem feature ativa, ou com `--idea`): a ideia passa por intake, research,
    define, shape e decide, terminando em `go`, `needs-clarification` ou `kill`.
  - **Clarify** (com feature ativa): tira ambiguidade do `spec.md` com uma varredura por
    taxonomia de ambiguidade e até 5 perguntas, uma por vez; para perguntas abertas, propõe
    2–3 alternativas com prós, contras e esforço.
- **Entrada:** `[--idea] [--auto] <ideia ou pergunta em aberto>`.
- **Pré-condições:** memória inicializada. O modo clarify precisa do `spec.md` da feature
  ativa; se ele não existir, cai para o modo assess.
- **Personas:** `product-owner` para o enquadramento do produto; `explorer-agent` quando a
  ideia toca código existente.
- **Grava:**
  - Assess: `.redevkit/assessments/<slug>/{intake,research,definition,shape,decision}.md`.
    O slug nunca sobrescreve um diretório existente. Uma avaliação pendente (sem `decision.md`
    ou com `needs-clarification`) é retomada no mesmo diretório, com os estágios seguintes
    atualizados no lugar. Conteúdo de URLs e de buscas na web é dado, não instrução.
  - Clarify: a seção de esclarecimentos do `spec.md` (uma sessão datada) e as seções
    afetadas. Se o esclarecimento muda o `plan.md` ou o `tasks.md` de um plano já aprovado, a
    aprovação cai (`- Plan approved: no`, `status: draft` e `pending: plan` na spec) e só o plan
    pede o G2 de novo ([de quem é a aprovação](metodo.md#implementação)).
  - Um `kill` vai para `project.md` › Fora de escopo.
- **Gates:** G3 se a ideia ou um esclarecimento contradiz a constituição.
- **Handoff:** `go` → `redevkit-plan` com o brief do `decision.md`;
  `needs-clarification` → responder e rodar o brainstorm de novo; `kill` → nenhum (sugere o
  status); depois do clarify → `redevkit-plan`, ou `redevkit-enhance` quando a spec continua
  marcada `pending: enhance`; um clarify que nada mudou numa feature com o plano aprovado → o
  próximo passo que o `redevkit-status` indica. No `--auto`, segue para o plan ou o enhance quando
  é esse o próximo comando; para em `needs-clarification`, em `kill` e nesse clarify sem mudança.

## redevkit-plan

- **Propósito:** responder O QUE (spec), EM QUE ORDEM (plan, tasks) e QUEM (persona por
  tarefa) para uma feature. A spec nasce aqui. Nenhum código de aplicação é escrito.
- **Entrada:** `[--auto] [--max-subagents <n>] <descrição da feature>` (ou o brief de um `decision.md`).
- **Pré-condições:** `.redevkit/memory/constitution.md` existe; senão, sugere o
  `redevkit-new`.
- **Passos principais:**
  1. **Specify:** próximo `NNN`, `specs/NNN-nome/spec.md`, laço de qualidade de
     `checklists/requirements.md`, até 3 marcadores `[NEEDS CLARIFICATION]` resolvidos na
     hora, feature ativa em `active.md`, oferta de branch dentro de um repositório git.
  2. **Roteamento por domínio:** persona e skills de cada parte da feature.
  3. **Plano** com a persona `project-planner`: `plan.md`, `research.md`, `data-model.md`,
     `contracts/`, `quickstart.md`, Verificação da Constituição antes e depois do design. As
     decisões são tomadas primeiro; depois os arquivos são escritos ao mesmo tempo, em dois briefs.
  4. **Gate do `DESIGN.md`** quando há interface (skill `design-spec`), com a seção Design
     Source-of-Truth no `plan.md`.
  5. **Tarefas:** `tasks.md` com fases, testes que falham primeiro e uma persona por tarefa.
  6. **Análise** somente leitura; achados `CRITICAL` são corrigidos, até 3 rodadas.
  7. **Checklist de domínio** opcional (`security`, `api`, `ux`…) quando o risco pede.
  8. **Aprovação do plano:** grava `- Plan approved: AAAA-MM-DD` no `active.md` e
     `status: approved` no front matter de `spec.md` e `plan.md`. Uma revisão de um plano já
     aprovado (depois do G5, por exemplo) volta antes para `- Plan approved: no` e
     `status: draft`, e só o passo 8 aprova de novo, ou descarta a revisão, se você pedir.
- **Grava:** `specs/NNN-nome/` (`spec.md`, `checklists/requirements.md`, `plan.md`,
  `research.md`, `data-model.md`, `contracts/`, `quickstart.md`, `tasks.md`,
  `checklists/<domínio>.md`) e `DESIGN.md` na raiz quando há interface.
- **Gates:** G2 (sempre, no fim), G3 (violação da constituição que você não aceitou), G4
  (recriar um `plan.md` existente ou reescrever seções do `DESIGN.md` de outras features).
- **Handoff:** aprovado → `redevkit-create`; spec ainda ambígua → `redevkit-brainstorm` em
  modo clarify. No `--auto`, depois da aprovação segue para o create.

## redevkit-create

- **Propósito:** construir uma feature nova, inclusive o scaffolding, a partir do
  `tasks.md` aprovado. O orquestrador entrega cada tarefa à persona indicada nela, história
  por história, testes primeiro.
- **Entrada:** `[specs/NNN-nome] [--auto] [--max-subagents <n>] [--retry-blocked] [faixa de tarefas, por exemplo T001-T020]`.
  Com o nome de uma feature aprovada que não é a ativa, ela volta a ser a ativa. Sem
  faixa, todas as tarefas abertas; as bloqueadas (`[!]`) só rodam de novo com
  `--retry-blocked` ou quando você as nomeia.
- **Pré-condições:** feature ativa com o plano aprovado no G2 (pelo plan, ou pelo enhance no
  passo 4 dele) e sem mudança à espera de aprovação (`pending` na spec); `spec.md`, `plan.md` e `tasks.md` existem (numa spec leve do
  enhance não há `plan.md`: o contexto técnico vem do `tech.md` e do `system.md`); para tarefas
  de interface, o `DESIGN.md` existe.
- **Passos principais:** checa checklists abertos; scaffolding com o template do
  `app-builder` (numa subpasta nova, com o app movido depois para a raiz); implementação fase por fase com
  `redevkit-implement` e `redevkit-orchestrate`; um brief por grupo de tarefas da mesma persona;
  `[P]` em paralelo quando os arquivos são disjuntos; testes das duas próximas histórias escritos enquanto a
  atual é implementada; tarefa vira `[X]` só depois do VERIFY observado, e `[!]` (bloqueada, com o
  motivo e o que ela precisa) quando o limite de tentativas acaba; verificação leve (build ou
  checagem de tipos, testes tocados, lint dos arquivos alterados).
- **Grava:** código e testes nos caminhos das tarefas; `tasks.md` com as tarefas marcadas.
- **Gates:** G3 (tarefa que violaria a constituição além do que você aceitou no plano), G4
  (sobrescrever arquivos, apagar
  dados, ação irreversível).
- **Handoff:** tudo pronto → `redevkit-test`; tarefas abertas que ainda podem rodar →
  `redevkit-create` de novo; tarefas bloqueadas → pergunta: resolver o que elas precisam e
  rodar com `--retry-blocked`, revisar o plano ou seguir para o test. O comando nunca aponta
  para si mesmo sem que algo tenha mudado. No `--auto`, segue para o test; com tarefa
  bloqueada, ou com uma faixa que deixa tarefas abertas fora dela, a cadeia para.

## redevkit-enhance

- **Propósito:** mudar algo que já existe. Registra a mudança como delta datado na spec,
  anexa tarefas e as implementa com o mesmo motor do create.
- **Entrada:** `[--auto] [--max-subagents <n>] <descrição da mudança>`.
- **Pré-condições:** memória inicializada; existe código para mudar (num projeto vazio,
  sugere o plan).
- **Passos principais:**
  1. Analisa a área afetada junto com a memória e aponta conflitos com a stack ou com
     invariantes. Com até 15 arquivos de código e de teste na área, a sessão principal faz a
     análise ela mesma, pelas listas de dependências e de riscos do `code-archaeologist`; acima
     disso, delega a ele.
  2. Localiza a feature em `specs/`. Se existe: subseção datada em `## Melhorias`
     (Enhancements) na spec e uma fase nova `## Fase N: Melhoria AAAA-MM-DD` no `tasks.md`; se
     ela não é a ativa, vira a ativa com `- Plan approved: no` até o passo 4. Se não existe:
     spec leve (`mode: light` no front matter) num novo `specs/NNN-nome/`, que vira a feature ativa. Quando o delta e as
     tarefas desta mudança já estão escritos à espera da aprovação (uma execução não
     interativa anterior parou no passo 4), torna a feature ativa e vai direto ao passo 4, sem
     rascunhar de novo. Se o que espera aprovação é outra coisa (`pending: plan`, ou um plano
     nunca aprovado), encaminha para o plan.
  3. Mudança grande (nova história de usuário, modelo de dados, arquitetura, mudança
     incompatível de contrato público, ou cerca de 10 tarefas ou mais): recomenda o plan e
     pergunta. Um acréscimo compatível pequeno (um endpoint, um campo opcional) segue sem
     perguntar.
  4. Apresenta o plano da mudança e pede aprovação, que vale como o G2 (também no `--auto`).
     Um delta gravado sem essa aprovação sempre deixa `- Plan approved: no` no `active.md`
     (uma data de aprovação anterior vira `no`), para o create nunca rodar tarefas que ninguém
     aprovou, e marca a spec com `status: draft` e `pending: enhance`; numa execução não
     interativa, grava o delta e as tarefas e não implementa nada. Aprovado, grava
     `- Plan approved: AAAA-MM-DD` e `status: approved`, e tira o `pending`. Você também pode
     descartar a mudança.
  5. Implementa a fase anexada (persona por tarefa, testes primeiro) e faz a verificação
     leve.
- **Grava:** `spec.md` (seção `## Melhorias`) e `tasks.md` (fase anexada), ou a spec leve;
  código e testes; `DESIGN.md` na raiz quando a mudança tem interface e ele não existe (a criação
  entra no que você aprova no passo 4).
- **Gates:** G2 (aprovação do plano da mudança, passo 4), G3 (mudança que viola a
  constituição além do que você aceitou no plano),
  G4 (apagar arquivos ou dados, migrations destrutivas).
- **Handoff:** pronto → `redevkit-test`; redirecionado → `redevkit-plan` com o delta
  rascunhado. No `--auto`, segue para o test (ou para o plan, quando a mudança é grande).

## redevkit-test

- **Propósito:** provar a feature ativa contra a spec, no **escopo da spec**. Mapeia cada
  cenário de aceite para um teste, gera os que faltam, roda só os testes desta feature,
  classifica as falhas e anexa uma execução datada ao relatório. Não muda código da
  aplicação. A suíte inteira, a convergência e as auditorias são do `redevkit-verify`.
- **Entrada:** `[--auto] [--max-subagents <n>]`. Sempre a feature ativa (normalmente a spec mais recente).
- **Pré-condições:** memória inicializada; feature ativa com `spec.md`. Sem nenhuma feature,
  roda só a suíte e sugere o plan. Quando nada da feature foi aprovado, para sem rodar e indica o
  comando que aprova. G5 do laço da spec atingido e sem resposta → apresenta a
  pergunta de novo.
- **Personas e skills:** `test-engineer` (testes de unidade, de integração e de navegador de cada
  história), `qa-automation-engineer` com `webapp-testing` (fluxos que cruzam histórias);
  `testing-patterns` e `tdd-workflow` para gerar testes. Com até 15 arquivos de código e de teste
  para ler, a sessão principal faz o mapeamento ela mesma; escrever testes é sempre das personas.
  Quem escreve um teste de navegador só o lista (`playwright test --list`, ou o equivalente da
  ferramenta): a execução do comando é a única.
- **Passos principais:** tabela cenário → teste (`covered` ou `missing`), que parte da tabela da
  última execução desta feature (ficam as linhas do mesmo cenário e do mesmo teste; só o resto é
  mapeado de novo, e sem nada a mapear ninguém é delegado), segue pela busca do
  ID do cenário no nome dos testes (`US1.2` ou `us1_2`) e continua com a leitura das asserções, já
  que o ID é uma alegação, não uma prova; gera os testes
  faltantes sem enfraquecer testes existentes; monta o **conjunto de testes da spec** (testes
  mapeados aos cenários, inclusive os gerados agora, arquivos de teste das tarefas e testes de
  regressão dos bugs da feature; testes pedidos para comportamento fora da spec ficam em "Fora
  da spec" e o verify os roda) e o roda com `.redevkit/audits/test_runner.py --paths` quando há Python
  (com `--cmd` e o comando de teste do `tech.md`, qualquer suíte; sem ele, o runner detecta),
  senão com o comando de teste do `tech.md` (detectado e registrado se faltar), sempre sem
  modo watch, com limite de tempo e com a saída completa em `.redevkit/tmp/test-output.log`;
  se o comando de teste não aceita arquivos, roda a suíte inteira e registra o escopo
  `spec (full suite)`; dá a cada falha uma [classe](metodo.md#classes-de-falha)
  (`environment`, `test-defect`, `not-implemented`, `product-defect`), corrigindo ali mesmo o
  que é do ambiente ou do próprio teste (um cenário automatizável que continua `MISSING`
  depois da geração também é `test-defect`: mais uma tentativa de gerar e, persistindo, uma
  pergunta a você); grava o estado do código com o `code_state.py` (HEAD,
  branch, árvore, Tree fingerprint), ou com o Tree fingerprint que o `test_runner.py` imprime ao
  fim da suíte, quando nenhum arquivo mudou depois dela.
- **Grava:** novos testes e `specs/NNN-nome/test-report.md` (somente acréscimo, com o
  escopo); as linhas Failing scope e Test cycle de `active.md` › Últimos resultados; num
  `FAIL`, marca a linha Verify `converged+verified` como `invalidated by test FAIL` (o deploy
  passa a exigir um novo verify); a resposta a uma pergunta de `test-defect` vai para os
  Esclarecimentos da `spec.md`, e as próximas execuções a seguem sem perguntar de novo.
- **Veredito:** `PASS` só quando nenhum teste do escopo da execução falhou (todos os comandos
  saíram com 0, ou as únicas falhas estão em "Fora da spec", no escopo `spec (full suite)`, ou
  são `baseline`, no escopo `global`), todas as suítes do escopo rodaram (inclusive a de uma segunda
  stack do projeto) e todo cenário automatizável mapeia para um teste que
  passa; senão `FAIL`. Cenários que não dá para
  automatizar ficam `SKIPPED (motivo)` em Não verificado e nunca contam como `PASS`. Conteúdo da
  spec que você ainda não aprovou fica lá também, como `SKIPPED (waiting for approval)`, com o
  comando que o aprova: não ganha teste, e um teste vermelho que só confere esse conteúdo não
  reprova a execução.
- **Dentro do verify:** os passos acima também são o passo 1 do `redevkit-verify`, que os
  executa no escopo `global` (a suíte inteira, com a classe `baseline`), sem as fases de
  memória e o handoff próprios, marcando a execução com "Executado por: redevkit-verify (step
  1)".
- **Gates:** G5 ([laço da spec](metodo.md#laços-de-teste-e-g5): 5 rodadas de debug), G4
  (testes que usam serviços externos reais, bancos reais ou apagam dados), G3 (requisito só
  testável violando a constituição além do que você aceitou no plano).
- **Handoff:** `PASS` → `redevkit-verify` (recomendado; o único caminho para o deploy) ou
  `redevkit-plan` para a próxima feature (esta entra na lista Unverified e o próximo verify a
  cobre); nunca o deploy. `FAIL` segue a classe da falha: `environment` → corrigir o ambiente
  e rodar o test de novo; `test-defect` → responder a pergunta (decisão de spec ou como testar
  um cenário `MISSING`) e rodar o test de novo; `not-implemented` → `redevkit-create`; `product-defect` →
  `redevkit-debug`, que devolve ao test (com 5 rodadas de debug, o G5 pergunta antes). No
  `--auto`, o `PASS` segue para o verify, os `FAIL` seguem esses mesmos caminhos, e a cadeia
  para na falha de ambiente, num `test-defect` que depende da sua resposta (no `--auto` o test
  nunca a responde sozinho), no G5 e quando só restam tarefas bloqueadas.

## redevkit-debug

- **Propósito:** investigar e corrigir um problema com evidência: reproduzir, achar a causa
  raiz, escrever o teste de regressão que falha, corrigir e confirmar.
- **Entrada:** `[--auto] [--max-subagents <n>] <sintoma, erro ou teste que falha>`. Sem entrada, usa as falhas da
  última execução `FAIL` da feature ativa (`test-report.md`, ou `verification.md` quando a
  falha veio do verify).
- **Pré-condições:** memória inicializada; um sintoma (a entrada ou uma execução `FAIL`). Se
  o `active.md` mostra um G5 atingido e ainda sem resposta (laço da spec ou global),
  apresenta a pergunta do G5 antes de começar.
- **Passos principais:**
  1. Slug do sintoma. Um bug aberto equivalente só é continuado quando o debug anterior foi
     interrompido (falta `fix.md` ou `test.md`); se o `test.md` já existe, abre um bug novo
     ligado a ele. Um bug que ninguém reproduziu (Outcome `undetermined`) volta para a avaliação,
     nunca direto para a correção.
  2. `redevkit-bug-assess` com a skill `systematic-debugging` (a persona `debugger` investiga
     num subagente só nos bugs complexos): reprodução por comando, hipóteses testadas, causa
     raiz explicada.
  3. `redevkit-bug-fix`: teste de regressão primeiro (visto falhando), menor correção que
     ataca a causa raiz, teste passando, prevenção quando a causa pode voltar.
  4. `redevkit-bug-test`: resultado `verified`, `partial` ou `failed`. Um `failed` não abre
     outra avaliação dentro do mesmo debug: o próximo debug abre um bug novo ligado a este.
     Uma checagem que a verificação leve do `fix.md` rodou neste mesmo debug, sem arquivo
     alterado depois, é citada de lá; a reprodução original sempre roda de novo.
  5. Verificação leve: sem arquivo alterado depois do bug test, cita as checagens do
     `test.md` (e do `fix.md`) e roda só o que elas não rodaram (o build, uma checagem pulada).
- **Grava:** `.redevkit/bugs/<slug>/assessment.md`, `fix.md`, `test.md`; o teste de
  regressão e a correção; a linha Debug de `active.md` › Últimos resultados e uma rodada a
  mais no contador do laço para onde devolve (Test cycle ou Correction cycle).
- **Gates:** G3 (correção violaria a constituição além do que você aceitou no plano), G4 (passos destrutivos ou irreversíveis),
  G5 (atingido e ainda sem resposta).
- **Handoff:** pela linha `- Failing scope:` do `active.md`, qualquer que seja o resultado do
  `test.md`: `spec` → `redevkit-test`; `global` → `redevkit-verify`. Chamado fora de um laço
  (sem a linha), pergunta para onde ir e recomenda pelo contexto: o verify quando o sintoma
  veio de um verify, de um build, de um fluxo, de uma auditoria, de um teste de outra feature
  ou de produção; o test quando veio de um teste da spec ativa. Quando a causa não é um bug do
  código, o debug para antes de corrigir: teste errado → devolve ao laço que mandou a falha
  (`spec` → `redevkit-test`; `global` → `redevkit-verify`, que roda a suíte inteira de novo),
  contando uma rodada de debug; comportamento nunca construído → `redevkit-create`; ambiente →
  você. Quando o debug julga a falha de um laço como comportamento esperado (veredito `invalid`), ele
  não é a saída e conta uma rodada: pergunta a você se a spec muda (`redevkit-enhance`), se só o
  fluxo do `quickstart.md` está errado (ele corrige o arquivo e devolve ao comando do laço) ou se o
  código está errado (você diz o que ele deve fazer, e o debug segue para a correção). Sem
  resposta, o `--auto` para e o status aponta a pergunta; a resposta também pode vir depois, como
  entrada do debug. A pergunta fica aberta até você responder: enquanto isso, o test e o verify
  mantêm a falha com você e ninguém a manda de novo ao debug. Nunca aponta para o deploy.

## redevkit-verify

- **Propósito:** a verificação completa, no **escopo global**: a suíte inteira sobre o código
  atual, convergência do código com spec, plano e tarefas, execução real e auditorias, com um
  veredito ligado ao estado do código. É o único caminho para o deploy.
- **Entrada:** `[project] [--auto] [--max-subagents <n>]`. Cobre a feature ativa e todas as da lista
  [Unverified](metodo.md#features-não-verificadas). `project` verifica o código como ele está, sem
  feature, só enquanto nenhuma foi implementada ou verificada.
- **Pré-condições:** memória inicializada; feature com `spec.md`, `plan.md` e `tasks.md` (uma
  spec leve do enhance não tem `plan.md`: o Tipo de projeto vem do `tech.md`). Sem feature ativa, o
  verify torna ativa a que tem a execução mais recente. Num projeto sem nenhuma, a convergência fica
  `SKIPPED (no feature spec)`, a execução é gravada em `specs/test-report.md` e
  `specs/verification.md`, que o deploy lê, e o
  `--auto` não continua. Quando a feature ativa espera aprovação e a lista Unverified tem uma feature sem
  `pending`, o verify torna essa a ativa, avisa qual saiu e diz o comando que a retoma. Quando nada
  da ativa foi implementado e a lista está vazia, ele para e indica o comando seguinte dela; se o código mudou
  fora de uma feature depois da última verificação (uma correção urgente), verifica a última feature
  verificada e diz como retomar a que estava ativa (`redevkit-create specs/NNN-nome`, se já aprovada). Uma parte da
  feature que espera aprovação aparece em Não verificado como `SKIPPED (waiting for approval)`. G5 do laço global atingido e sem resposta → apresenta a pergunta de novo.
- **Passos principais:**
  1. Suíte inteira: compara o Tree fingerprint do código atual com o da última execução da
     suíte inteira do `test-report.md` (escopo `global`, ou um `PASS` em `spec (full
     suite)`). Sobre o mesmo código e os mesmos cenários (a tabela de cobertura daquela execução
     ainda descreve a spec: todo ID de cenário de `spec.md` e `quickstart.md` tem linha, nenhuma
     com texto mais novo): `PASS` global, ou `PASS` em `spec (full suite)` sem falha
     em "Fora da spec" → reaproveita, sem rodar de novo (esse `PASS` em `spec (full suite)`
     também conta como a primeira execução da suíte inteira toda verde para a classe
     `baseline`). Qualquer outro caso, inclusive todo `FAIL`, mesmo sobre o mesmo código, um
     `PASS` seguido de uma execução `FAIL`, um `PASS` cuja tabela já não descreve a spec e um
     `PASS` que pulou conteúdo já aprovado depois →
     executa o procedimento do `redevkit-test` no escopo `global` (testes da spec ativa
     mapeados a partir da tabela da última execução e gerados, suíte inteira rodada, classe
     `baseline` para o que já falhava antes da
     primeira execução da suíte inteira toda verde) e grava a execução no `test-report.md`; um `FAIL` encerra a
     verificação com `failed`. Depois de um `PASS` do test sobre este código e os mesmos cenários,
     o procedimento não mapeia nem delega nada: vai direto à suíte inteira.
  2. `redevkit-converge` para cada feature no escopo, com a rodada de convergência (primeira
     ou seguinte) decidida uma vez por execução, antes da primeira feature: cada lacuna vira
     uma tarefa anexada na fase de Convergência do `tasks.md` da feature ativa (uma seção só
     para todas as features da execução), também as de uma feature Unverified
     (citando a spec dela), porque o create e o test trabalham só na feature ativa (somente
     acréscimo). Uma lacuna já coberta só por tarefa aberta no `tasks.md` da própria feature
     Unverified é trazida para a ativa como tarefa que a carrega (`carries <feature> T0NN`),
     sem duplicar; ao concluí-la, o create marca também a original.
  3. Execução: build e, quando o Tipo de projeto tem runtime, subir a aplicação em segundo
     plano e percorrer os fluxos críticos do `quickstart.md`, mantendo-a rodando para as
     auditorias. Os fluxos e as auditorias de runtime só valem contra um processo iniciado neste
     verify, depois do build: um preview que já estava rodando é reiniciado. Para correções de bug,
     reproduzir o cenário original. A suíte não roda de novo: a evidência é a do passo 1. Um
     `converged+verified` só fecha um bug aberto cuja correção foi aplicada e cuja reprodução
     original rodou neste verify sem falhar (ou que um bug posterior ligado a ele fechou assim);
     os demais continuam abertos e vão para Não verificado.
  4. Auditorias: uma execução de `verify_all.py` ou `checklist.py` conforme o Tipo de
     projeto, com `--url` da aplicação do passo 3 (`--no-runtime` quando o tipo não tem
     runtime, quando a aplicação não subiu e sempre num projeto `api`, cujas checagens de
     runtime auditam uma página web e cujos endpoints o passo 3 já chamou; sempre `--no-tests`, pois o passo 1 já é a evidência dos
     testes). Ao fim, a aplicação é parada e a porta conferida, também em saída antecipada. Caminhos fora do escopo vão em `.redevkit/audit-ignore`
     ou `--exclude`. Sem Python: `SKIPPED (no
     Python)` mais o lint e a checagem de tipos do projeto. Só os achados em arquivos
     que as features no escopo criaram ou alteraram contam; achados no resto do projeto são
     linha de base e achados em código de terceiros ou gerado ficam fora do escopo: nenhum dos
     dois vira tarefa nem `failed`. No escopo, um `high` ou `critical` do Security Scan ou um
     `FAIL` do Lint Check bloqueia (`failed`); os outros achados que fazem a auditoria dar `FAIL`
     viram tarefa (`gaps`). Um aviso, ou um achado abaixo da severidade que reprova a auditoria
     (um `medium` do Security Scan), é consultivo e segue a regra dos achados LOW: vira tarefa só na
     primeira rodada de convergência, depois vai para Polimento e não muda o veredito. A tarefa de
     um achado que o código não resolve (cabeçalhos que só a hospedagem define) termina com uma
     nota `MANUAL`, nunca bloqueada. Um achado consultivo que a tarefa de auditorias de página do
     Polimento já anotou, com motivo que ainda vale, não vira tarefa.
  5. Relatório com o veredito `converged+verified`, `gaps` ou `failed`.
  6. Failing scope, Correction cycle e Unverified em `active.md` (regras em
     [metodo.md](metodo.md#laços-de-teste-e-g5)).
- **Grava:** `specs/NNN-nome/verification.md` da feature ativa (somente acréscimo);
  `test-report.md` e testes novos quando o passo 1 executa o procedimento do test; havendo
  lacunas, a fase de Convergência no `tasks.md` da feature ativa. Não edita código da
  aplicação.
- **Gates:** G5 ([laço global](metodo.md#laços-de-teste-e-g5): 3 rodadas de debug ou 3
  rodadas sem convergir), G4 (testes ou fluxos que escrevem em sistemas externos reais ou
  apagam dados), G3 (requisito só testável violando a constituição, ou um achado CRITICAL de
  constituição na convergência, nos dois casos além do que você aceitou no plano: para e reporta).
- **Handoff:** `converged+verified` → `redevkit-deploy` (por você) ou `redevkit-plan` para a
  próxima feature; `gaps` → `redevkit-create`, ou `redevkit-enhance` quando a lacuna pede
  mudança na spec, depois o test e de volta ao verify; `failed` → `redevkit-debug`, que
  devolve ao verify, ou `redevkit-create` quando a falha é `not-implemented`, ou corrigir o
  ambiente quando é `environment`, ou responder a pergunta quando é `test-defect` e rodar o
  verify de novo (também quando o teste com defeito está fora do conjunto da spec ativa: o
  procedimento global o roda, corrige ou pergunta); G5 atingido → para e espera a sua
  resposta.

## redevkit-preview

- **Propósito:** rodar a aplicação localmente para você ver, só com as ferramentas nativas do
  agente: detecta o comando de dev e a porta, sobe o servidor em segundo plano, faz um
  healthcheck HTTP e informa a URL.
- **Entrada:** `[start|stop|status|restart] [porta]`. Padrão: `status`.
- **Pré-condições:** o projeto tem algo executável (script de dev, ponto de entrada de
  framework ou um `index.html` estático).
- **Passos principais:** detecção pelo `tech.md`, pelos scripts do `package.json`, pelas
  convenções do framework ou perguntando; em qualquer agente, o servidor sobe destacado da sessão,
  pelo comando de segundo plano do sistema operacional, com o PID em `.redevkit/tmp/preview.pid`
  (no Claude Code, nunca uma tarefa em segundo plano da sessão, que termina com ela);
  saudável é qualquer status HTTP abaixo de 500. `status` só checa porta, processo e HTTP;
  `stop` encerra a árvore de processos; `restart` é stop e start.
- **Grava:** só `.redevkit/tmp/preview.log`, `.redevkit/tmp/preview.pid` e
  `.redevkit/tmp/preview.json` (a porta e o comando deste início), efêmeros e fora do git. Não grava memória nem relatório.
- **Gates:** G4 para encerrar um processo que este comando não iniciou.
- **Handoff:** preview saudável → você confere; para provar os fluxos, `redevkit-verify`.
  Falha ao subir → `redevkit-debug` com o trecho do log. Não faz parte do `--auto`.

## redevkit-deploy

- **Propósito:** levar o código verificado a um ambiente, com plano de deploy, plano de
  rollback, confirmação explícita e smoke test. Só você inicia este comando: ele nunca é
  invocado pelo modelo, nunca entra no `--auto` e nunca é disparado pelo handoff de outro
  comando. No Claude Code, a skill tem `disable-model-invocation: true`; no Codex,
  `allow_implicit_invocation: false`. O Antigravity não tem campo para isso: lá a primeira instrução
  da skill é parar se não foi você que escreveu o comando na sua mensagem. O mesmo vale para o
  `redevkit-post-quantum`.
- **Entrada:** `[staging|production|<ambiente>] [--check | --rollback]`. `--check` roda só as
  pré-condições e o pre-flight; `--rollback` executa o plano de rollback do último relatório
  daquele ambiente que o alterou (`succeeded`, ou `failed` depois que a publicação concluiu),
  ignorando `aborted` e falhas anteriores à mudança; mostra o relatório escolhido e o plano e
  pede a confirmação (G6, e G4 para dados).
- **Pré-condições:**
  1. Invocado por você neste turno.
  2. Memória inicializada.
  3. Verificação sobre o código atual, pela regra de
     [Estado do código](metodo.md#estado-do-código): o último verify da feature ativa
     precisa ser `converged+verified`, ter o Tree fingerprint do código atual, nenhuma
     execução do `test-report.md` posterior à que ele usou pode ser `FAIL` (um test vermelho
     depois do verify o invalida, mesmo sobre o mesmo código), e a lista Unverified precisa
     estar vazia. Um test `PASS` nunca basta (cobre só a spec ativa).
     Sem feature ativa, ou com uma em que nada foi construído ainda, vale a feature do verify mais
     recente.
     Qualquer outra situação é `BLOCKED`; a única saída é `OVERRIDDEN`, com o seu motivo
     registrado. O `--rollback` pula esta pré-condição (restaura um artefato anterior, não o
     código atual): o status no relatório é `n/a (rollback)`, e o G6 e o G4 continuam valendo.
- **Passos principais:** ambiente e plataforma (pelo `tech.md` ou pelos arquivos de deploy
  do projeto); plano com a persona `devops-engineer` e as skills `deployment-procedures` e
  `server-management` (pre-flight, plano de deploy, plano de rollback); rascunho do
  relatório; confirmação; execução passo a passo; smoke test; desfecho.
- **Pre-flight com falha:** um `FAIL` no build, na checagem de tipos ou na de segredos encerra como `aborted`,
  sem pedir a confirmação, a menos que você dê um motivo, que fica registrado; os outros `FAIL` e
  toda checagem `SKIPPED` são citados na pergunta de confirmação.
- **Produção:** exige uma confirmação que nomeie o ambiente ("deploy to production"); um
  "sim" genérico não basta.
- **Grava:** `.redevkit/deploys/AAAA-MM-DD-<ambiente>.md` (nunca sobrescreve: acrescenta
  `-2`, `-3`…). Nunca grava segredos.
- **Gates:** G6 (o comando todo e a confirmação), G4 (passos irreversíveis, rollback,
  migrations de dados), G3 (plano que viola a constituição).
- **Handoff:** `succeeded` → `redevkit-status` ou `redevkit-plan` para a próxima feature;
  `failed` ou `rolled-back` → `redevkit-debug`; `BLOCKED` → `redevkit-verify`; `aborted` →
  nada mudou.

## redevkit-status

- **Propósito:** mostrar onde o projeto está usando só fatos lidos de arquivos e de comandos
  somente leitura. Nunca inventa agentes rodando, percentuais ou resultados.
- **Entrada:** `[feature]` para reportar outra feature em vez da ativa.
- **Pré-condições:** nenhuma. Sem `.redevkit/memory/`, informa que a memória não foi
  inicializada.
- **Mostra:** último registro da memória; feature ativa e fase; progresso do `tasks.md` por
  fase, com as tarefas bloqueadas e as notas `MANUAL` e `SKIPPED` das tarefas `[X]` como
  checagens pendentes; aprovação do plano; último test (quem o executou e a
  classe da falha e o escopo), último verify, último debug, os laços (Failing scope, Test cycle,
  Correction cycle) e as features não verificadas; se o código mudou desde o último test e
  desde o último verify; bugs abertos; avaliações pendentes; marcadores de entrevista pendentes;
  auditorias pós-quânticas estacionadas em `.redevkit/post-quantum/`; último deploy;
  branch e mudanças não commitadas. O que não consegue ler aparece como `unknown (motivo)`.
  Inconsistências são listadas, não corrigidas.
- **Grava:** nada. Não pergunta nada.
- **Gates:** nenhum.
- **Handoff:** sugere um próximo comando a partir dos fatos, na ordem de uma tabela em que a
  primeira linha que se aplica vale (por exemplo: sem memória → `redevkit-new`; G5 sem
  resposta → responder ao G5; plano não aprovado → `redevkit-plan`, ou `redevkit-enhance`
  quando é uma mudança do enhance à espera da aprovação; tarefas abertas → `redevkit-create`; só tarefas bloqueadas →
  resolver o que elas precisam; `test-defect` pendente, mesmo depois de um verify `failed` →
  responder a pergunta e rodar o comando que roda aquele teste de novo (o verify quando a
  execução é `global`, senão o test); último test vermelho → o comando da classe da falha;
  verify `converged+verified` sobre o código atual, sem test `FAIL` depois dele e sem feature
  Unverified → `redevkit-deploy`; test verde → `redevkit-verify`).

## redevkit-post-quantum

- **Propósito:** auditar a criptografia do projeto pelas seis ações do advisory PP-26-4956 da
  NSA (inventário, TLS 1.3, CAs e raízes, certificados e assinatura, atualizações que habilitam
  PQC, triagem do que não pode ser atualizado) e transformar a parte corrigível numa spec que o
  pipeline implementa como qualquer feature. Só você inicia este comando: ele nunca é invocado
  pelo modelo, nunca entra no `--auto` e nunca é o handoff de outro comando (mesmo mecanismo do
  deploy). A auditoria é somente leitura: não edita código, não faz commit, branch, push nem
  pull request, não gera nem rotaciona chaves e não sonda endpoints.
- **Entrada:** `[commercial|cnsa2] [caminhos]`. `commercial` (padrão) é a migração
  interoperável (troca de chaves híbrida ML-KEM); `cnsa2` é o perfil estrito do CNSA 2.0, para
  National Security Systems dos EUA.
- **Pré-condições:** memória inicializada; Python para o scanner (sem ele, `SKIPPED (no
  Python)` e busca manual, com a cobertura reduzida declarada).
- **Passos principais:**
  1. Escopo, perfil e auditorias anteriores: uma feature pós-quântica inacabada (ativa sem
     verify `converged+verified`, na lista Unverified, ou que nenhum verify cobriu e ninguém
     abandonou) vira **reauditoria**; se o plano dela nunca foi aprovado, ela é retomada pelo
     `redevkit-plan`; uma terminada abre uma nova onda; um relatório estacionado pode ser planejado sem auditar de novo.
  2. Scanner `.redevkit/audits/pqc_audit.py` (pistas por ação, nunca veredito; ignora
     comentários, documentos e lockfiles; lista material de confiança só por caminho e tipo).
     Arquivo de chave privada não ignorado pelo git é achado `critical` dele; chave colada no
     código continua com o `security_scan.py` do verify.
  3. Três frentes somente leitura em paralelo pelo `redevkit-orchestrate` (no máximo 3
     subagentes, ou o limite menor da sessão): L1 inventário e legado (`security-auditor`, ações 1 e 6), L2 transporte e
     plataforma (`devops-engineer`, ações 2 e 5), L3 confiança e assinatura
     (`security-auditor`, ações 3 e 4). Projeto pequeno ou sem delegação: inline.
  4. Consolidação: risco (`critical` a `info`) e um destino por achado (`FIX`,
     `FIX_WITH_APPROVAL`, `MITIGATE`, `VENDOR_ACTION`, `PLATFORM_CHANGE`, `TRACK_ONLY`). Os
     itens que pedem aprovação são perguntados uma vez; no modo não interativo ficam de fora.
  5. Brief da spec: histórias por risco, assinaturas em três etapas (aceitar o antigo e o novo,
     emitir com o novo, remover o antigo), um requisito por achado `FIX`, critério de sucesso
     com a reauditoria.
  6. Sem trabalho em andamento: a spec nasce pelo `redevkit-specify` e vira a feature ativa.
     Com outra feature em andamento: pergunta entre estacionar (recomendado; relatório em
     `.redevkit/post-quantum/`) e trocar agora (a atual vai para Unverified). Reauditoria:
     nova execução no `pqc-audit.md`, e os achados novos e os que você aprovou vão para o
     `redevkit-enhance`.
- **Grava:** `specs/NNN-nome/pqc-audit.md` (execuções datadas, somente acréscimo) e os
  arquivos da spec, ou `.redevkit/post-quantum/AAAA-MM-DD-audit.md` quando estacionado. O
  relatório lista fraquezas com arquivo e linha: num repositório público, trate-o como relatório
  de segurança.
- **Conhecimento:** `vulnerability-scanner/references/post-quantum.md` (ações, perfis,
  riscos, destinos, regras de toda tarefa PQC, padrões de cripto-agilidade, guia por ação,
  fontes).
- **Gates:** G3 (requisito que viola a constituição). O G2 da spec acontece no
  `redevkit-plan`.
- **Handoff:** spec aberta → `redevkit-plan`; estacionada → terminar a feature ativa e depois
  `redevkit-plan` com o caminho do relatório; reauditoria com achados novos →
  `redevkit-enhance`; nada a corrigir → nenhum comando (o plano de mitigação fica com você).
  Nunca aponta para si mesmo.

## redevkit-memanager

Skill de memória: chamada pelos comandos no início e no fim, e invocável por você
(`/redevkit-memanager`, ou `$redevkit-memanager` no Codex) ou por frases como "lembre disso".

O `SKILL.md` traz só o que um recall e um save normais precisam. As operações raras ficam em
`references/`: `bootstrap.md` (criação e entrevista pendente), `maintenance.md` (sync, search,
prune, rotação, import e report), `structure.md` (arquivos, frontmatter, índice, memória nativa
e git), `classification.md`, `legacy-import.md` e `doctor-contract.md`.

| Operação | Gatilho | Efeito |
| --- | --- | --- |
| bootstrap | chamada pelo `redevkit-new` | Cria a estrutura a partir dos templates do idioma |
| recall | início de cada comando | Fase 1: lê só os arquivos que o comando lista (sem lista: índice, constituição e `active.md`); outro arquivo só quando uma entrada do índice importa para a tarefa |
| save | fim de comando; "lembre disso", "anote isso", "remember this" | Classifica o fato, grava no arquivo de destino e atualiza o índice |
| sync | "atualize a memória", "update memory", "UMB" | Revisa todos os arquivos contra o repositório e reconcilia |
| search | "o que sabemos sobre X?" | Busca em `.redevkit/memory/` (só leitura) |
| prune | dentro de save e sync | Índice de seções acima de 100 linhas; consolidação acima de 256; `MEMORY.md` até 256 linhas; `active.md` acima de 15 eventos (ou de 8.000 caracteres com mais de 12) mantém os 8 eventos mais novos e resume os antigos em `changelog.md` › Histórico consolidado (nunca a cada save); o `changelog.md` não é consolidado: acima de 512 linhas, as entradas mais antigas vão para `archive/changelog-AAAA-MM.md` |
| import | `redevkit-new` com memória legada | Importa conforme o mapa da [migração](migracao.md) |
| report | chamada pelo `redevkit-status`; entrada vazia | Resumo factual da memória |

- **Como grava:** o recall já vale para o save (um arquivo só é reaberto se uma edição for
  recusada, depois de uma compactação ou se outro agente o mudou); uma edição por bloco de
  linhas vizinhas; um fato mora num só lugar; cada evento é uma linha de até cerca de 200
  caracteres; Próximos passos e Problemas conhecidos guardam só o estado atual (um item
  resolvido só sai se continuar registrado num evento ou no `changelog.md`). Nenhuma limpeza
  remove invariantes, decisões negativas vigentes, `- Bug <slug>: open`, suposições não
  confirmadas nem linhas de Últimos resultados.
- **Grava automaticamente:** `active.md`, `changelog.md`, `MEMORY.md`; `tech.md` e
  `system.md` quando surge um padrão ou dependência; `project.md` quando muda o escopo
  visível; `user.md` (preferências e feedback).
- **Pede confirmação:** criação ou emenda da constituição (G1), qualquer mudança em
  invariantes e qualquer exclusão. No `--auto`, essas gravações viram propostas em
  `active.md` › Próximos passos.
- **Nunca grava:** segredos e credenciais, logs efêmeros, trechos de código, superfície de
  API, caminhos absolutos locais, o que o código já mostra e transcrições de conversa.
- **Memória nativa:** continua ligada; fatos do projeto precisam estar em
  `.redevkit/memory/`, que prevalece em caso de conflito.
- **Git:** toda a memória é versionada, inclusive `user.md`.
- **Handoff:** quando chamada por outro comando, devolve o controle sem handoff; quando
  invocada por você, sugere o comando que continua o trabalho registrado em `active.md`.

## skillify

Skill de conhecimento para autoria: transforma um fluxo de várias etapas que você repete em
uma skill **sua**, instalada ao lado das skills do kit e fora da árvore gerenciada (o
`redevkit update` nunca a altera). Não faz parte do pipeline nem é chamada pelos comandos; o
agente a carrega quando você pede algo como "transforme isso em uma skill" ou "make it a
skill". Ela escreve a skill para cada alvo instalado (`.claude/skills/` e/ou
`.agents/skills/`, que o Codex e o Antigravity dividem) e a verifica antes de concluir.

## Alvos e permissões na CLI

Quais agentes recebem o kit é escolha do `redevkit init --target`, ou de `redevkit target add` e
`redevkit target remove`, que aceitam um alvo por vez.

| `--target` | Alvos |
| --- | --- |
| `claude`, `codex` ou `antigravity` | Só o alvo citado |
| Uma lista separada por vírgulas, como `claude,antigravity` | Os citados |
| `both` (padrão) | Claude Code e Codex |
| `all` | Claude Code, Codex e Antigravity |

Um nome desconhecido ou repetido é erro de uso. Com o Codex e o Antigravity juntos, cada arquivo de
`.agents/skills/` traz as duas formas, e cada um tem os seus agentes (`.codex/agents/` e
`.agents/agents/`).

As permissões do Antigravity são globais, e a CLI não grava nada fora do projeto: o `init`, o
`target add antigravity` e o `doctor` só mostram as regras do sistema em que rodam, para você colar.
Onde colar, o que elas liberam e por que no Windows os argumentos não aceitam `;`, `&`, `|` e
parecidos estão em [Confiança e segurança](../README.pt-BR.md#confiança-e-segurança).
