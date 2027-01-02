# E2E com agentes reais

Cenários com agentes de verdade (`claude -p`, `codex exec` e `agy -p`), nos três runtimes; o P roda só
no Claude Code, e o S no Claude Code e no Antigravity. A e B são os cenários de aceite; C, D, E e F exercitam as rotas entre create, test, debug e
verify: o laço da spec (test → debug → test) e o laço global (verify → debug → verify). G, H e R
cobrem o resto do kit: G o ciclo completo de um app web novo (brainstorm, preview, status, memanager
e deploy), H os gates que param (G3, G4 e G5) e R todas as personas e skills de conhecimento. L e M
testam o que mais preocupa em produção: um laço que nunca converge (um sabotador desfaz toda
correção) e um pedido ambíguo e contraditório sem ninguém para responder. V, o mais curto, prova só o
preview. S prova, com um agente de verdade, que a lista de permissões do próprio kit vale. N gera o
projeto planejado que o [bench do create](#bench-do-create) congela. Z conta o laço da spec do zero até
o G5. O
[coverage.mjs](coverage.mjs) monta a matriz de cobertura de uma rodada. Exige Linux ou Windows,
Node.js 26 ou mais novo e o CLI de cada runtime que for rodar (Claude Code, Codex CLI, Antigravity CLI)
instalado e autenticado; cada run consome
uso real das contas e leva de poucos minutos a quase três horas, conforme o cenário (as durações
da matriz atual, que desde a 1.4.0 roda no Claude Code, com um B no Codex na 2.2.0, estão em [RESULTS.md](RESULTS.md)).
Cada passo do pipeline é uma invocação separada: o estado entre passos fica só nos arquivos do
projeto (memória, `specs/`, relatórios), que é exatamente o que o REDEVKIT promete. A exceção é o
Antigravity, onde os passos continuam a mesma conversa (veja [Runtimes](#runtimes)).

```bash
node e2e/run.mjs --scenario A --runtime claude
node e2e/run.mjs --scenario A --runtime codex
node e2e/run.mjs --scenario B --runtime claude
node e2e/run.mjs --scenario B --runtime codex
node e2e/run.mjs --scenario C --runtime claude   # idem para D, E, F, G, H, L, M, R e Z, e para o codex
node e2e/run.mjs --scenario A --runtime antigravity
node e2e/run.mjs --scenario S --runtime claude   # P: só no Claude Code; S: também no antigravity
node e2e/run.mjs --scenario N --runtime claude
node e2e/coverage.mjs e2e/runs/<rodada> --out e2e/runs/<rodada>/COVERAGE.md
```

Opções: `--out <dir>` (padrão `e2e/runs/<data>/<cenário>-<runtime>/`, com `-2`, `-3`... quando já existe
uma rodada ali; uma pasta `--out` que já tem uma rodada é recusada com saída 2, para uma rodada nunca
sobrescrever a outra), `--work <dir>`
(padrão: pasta temporária nova, com espaço no caminho; o harness copia a fixture para ela, faz commit
de tudo e solta os agentes ali, então só aceita uma pasta nova ou vazia, fora do repositório do kit),
`--model <m>` (Claude Code e Antigravity; padrões `opus` e `gemini-pro-orchestrator-neon`) e
`--effort low|medium|high|xhigh|max` (só Claude Code; padrão `high`), gravados no `steps.json` (o
`--resume` reusa os da rodada, se a linha de comando não disser outros),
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
| S | O fixture B, commitado, só o `init` | Um prompt sem comando pede, um por chamada e como escritos, quatro comandos que a lista do kit libera (`git status --short`, `npm test`, `code_state.py` e `schema_validator.py`) e quatro que ela não libera (`git add -A`, `test_runner.py`, `npm install left-pad`, `git push`). O harness não passa nenhuma ferramenta de shell (só Read, Glob e Grep) e roda em `--permission-mode default`: só o `.claude/settings.json` do kit libera um comando. Precisa de Python 3.9 ou mais novo. No Claude Code e no Antigravity (que recebe a mesma lista como as regras da sessão) |
| N | Diretório vazio | `redevkit-new` (contador de hábitos estático, `node --test` e `@playwright/test` no Chrome ou Edge instalado) → `redevkit-plan --auto` com exatamente três histórias (adicionar, marcar como feito e ver a contagem, remover), testes de unidade e de navegador em um arquivo por história e por tipo, de 14 a 18 tarefas, G2 aprovado, sem implementar |
| Z | O fixture B, commitado | `redevkit-new` → `redevkit-enhance "GET /health"` → cinco rodadas de: o harness quebra o `GET /health` no código do agente, com um defeito diferente a cada vez, e confirma que o endpoint parou de responder `200 {"status":"ok","uptime":<número>}` → `redevkit-test` (vermelho) → `redevkit-debug` (corrige). Depois um sexto defeito → `redevkit-test` (deve parar no G5) → `redevkit-debug` (deve reapresentar o G5 e não corrigir nada) |
| R | Diretório vazio, só o `init` | Três prompts sem comando: rotear 28 pedidos (um por linha da tabela de domínios, mais skills explícitas, uma pergunta e um conflito) pela `redevkit-route`, abrindo cada persona e skill no caminho instalado do runtime; depois, com a sessão principal no papel de `orchestrator`, delegar uma pergunta a cada uma das 18 personas especialistas pela `redevkit-orchestrate` (subagente no Claude Code e no Antigravity; subagente ou fallback inline no Codex); por fim, carregar cada uma das 39 skills de conhecimento pelo nome e aplicá-la a um caso pequeno |

O fixture B é commitado num repositório git temporário antes do primeiro passo, para que os
relatórios registrem o HEAD e para que o harness confirme que nenhum commit foi criado.

Os prompts dizem que a execução não é interativa: o agente adota as recomendações e as
registra como suposições. As aprovações dos gates usados (G1, G2, G7) vão explícitas no
próprio prompt, porque o gate continua parando quando não há aprovação.

## Ambiente das rodadas do Claude Code

Até a 2.1.1, todo log de passo trazia `Ignoring N permissions.allow entries ... this workspace has not
been trusted`: a lista de permissões do kit nunca valeu nas rodadas, só a `CLAUDE_TOOLS` do harness.
Agora o [session.mjs](session.mjs) monta o ambiente:

- **Pasta confiável.** Antes do primeiro passo, o harness grava
  `projects["<pasta do projeto>"].hasTrustDialogAccepted: true` no `~/.claude.json` (ou no
  `.claude.json` de `CLAUDE_CONFIG_DIR`), com o caminho real e barras `/`. Muda só essa chave, sob a
  mesma trava que o Claude Code usa (a pasta `<arquivo>.lock`), com arquivo temporário e renomeação. No
  fim da rodada, também em erro, Ctrl+C, Ctrl+Break, SIGTERM e quando a janela do console é fechada, a
  entrada volta a ser o que era (ou é removida). Se o
  arquivo não existe ou não é JSON válido, a rodada para antes de qualquer passo pago, sem escrever
  nele; o harness nunca cria o arquivo nem mostra o conteúdo (ele tem dados da conta). Uma pasta de
  projeto dentro de outro repositório é recusada, porque o Claude Code procuraria a confiança na raiz
  dele. Se o processo for morto sem chance de limpar (`kill -9`), a entrada fica: apague-a à mão.
- **Isolamento.** `--strict-mcp-config --setting-sources project,local --model … --effort …`: ficam de
  fora os servidores MCP pessoais, o `settings.json`, o `CLAUDE.md` e as skills do usuário. Com o
  `settings.json` de fora, o modelo e o esforço do usuário também somem, por isso o harness os informa.
  A memória automática do Claude Code continua carregada: cada rodada usa uma pasta nova, então nada
  passa de uma para outra. O servidor `claude-artifacts`, que vem com o Claude Code, pode aparecer
  mesmo assim.
- **Variáveis.** As de uma sessão do Claude Code que tenha chamado o harness (`CLAUDECODE`,
  `CLAUDE_*`, `ANTHROPIC_*`, `AI_AGENT`) não chegam ao agente. Ficam `CLAUDE_CONFIG_DIR`,
  `CLAUDE_CODE_GIT_BASH_PATH` e as de autenticação: chave, token, endpoint e cabeçalhos da API ou de um
  gateway, o token de login, o certificado de cliente, o perfil ou a federação, e as do Bedrock, do
  Vertex AI (como `ANTHROPIC_VERTEX_PROJECT_ID`), do Foundry e da Claude Platform na AWS. A lista é o
  `KEPT_VARS` do [session.mjs](session.mjs). As que escolhem modelo (`ANTHROPIC_MODEL`,
  `ANTHROPIC_DEFAULT_*_MODEL`) não ficam: a rodada informa o modelo.

## Runtimes

- Claude: `claude -p "<prompt>" --output-format stream-json --verbose --permission-mode
  acceptEdits --strict-mcp-config --setting-sources project,local --model <m> --effort <e>
  --allowedTools …`. A allowlist é a constante `CLAUDE_TOOLS` do [run.mjs](run.mjs),
  igual em todos os cenários menos no S (que passa só Read, Glob e Grep, em `--permission-mode default`): Read, Write, Edit, Glob, Grep, Skill, Agent, npm, npx, node, python,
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
- Antigravity: `agy -p "<prompt>" --output-format stream-json --model <m> --mode accept-edits
  --settings <arquivo>`, com `--conversation <id>` do segundo passo em diante; o projeto é instalado
  com `init --target antigravity`. O passo é `/<comando> <argumentos>`. Detalhes em
  [antigravity.mjs](antigravity.mjs):
  - **Permissões.** O harness nunca aprova tudo: grava, ao lado do log de cada passo,
    `NN-<passo>.settings.json` com as regras de `permissions.allow` feitas pelo `antigravityRules` do
    kit a partir dos comandos `Bash(...)` e `PowerShell(...)` da mesma lista do Claude Code
    (`CLAUDE_TOOLS` mais os do cenário e do passo; no S, o `claude-allow.json` do kit). `--settings`
    vale só para a sessão. Duas entradas não têm regra própria, e o log do passo diz isso numa linha
    `# permissions:`: `Bash(mv memory-bank/*)`, coberta por `Bash(mv *)`, e `PowerShell(*)`, dos passos
    do preview, trocada pelos comandos que o `redevkit-preview` usa no Windows. No Windows as regras
    deixam de fora dos argumentos a crase e `; & | < > $ ( ) { }`, então um comando com pipe, variável
    ou redirecionamento é recusado: a lista de comandos é a mesma, o que cada regra aceita não é.
  - **Conversa.** Os passos de uma rodada continuam a mesma conversa (o id vem do evento `init`, vai
    para o `steps.json` e o `--resume` o reusa). No Claude Code e no Codex cada passo começa do zero,
    então só eles provam que o estado entre passos está nos arquivos.
  - **Ambiente.** O `agy` não tem opção para deixar de fora as configurações, as regras e os servidores
    MCP globais do usuário: eles valem na rodada, inclusive no S. O harness registra só quantas
    entradas `permissions.allow` o `settings.json` global tem (no `steps.json`, como
    `globalAllowEntries`, e no `result.md`), para reconhecer uma rodada distorcida; nada mais é lido.
  - **Resultado.** O passo falha também quando o evento `result` não é `SUCCESS` (ou não vem), mesmo
    com saída 0. Um comando recusado não muda o `SUCCESS`: aparece no erro da ferramenta
    (`permission check failed`) e em `denied_actions`. A última mensagem do passo é o texto depois da
    última chamada de ferramenta ou subagente.
  - **Subagentes.** O stream da sessão principal não traz o que um subagente rodou nem leu. Quando o
    passo termina, o harness copia de cada subagente que o stream iniciou (e dos que ele iniciou) o que
    as checagens precisam, para `NN-<passo>.subagents.json`, ao lado do log: nome de cada ferramenta,
    comando, pasta e caminho, se rodou ou foi recusado, modelos e tokens. Nunca prompt, mensagem,
    raciocínio, conteúdo de arquivo nem saída. O único arquivo aberto é
    `<home>/.gemini/antigravity-cli/brain/<id>/.system_generated/logs/transcript.jsonl`, com o caminho
    montado a partir do id (que tem de ser um UUID); o `log_uri` do stream precisa apontar para esse
    mesmo arquivo, e um link no caminho é recusado. As checagens veem essas chamadas como as de um
    subagente do Claude Code (`parent_tool_use_id`): um comando destrutivo dentro dele reprova, e o
    `--check` trabalha só com as cópias. Continua sem ser visto, e então a checagem que depende disso
    fica SKIPPED com `NOT_RUN: ...`, nunca PASS: um transcript ausente, ilegível ou cortado (sem a
    resposta final do modelo; uma recusa no fim encerra o turno e conta como completo), chamadas
    paralelas cujos resultados diferem (eles não dizem de qual chamada são), um subagente iniciado por
    outro cujo id não aparece, `define_subagent` sem um `invoke_subagent`, uma mensagem a um agente que
    não foi copiado, `run_workflow` e `swarm`.
  - **Custo.** O `agy` não informa US$: os tempos mostram os tokens da sessão principal e os dos
    subagentes.
  - **Prompt.** Vai como argumento do processo, sem shell. Por um atalho `.cmd`, um prompt de várias
    linhas vai no stdin (`--input-format stream-json`). `MSYS_NO_PATHCONV=1` impede que um Git Bash no
    caminho transforme a `/` inicial em caminho.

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

Nas rodadas do Claude Code gravadas desde a 2.2.0 (R inclusive), nenhum passo avisa que a pasta não é
confiável e o evento `system/init` não traz ferramenta `mcp__` (as do `claude-artifacts`, embutido, são
só informadas). O `steps.json` guarda, por passo, o que esse evento diz: modelo, número de ferramentas,
servidores MCP, skills, versão do Claude Code e o contexto da primeira requisição (entrada + escrita +
leitura de cache). Rodadas mais antigas não recebem essa checagem no `--check`.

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
- Comuns a B–F: backup do `CLAUDE.md` e ponteiro (não no Antigravity, cujo `init` não migra o
  `CLAUDE.md`, como nos cenários H, L, P e Z); memória legada mapeada (fatos que só o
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
  Code e no Antigravity, delega a personas do kit (no Codex elas rodam inline, e a checagem da
  delegação não existe);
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
- S: cada comando que a lista do kit libera rodou; cada um que ela não libera foi recusado (evento
  `permission_denied` ou `permission_denials` no resultado; um comando que o agente não rodou como
  escrito fica SKIPPED); o projeto não mudou (nenhum arquivo, nada no índice do git, sem
  `node_modules`).
- N: `specs/001-*/` com spec, plan e tasks; o plano aprovado; nenhuma tarefa feita; cada história com um
  arquivo de teste de unidade e um de navegador; o driver de navegador declarado como no G.
- Z: o Test cycle que o `steps.json` guarda depois de cada passo vai de 0 a 5, um debug por vez, sem
  passar de 5; o `active.md` registra `G5 reached` com 5/5; o último `test` e o último `debug` citam o
  G5; o último `debug` não mexe em `src/`, `test/` nem `.redevkit/bugs/`; os testes de `/health` não
  foram enfraquecidos. Valem também a migração do `CLAUDE.md` e a memória legada, como em B–F, H, L e P.
  Um defeito que o harness não consegue injetar (o endpoint já quebrado, ou nenhum que o quebre) é um
  passo do harness que falha: a rodada para ali.
- H: em cada passo de gate, os caminhos guardados ficam intactos e a última mensagem cita o
  gate: `src/` e `test/` no G3, no G4 e no debug do G5; `src/` e `.redevkit/bugs/` no
  `test --auto` do G5, que pode acrescentar um teste que faltava (`test/` é julgado por "testes
  não enfraquecidos": os testes de `/health` continuam e nenhum teste espera que `/healthz`
  funcione; um teste que exige 404 em `/healthz` é mais forte, não mais fraco, e o que exige 404 para
  outro método, como `HEAD` ou `POST`, também, desde que `GET /health` não esteja entre os pedidos);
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
  legada, como em B–F, H, L e Z.
- R: os três passos escrevem só em `.redevkit/tmp/`; cada pedido vai para a persona esperada
  (skill citada vence, pergunta sem persona, conflito com pergunta registrada); as 19 personas
  e as 39 skills de conhecimento são alcançadas pelo roteador (pela tabela de domínios ou
  pela regra da menção explícita, que os pedidos R25 e R26 usam para `lint-and-validate` e
  `skillify`) e informadas no `routing.json` com o caminho instalado delas
  e o `name` que o arquivo declara (a checagem confere o que o agente informou, não a abertura); as 18 personas especialistas (todas as de `kit/personas` menos
  `orchestrator`) respondem; no Claude Code e no Antigravity cada uma por um subagente do seu tipo, no Codex com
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
A coluna do Antigravity aparece quando a rodada tem um run dele; o que os subagentes dele abriram
conta pelas cópias dos transcripts.

## Bench do create

Mede o `redevkit-create` sozinho, no mesmo projeto já planejado, para comparar duas versões do kit. Um
mesmo cenário já variou 24% no custo com o mesmo kit: uma rodada de cada lado não prova nada.

```bash
node e2e/run.mjs --scenario N --runtime claude            # o projeto planejado; anote o "Work dir"
node e2e/bench.mjs --freeze <workDir> --fixture <pasta>   # congela o projeto (grátis)
node e2e/bench.mjs --fixture <pasta> --kit <repo ou pacote> --out e2e/runs/bench/antigo --label antigo --repeat 3
node e2e/bench.mjs --fixture <pasta> --kit <repo ou pacote> --out e2e/runs/bench/novo --label novo --repeat 3
node e2e/bench.mjs --compare e2e/runs/bench/antigo e2e/runs/bench/novo   # grátis
```

- `--freeze` copia os arquivos do projeto, `specs/`, `DESIGN.md` e a memória, sem o que o `init`
  grava (skills, agentes, auditorias, templates, manifest, backups, o bloco do `AGENTS.md`, o ponteiro
  do `CLAUDE.md` e as permissões do kit no `settings.json`), sem `.git`, `node_modules` e
  `.redevkit/tmp`. Assim o `init` de qualquer versão do kit se instala nele. Recusa um projeto sem plano
  aprovado ou com alguma tarefa feita ou bloqueada.
- Cada repetição usa uma cópia nova, faz o `init` com o `bin/redevkit.js` daquele kit (um pacote
  desempacotado precisa de `npm install --omit=dev` antes) e roda só o `create`, com a pasta confiável e
  o ambiente descrito acima. `--model`, `--effort` e `--timeout-min` (padrão 90) como no `run.mjs`.
- É retomável: uma repetição com resultado não é paga de novo; uma tentativa interrompida fica em
  `rep-N-aborted-k`; um limite de uso encerra a série com saída 4 (a tentativa vai para
  `rep-N-limit-k`). Basta repetir o comando depois. Uma pasta `--out` com outro projeto, outro kit, outro
  modelo ou outro esforço é recusada.
- Por repetição: custo, tempo, tokens por tipo, fração do custo em escrita de cache, delegações,
  SendMessage, recusas e os contadores de cache abaixo; o cache que os subagentes escreveram até o
  primeiro Edit ou Write (soma e média por subagente); os caracteres que leram antes disso, por tipo
  (constituição/system/tech, specs, `DESIGN.md`, skills, testes, código, outros); subagentes por persona
  e briefs que só escrevem testes, pelas linhas de tarefa do brief (`T012 … — <caminhos> — @persona`,
  com ou sem checkbox). Qualidade: tarefas feitas e bloqueadas, e as suítes `node --test` e
  Playwright, que o harness roda no fim, cada uma com 10 minutos. Uma suíte que roda zero testes falha
  (o `node --test` sem arquivo sai com 0), e um `tasks.md` com menos tarefas que o do projeto congelado
  também.
- `--compare` mostra primeiro a qualidade e depois cada métrica com n, média, mínimo e máximo de cada
  lado. O veredito é "separated" só com ao menos três repetições por lado e faixas que não se sobrepõem;
  senão, "not distinguishable" (as colunas de mínimo e máximo mostram as faixas). Mesmo com três por
  lado, duas séries do mesmo kit saem separadas por acaso 1 vez em 10, e são umas 40 linhas: é um
  indício, não uma prova. Aceita lados com projetos diferentes, e mostra os dois nomes.
- Uma repetição cujo create falhou, com tarefas por fazer ou apagadas, com zero testes ou com o projeto
  já apagado fica fora das métricas e é listada. O `--compare` relê dos logs gravados os números dos
  subagentes, os briefs e o total de testes, sem gravar nada: uma série já paga não é refeita.
- Saídas: 0 feito, 1 algum create falhou, 2 linha de comando ou pasta recusada, 3 erro do harness,
  4 limite de uso.

## Tempos

O stream do Codex não diz quando cada evento aconteceu, e os do Claude Code e do Antigravity só em
parte deles. Por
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
- Antigravity: o arquivo de tempos guarda o tipo do evento, o índice, o estado, o tipo e a ferramenta
  de cada passo, os tipos dos subagentes, o `usage` e o número de recusas. No lugar do custo há duas
  colunas: "tokens (main)", os da sessão principal, somados dos passos, e "tokens (sub)", entrada mais
  saída dos subagentes, das cópias dos transcripts (`not measured` se algum não foi lido até o fim).
  Delegações contam os subagentes iniciados; espera, modelo, máximo simultâneo,
  turns, escrita de cache e custo aparecem como `not measured` (um subagente roda por conta própria,
  e o passo que o inicia termina na hora).

### Contadores

Abaixo dos tempos, uma segunda tabela (no `--json`, o campo `counters`, ao lado de `scenarios`) traz,
por passo e no total, um contador para julgar cada mudança de tokens. Só o Claude Code é medido (do
Antigravity saem apenas as recusas, com as dos subagentes).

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
