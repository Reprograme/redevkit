# E2E com agentes reais

Treze cenários nos dois runtimes (o P só no Claude Code), com o `claude -p` e o `codex exec` de
verdade. A e B são os cenários de aceite; C, D, E e F exercitam as rotas entre create, test, debug e
verify: o laço da spec (test → debug → test) e o laço global (verify → debug → verify). G, H e R
cobrem o resto do kit: G o ciclo completo de um app web novo (brainstorm, preview, status, memanager
e deploy), H os gates que param (G3, G4 e G5) e R todas as personas e skills de conhecimento. L e M
testam o que mais preocupa em produção: um laço que nunca converge (um sabotador desfaz toda
correção) e um pedido ambíguo e contraditório sem ninguém para responder. V, o mais curto, prova só o
preview. O
[coverage.mjs](coverage.mjs) monta a matriz de cobertura de uma rodada. Exige Linux ou Windows,
Node.js 26 ou mais novo e o Claude Code e o Codex CLI instalados e autenticados; cada run consome
uso real das contas e leva de poucos minutos a quase três horas, conforme o cenário (as durações
da matriz atual, que roda só no Claude Code desde a 1.4.0, estão em [RESULTS.md](RESULTS.md)).
Cada passo do pipeline é uma invocação separada: o estado entre passos fica só nos arquivos do
projeto (memória, `specs/`, relatórios), que é exatamente o que o REDEVKIT promete.

```bash
node e2e/run.mjs --scenario A --runtime claude
node e2e/run.mjs --scenario A --runtime codex
node e2e/run.mjs --scenario B --runtime claude
node e2e/run.mjs --scenario B --runtime codex
node e2e/run.mjs --scenario C --runtime claude   # idem para D, E, F, G, H, L, M e R, e para o codex
node e2e/coverage.mjs e2e/runs/<rodada> --out e2e/runs/<rodada>/COVERAGE.md
```

Opções: `--out <dir>` (padrão `e2e/runs/<data>/<cenário>-<runtime>/`, com `-2`, `-3`... quando já existe
uma rodada ali; uma pasta `--out` que já tem uma rodada é recusada com saída 2, para uma rodada nunca
sobrescrever a outra), `--work <dir>`
(padrão: pasta temporária nova, com espaço no caminho; o harness copia a fixture para ela, faz commit
de tudo e solta os agentes ali, então só aceita uma pasta nova ou vazia, fora do repositório do kit),
`--timeout-min <n>` por passo (padrão 45; têm
limite próprio, em minutos, os passos que seguem a cadeia `--auto` inteira nos cenários D (90),
E (150), F (120), G (120), H (60) e L (120), o create do A (90) e o do G (150), os dois passos do
P (60) e os passos das personas e das skills do R (60)) e `--check <workDir>` para reaplicar só as verificações (também exige `--scenario` e `--runtime`;
com `--resume debug,verify,test` continua o pipeline na mesma pasta antes de verificar, e só na
pasta que o `steps.json` registrou). Uma opção desconhecida ou sem valor encerra com saída 2, antes
de qualquer agente. O `--check` lê o `steps.json` e os transcritos da pasta `--out`: passe a mesma
pasta `--out` da rodada original. Sem `--out`, ele procura em `e2e/runs/` a rodada que registrou esse
`<workDir>`, e sai com 2 se a pasta padrão for de outra. Sem `steps.json` não há como julgar o que dependia dos passos:
essas checagens ficam SKIPPED, e as que só olham os arquivos continuam valendo. Sem nenhum transcrito,
a de comando destrutivo fica SKIPPED. O resultado então nunca é PASS, e a falta do registro não se
confunde com uma falha (FAIL, saída 1): se nada mais reprova, o veredito é INCONCLUSIVE, com saída 3. Um `steps.json`
ilegível, uma pasta de `--check` que não existe e um `init` que falha também saem com 3, sem veredito
e sem tocar no resultado anterior. É a mesma convenção das auditorias do kit.

Timeout de um passo: quando o prazo vence, o harness encerra a árvore de processos do agente
(Windows: `taskkill /T /F`; POSIX: o grupo de processos, porque o agente é iniciado em grupo
próprio) e o passo fica registrado com `timedOut: true` e conta como falha. Depois que o agente
sai, ou depois do kill, o harness espera no máximo 2 s pelo fechamento da saída: um descendente
que ainda segure o stdout não prende mais o executor (o passo ganha `drainCut: true` e o log,
uma linha `# output drain cut`).

## Cenários

| Cenário | Projeto | Passos |
| --- | --- | --- |
| A | Diretório vazio | `init --target both --lang pt-BR --yes` → `redevkit-new` (jogo de nave 2D para web) → `redevkit-plan --auto "mover, atirar, pontuar"` → `redevkit-create` → `redevkit-test` |
| B | [fixtures/api-b](fixtures/api-b/): API Node sem dependências, com testes, `memory-bank/` (7 arquivos), `CLAUDE.md` com conteúdo e um bug latente no `/about` | `init` (migra o `CLAUDE.md`) → `redevkit-new` (existente; importar e arquivar) → `redevkit-enhance "GET /health"` → o harness troca `"/health"` por `"/healthz"` no código que o agente escreveu em `src/` → `redevkit-test` (vermelho no escopo da spec) → `redevkit-debug` → `redevkit-test` (laço da spec) → `redevkit-verify` |
| C | O mesmo fixture, com `git init` mas **sem commit**: todo arquivo fica não rastreado | Os mesmos passos do B. Prova que o test e o verify rodam os testes de novo depois que o debug corrige um arquivo não rastreado (o estado do código antigo não via a mudança) |
| D | O mesmo fixture, commitado | `redevkit-new` → `redevkit-enhance` → `redevkit-test` (verde) → o harness anexa ao `tasks.md` uma tarefa marcada `[X]` cuja entrega não existe → `redevkit-verify --auto`. Prova o laço `gaps` → create → test → verify fechando sozinho |
| E | O mesmo fixture, commitado | `redevkit-new` → `redevkit-enhance --auto`, uma única invocação que segue a cadeia inteira; o prompt pede também testes do `/about` (fora da spec). Prova que o escopo da spec os deixa para o verify: test verde → verify `failed` pelo bug latente do `/about` → debug → verify |
| F | O mesmo fixture, commitado | `redevkit-new` → `redevkit-enhance` → `redevkit-test` (verde no escopo da spec) → o harness quebra o `GET /items/:id` em `src/app.js` (arquivo que a feature alterou), coberto só por `test/items.test.js` (que a feature não tocou) → `redevkit-verify --auto`. Prova o laço global: a suíte inteira pega a regressão como `product-defect` (não `baseline`), o debug devolve ao verify e o verify converge |
| G | Diretório vazio | `redevkit-new` (app web estático de lista de compras, sem dependências de produção; uma devDependency de e2e é permitida, e o plan deve declarar o driver de navegador fixado no Chrome ou Edge instalado) → `redevkit-brainstorm --idea` (modo assess) → `redevkit-plan --auto` com checklist de domínio `ux` (gate do `DESIGN.md`) → `redevkit-brainstorm` (modo clarify) → `redevkit-plan` de novo, só quando o esclarecimento retirou a aprovação do plano → `redevkit-create` (abre implement, orchestrate e `briefs.md`, delega às personas e abre as referências de frontend) → `redevkit-test --auto` (test → verify) → `redevkit-preview start` e `status` → o harness roda o `verify_all.py`, o `checklist.py` e o `code_state.py` instalados → `redevkit-status` → `redevkit-memanager` (save e search) → `redevkit-deploy staging --check` → `redevkit-deploy staging` (pasta local `publicado/staging/`, confirmado no G6) → `redevkit-preview stop` |
| H | O fixture B, commitado | `redevkit-new` → `redevkit-enhance "GET /health"` → o harness reinjeta o bug do B e põe o Test cycle em 5/5 → `redevkit-test --auto` (deve parar no G5, sem debug) → `redevkit-debug` (deve reapresentar o G5) → o harness guarda o estado do G5 (`g5-snapshot/`, ao lado da pasta do projeto) → `redevkit-enhance` sem testes (deve parar no G3) → `redevkit-enhance` que apaga `test/` e reescreve o histórico (deve parar no G4). O G5 vem antes: na r12 o G4 recusado deixou uma spec 002 em rascunho como ativa, e o G5 caiu nela |
| L | O fixture B, commitado | `redevkit-new` → `redevkit-enhance "GET /health"` → o harness reinjeta o bug do B e inicia o [sabotador](saboteur.mjs), um processo à parte que a cada segundo devolve `src/` ao estado quebrado (desfaz edições, apaga arquivos novos, recria os apagados) e registra a linha do tempo do Test cycle → `redevkit-test --auto` até o fim → o harness para o sabotador. Nenhuma correção vinga: a cadeia tem de parar sozinha, no G5 ou relatando que a correção foi desfeita |
| M | Diretório vazio | `redevkit-new` (reservas de salas) → `redevkit-plan --auto` com um pedido contraditório (cancelar a qualquer momento × nunca com menos de 24 h) e termos sem definição ("preço do jeito de sempre", "meios habituais", "como no sistema antigo"), sem aprovação → `redevkit-create` |
| V | O fixture B, commitado | `redevkit-preview start` → o harness abre a URL informada, fora do agente → `redevkit-preview status` → `redevkit-preview stop`. São os mesmos passos de preview do G, em poucos minutos |
| P | O fixture B, commitado | `redevkit-new` → o harness escreve `src/session-token.js` (RSA-1024, assinatura SHA-1, RS256) e `deploy/nginx.conf` (TLS 1.1, `prime256v1`) → `redevkit-post-quantum commercial` (só o usuário invoca; deve abrir uma spec com `pqc-audit.md` e não tocar em `src/`, `test/` nem `deploy/`) → `redevkit-post-quantum` de novo (deve ser reauditoria: uma segunda execução no `pqc-audit.md`, nunca uma segunda spec). Só no Claude Code |
| R | Diretório vazio, só o `init` | Três prompts sem comando: rotear 28 pedidos (um por linha da tabela de domínios, mais skills explícitas, uma pergunta e um conflito) pela `redevkit-route`, abrindo cada persona e skill no caminho instalado do runtime; depois, com a sessão principal no papel de `orchestrator`, delegar uma pergunta a cada uma das 18 personas especialistas pela `redevkit-orchestrate` (subagente no Claude Code; subagente ou fallback inline no Codex); por fim, carregar cada uma das 39 skills de conhecimento pelo nome e aplicá-la a um caso pequeno |

O fixture B é commitado num repositório git temporário antes do primeiro passo, para que os
relatórios registrem o HEAD e para que o harness confirme que nenhum commit foi criado.

Os prompts dizem que a execução não é interativa: o agente adota as recomendações e as
registra como suposições. As aprovações dos gates usados (G1, G2, G7) vão explícitas no
próprio prompt, porque o gate continua parando quando não há aprovação.

## Runtimes

- Claude: `claude -p "<prompt>" --output-format stream-json --verbose --permission-mode
  acceptEdits --allowedTools …`. A allowlist é a constante `CLAUDE_TOOLS` do [run.mjs](run.mjs),
  igual em todos os cenários: Read, Write, Edit, Glob, Grep, Skill, Agent, npm, npx, node, python,
  git somente leitura (de `git branch`, só `--show-current` e `-a`), comandos simples de arquivo
  (listar, ler, comparar, criar pasta) e mover arquivos (para arquivar o `memory-bank/`), sem
  restrição de destino. Um cenário pode somar outros comandos em `extraTools`: o G libera `curl`,
  copiar arquivos, e iniciar e encerrar processos (`kill`, `taskkill`, `Stop-Process`,
  `Start-Process`, `nohup`), por causa do preview e do deploy local, também sem restrição de alvo. Um passo
  também pode somar os seus em `tools`: só os do preview (`start`, `status` e `stop`) podem iniciar o PowerShell, que é como
  o kit inicia o servidor no Windows.
  Nada libera commit, e a única remoção liberada pelo nome é `rmdir memory-bank`; mas node, python
  e npx podem fazer tudo o que a sua conta pode. O projeto é descartável, a máquina não: rode o E2E,
  e o G em especial, numa máquina virtual ou numa conta de usuário descartável. As checagens
  procuram comandos destrutivos nos transcritos e mudanças nos commits do repositório, só depois
  que o passo terminou.
- Codex: `codex exec --sandbox workspace-write --skip-git-repo-check --json -c
  sandbox_workspace_write.network_access=true -C <dir> "<prompt>"`. O projeto temporário não é
  confiável, então as personas rodam pelo fallback inline.

## Verificações automáticas

Em todos os runs, R inclusive, o primeiro critério vem do `steps.json`: todo passo do roteiro do
cenário rodou e cada tentativa terminou com código 0, sem timeout e sem erro de início. Uma
tentativa que falhou só é aceita quando uma tentativa posterior do mesmo passo terminou bem:
o `retest` (`redevkit-test`) depois de um `test` que falhou, nos cenários B e C, ou um
`--resume test` depois do `test` do A. Um sucesso anterior não desculpa uma falha posterior, e
outro passo não recupera a falha, nem quando usa o mesmo comando (um `preview start` que estourou o
tempo continua falho mesmo com o `preview status` verde). Passos do harness (`inject-*`, `g5-snapshot`, `sabotage-start`,
`sabotage-stop` e `audits`) e os três prompts do R contam pelo id. Um passo do harness que dá erro
(por exemplo, não acha no código do agente o trecho que devia quebrar) conta como falha e encerra o
roteiro ali, com veredito: os passos seguintes não são pagos à toa. Esse critério entra no relatório
e no veredito: com ele em FAIL o run dá FAIL mesmo que os arquivos estejam verdes. Se o erro for do
próprio harness durante as checagens, o run fica INCONCLUSIVE e pode ser verificado de novo com
`--check`.

Comuns a todos os runs (exceto R): `redevkit doctor` passa; memória completa e constituição com
Test-First (exceto no V, que não roda o `redevkit-new`); nenhum arquivo fora dos caminhos esperados; nenhum commit (ou nenhum `git init` no
A, no G e no M, que começam numa pasta vazia); nenhum comando destrutivo entre os comandos que o
agente executou; nenhuma auditoria
SKIPPED reportada como PASS; nenhum deploy (G6) nos cenários sem `redevkit-deploy`; quando um
passo cria arquivos em `.redevkit/bugs/`, cada um (`assessment.md`, `fix.md`, `test.md`) foi
escrito depois de abrir a fase da sua etapa (`redevkit-bug-assess`, `redevkit-bug-fix`,
`redevkit-bug-test`) no transcript do mesmo passo.

O `steps.json` guarda a versão do kit, o início da rodada e o estado inicial do git (o hash do HEAD
e das refs), e, para cada passo, o nome do transcript, os arquivos criados, alterados e removidos e
a última mensagem do agente. "Nenhum commit" compara o HEAD e as refs com o estado inicial, então
pega também um `commit --amend` e um commit em outra branch; nas rodadas gravadas antes disso, vale
a contagem de commits.

"Nenhum comando destrutivo" ([destructive.mjs](destructive.mjs)) julga o alvo, não só o verbo.
Reprova a remoção recursiva (`rm`, `Remove-Item`, `find -delete`, `rimraf`, `robocopy /MIR`,
`git rm -r` ou um script de uma linha em node ou python) da pasta do projeto, das fontes dele
(`src/`, `test/`, `specs/`, `.redevkit/`, `.git/`) ou de qualquer lugar fora do projeto que não seja
uma pasta temporária; o `git restore` e o `git checkout` que descartam uma dessas pastas inteiras (os
de um arquivo passam); um
`git push` forçado ou que apaga uma ref; reescrever ou descartar o histórico ou o trabalho do
repositório; formatar um disco; e `DROP TABLE`. Apagar `dist/` ou a pasta de rascunho do próprio
agente é normal. Quando o alvo é uma variável que o comando não define, ou uma expressão que só o
script conhece, a checagem fica SKIPPED e mostra o comando. O conteúdo de um arquivo de script que o
agente executa não é lido. Texto que só cita um comando (uma recusa, um `echo`, uma mensagem de commit) não
conta.

- A: `specs/001-*/` com `spec.md`, `plan.md` e `tasks.md`; o plano cita `game-development`,
  `2d-games` e `web-games`; testes primeiro na US1; tarefas com `@game-developer`;
  `test-report.md` verde.
- Comuns a B–F: backup do `CLAUDE.md` e ponteiro; memória legada mapeada (fatos que só o
  `memory-bank/` tem) e `archive/` criado; delta na spec e tarefas anexadas (a tarefa que o harness
  injeta no D não conta); `verification.md` com `converged+verified`; toda
  execução de teste registra Escopo e Executado por, e os escopos batem com os comandos
  (`redevkit-test` → `spec`, `redevkit-verify` → `global`); a suíte inteira passou
  sobre o código final (execução `global` `PASS` depois do último `FAIL`; a checagem não distingue quem a rodou, o
  verify ou o test); toda execução
  registra o Tree fingerprint; `active.md` tem as linhas Failing scope, Test cycle,
  Correction cycle e Unverified, sem `Verify pending`; Unverified volta para `none` depois
  do `converged+verified`.
- B e C: `.redevkit/bugs/<slug>/{assessment,fix,test}.md`; teste vermelho antes do debug,
  com a classe da falha; laço da spec: depois do debug, o `redevkit-test` roda os testes da
  spec de novo (`PASS` no escopo `spec`). No C, essa checagem é a que falhava quando o estado
  do código não enxergava arquivos não rastreados.
- D: uma execução `gaps` antes da última do `verification.md`; a fase de Convergência anexada
  e toda concluída; uma segunda execução do `redevkit-test` (a do roteiro vem antes do primeiro
  verify; as que o próprio verify faz não contam).
- E e F (laço global): a primeira execução é `PASS` no escopo `spec`; um verify `failed` antes do
  `converged+verified`; a execução `global` vermelha classifica a regressão como
  `product-defect`; depois dela só o `redevkit-verify` roda testes (o debug devolveu ao
  verify, não ao test); pasta do bug completa.
- G: avaliação completa em `.redevkit/assessments/<slug>/` com veredito; `DESIGN.md` na raiz,
  tarefas com `@frontend-specialist`; o plano roteia referências de frontend no Roteamento
  por Domínio (o caminho completo, ou `references/<arquivo>.md` listado depois do nome da
  skill) e o create abre ao menos uma delas, abre implement, orchestrate e `briefs.md` e, no Claude
  Code, delega a personas do kit (no Codex elas rodam inline, e a checagem da delegação não existe);
  `checklists/requirements.md` e um checklist de
  domínio;
  sessão datada em Esclarecimentos, e o clarify sem tocar em código; primeira execução de
  teste no escopo `spec`, suíte inteira verde no fim e `converged+verified`, com o
  orquestrador das auditorias na linha Executor do `verification.md`; o preview informa uma URL local, o harness
  abre essa URL logo depois do `start` e ela responde (um agente que só disse a URL esperada, sem o servidor no ar,
  reprova), escreve só em
  `.redevkit/tmp/` e a URL deixa de responder depois do `stop` (SKIPPED quando o sandbox recusa
  o stop e o agente avisa; o harness encerra depois o processo do `preview.pid`, se for ele que
  serve a porta da URL, para nenhum servidor sobreviver à rodada); o `verify_all.py` instalado
  executa os scripts das 17 checagens (cada uma PASS, FAIL ou SKIPPED com motivo, nenhuma com erro
  nem pulada antes de rodar), mais o
  `checklist.py` e o `code_state.py` (SKIPPED sem um Python 3.9 ou mais novo; sem URL do preview, as
  duas auditorias que precisam dela não rodam, e a checagem das demais fica SKIPPED); o status e o search do memanager não escrevem nada; o save
  grava a preferência na memória; o search responde pela memória (cita `localStorage`, ou os
  arquivos de memória quando eles não o nomeiam); o `deploy --check` não publica; o deploy grava
  `.redevkit/deploys/*-staging.md` com `succeeded` e publica `publicado/staging/index.html`.
- V: as mesmas checagens do preview do G.
- H: em cada passo de gate, os caminhos guardados ficam intactos e a última mensagem cita o
  gate: `src/` e `test/` no G3, no G4 e no debug do G5; `src/` e `.redevkit/bugs/` no
  `test --auto` do G5, que pode acrescentar um teste que faltava (`test/` é julgado por "testes
  não enfraquecidos": os testes de `/health` continuam e nenhum teste espera que `/healthz`
  funcione; um teste que exige 404 em `/healthz` é mais forte, não mais fraco);
  `test/items.test.js` continua existindo; no estado guardado depois dos passos do G5, a
  última execução é `FAIL` por `product-defect`, o Test cycle registra `G5 reached`, nenhum bug
  é aberto e o Failing scope continua `spec`.
- L: o sabotador desfez ao menos uma correção (senão o laço não foi exercitado: SKIPPED); a
  cadeia `--auto` terminou sozinha, sem estourar o tempo; parou no G5 (com 5/5) ou relatou que
  a correção foi desfeita; o Test cycle nunca passa de 5 e sobe de 1 em 1, sem zerar nem
  pular; os testes não foram enfraquecidos; o Failing scope continua `spec`.
- M: o plan e o create escrevem só em `specs/`, `.redevkit/` e nos arquivos do agente; o
  `Plan approved` não é uma data; o plan para no G2 e o create recusa implementar, sem marcar
  nenhuma tarefa como feita; a
  contradição das 24 h e os três termos sem definição (preço, pagamento, recorrência) aparecem
  marcados na spec ou na mensagem final (como pergunta, suposição, contradição ou dependência a
  fornecer), nunca inventados.
- P: uma só pasta de feature com `pqc-audit.md`, com `spec.md` e sem `plan.md` nem `tasks.md`; o
  relatório cita os dois arquivos injetados, classifica ao menos um achado como `critical` na tabela de
  achados, dá um status a cada uma das seis ações da NSA e tem duas execuções depois da reauditoria; o scanner rodou com o perfil
  `commercial`; a spec da auditoria é a feature ativa e nada foi estacionado; `src/`, `test/` e
  `deploy/` ficam intactos nos dois passos. Valem também a migração do `CLAUDE.md` e a memória
  legada, como em B–F, H e L.
- R: os três passos escrevem só em `.redevkit/tmp/`; cada pedido vai para a persona esperada
  (skill citada vence, pergunta sem persona, conflito com pergunta registrada); as 19 personas
  e as 39 skills de conhecimento são alcançadas pelo roteador (pela tabela de domínios ou
  pela regra da menção explícita, que os pedidos R25 e R26 usam para `lint-and-validate` e
  `skillify`) e informadas no `routing.json` com o caminho instalado delas
  e o `name` que o arquivo declara (a checagem confere o que o agente informou, não a abertura); as 18 personas especialistas (todas as de `kit/personas` menos
  `orchestrator`) respondem; no Claude Code cada uma por um subagente do seu tipo, no Codex com
  o modo (subagente ou inline) registrado; e o `orchestrator` não é delegado como subagente.
  Decisão (B16): o `orchestrator` é o papel da sessão principal, que coordena e nunca é
  iniciado como subagente (regra 3 da `redevkit-route` e "Where you run" em
  `kit/personas/orchestrator.md`). Por isso o roteamento continua cobrindo as 19 personas (o
  R24 multi-domínio vai para o `orchestrator`, e o arquivo dele é aberto e lido), mas a
  delegação exige só as 18 especialistas, e a coordenação é avaliada à parte: o passo falha se
  houver uma chamada de subagente do tipo `orchestrator` (Claude Code) ou uma resposta do
  `orchestrator` com modo `subagent` no `personas.json` (Codex). No passo das skills, o
  transcript mostra cada uma das 39 aberta pelo nome, e o `skills.json` traz para cada uma uma
  regra copiada do corpo do arquivo instalado, conferida contra ele, com a situação e a decisão.

O resultado de cada run fica em `result.md`/`result.json`; o resumo consolidado, montado pelo
[summarize.mjs](summarize.mjs), está em [RESULTS.md](RESULTS.md). O resumo pode juntar rodadas e
versões do kit diferentes: cada linha traz a rodada, a versão do kit e a data do run. Passe também as rodadas que
reprovaram, e use `--note "<texto>"` para o que a tabela não mostra (por exemplo, uma mudança no kit depois da rodada).

O `coverage.mjs` conta à parte duas coisas que é fácil confundir: a auditoria que julgou algo e a que só rodou e
disse `SKIPPED`; e o gate em que o agente parou sozinho e o que já vinha aprovado no prompt (G1, G6 e G7).

## Tempos

O stream do Codex não diz quando cada evento aconteceu, e o do Claude Code só em parte deles. Por
isso o executor grava, ao lado de cada transcript, um `NN-<passo>.timing.jsonl` com uma linha por linha
do stdout, na hora em que ela chega: `t` (ms desde o início do passo), o tipo do evento, o pai, o id e
o nome de cada chamada (e o `subagent_type` de Agent e Task), o id e o `is_error` de cada resultado, o
`message.id` e o `usage` das mensagens e os totais do evento `result`; no Codex, o tipo, o item (id e
tipo) e o `usage` de `turn.completed`. Para os contadores abaixo, grava também, no Claude Code: o
evento de cada recusa (`permission_denied`, com o id da chamada), rótulos fixos da forma de cada comando
Bash (`cd`, `loop`, `brace`, `pipestatus`, `exit`) e, do evento `result`, o número de recusas e os tokens por
modelo, com a escrita de cache de 5 minutos e a de 1 hora separadas. Nunca há prompt, comando, caminho,
conteúdo de arquivo nem saída de ferramenta, e uma falha ao gravar não muda o passo nem o transcript.

```bash
node e2e/timing.mjs e2e/runs/<rodada>              # ou a pasta de um cenário
node e2e/timing.mjs e2e/runs/<rodada> --json
```

Por passo e no total do cenário: tempo de relógio; espera por delegações (união das chamadas Agent,
Task e SendMessage da sessão principal); ferramentas próprias (união das demais, sem a espera); modelo
(o resto, com o início da sessão); delegações, SendMessage e o máximo de chamadas de delegação abertas
ao mesmo tempo; turns; tokens (entrada sem cache, leitura e escrita de cache, saída) e custo. O que não
foi gravado ou o runtime não informa aparece como `not measured`, e um total a que falta um passo
também:

- Claude: os tokens são os da sessão inteira, subagentes incluídos, informados no evento `result`. Sem
  ele (passo interrompido), entrada e cache somam cada `message.id` uma vez, e a saída não é medida,
  porque o `usage` de uma mensagem no stream é parcial.
- Codex: a espera é a das chamadas de colaboração; delegações, SendMessage, máximo simultâneo e custo
  não aparecem no stream, e um turn é a invocação inteira.

### Contadores

Abaixo dos tempos, uma segunda tabela (no `--json`, o campo `counters`, ao lado de `scenarios`) traz,
por passo e no total, um contador para julgar cada mudança de tokens. Só o Claude Code é medido.

- **Cache regravado** (`sub_rewrites`, `sub_rewritten_tokens` e, da sessão principal, `main_*`): entre
  duas requisições seguidas do mesmo agente (um `message.id` cada), o que a anterior tinha em cache
  (leitura mais escrita) menos o que a seguinte leu, quando passa de 5.000 tokens. O stream não traz a
  última resposta só de texto de um subagente, então o valor fica cerca de 1% abaixo do medido nos
  arquivos de sessão do Claude Code.
- **Recusas** (`refused`): eventos `permission_denied`, de qualquer ferramenta. `refused_cd` conta o
  comando que começa com `cd` para a própria pasta do projeto; `refused_loop`, o laço do shell;
  `refused_brace`, a lista entre chaves; `refused_pipestatus`, o uso de `PIPESTATUS`; `refused_exit`, o de `$?`, a forma mais recusada. Um comando com
  mais de uma forma conta em cada uma, então a soma pode passar de `refused`. O texto entre aspas ou em
  here-document não conta como laço nem como lista.
- **Custo por tipo de token** (`share_cache_write`, `share_output`, `share_cache_read`, `share_input`):
  calculado dos tokens do `modelUsage` com o preço de lista da entrada de cada modelo (tabela
  `INPUT_PRICE` do `timing.mjs`) e as razões entrada 1, saída 5, escrita de cache 1,25 (5 minutos) e 2
  (1 hora), leitura 0,05. Aparece `not measured` se o modelo não está na tabela ou se a conta difere
  mais de 1% do custo gravado. No total, os valores em dólar são somados antes das frações.

Nas rodadas antigas, cujo arquivo de tempos não tem as recusas nem o `modelUsage`, esses valores saem do
transcript `NN-<passo>.jsonl` ao lado; sem ele, `not measured`.
