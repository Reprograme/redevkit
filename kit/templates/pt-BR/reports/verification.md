---
type: verification
---

# Verificação: [NOME DA FEATURE]

- **Feature**: `specs/[NNN-nome-curto]/`
- **Entradas**: `spec.md`, `plan.md` (quando existe), `tasks.md`, `test-report.md` (mesmo diretório)

<!--
Somente acréscimo (append-only). Adicione uma seção "Execução" no fim deste arquivo a cada
rodada do verify. Nunca edite nem apague uma execução anterior. Mantenha estes tokens em
inglês: converged+verified, gaps, failed, PASS, FAIL, SKIPPED, clean, dirty.
-->

## Execução [AAAA-MM-DD HH:MM] — [converged+verified | gaps | failed]

### Estado do código

| Campo | Valor |
| --- | --- |
| Commit (HEAD) | `[SHA]` ou `n/a (não é um repositório git)` |
| Branch | `[BRANCH]` |
| Árvore de trabalho | clean / dirty |
| Arquivos alterados | [nenhum, ou a lista do `git status --porcelain --untracked-files=normal`] |
| Tree fingerprint | `sha256:[HASH]` ou `n/a (no Python interpreter)` |

<!--
Mesmo script do relatório de testes: redevkit-test/references/code-state.md.
-->

### Evidência de testes

| Campo | Valor |
| --- | --- |
| Execução de testes | `test-report.md`, execução [AAAA-MM-DD HH:MM] — [PASS \| FAIL] — escopo [global \| spec (full suite)] |
| Origem | [executada no passo 1 \| reaproveitada: mesmo estado do código atual] |
| Classe da falha (execução FAIL) | [product-defect \| not-implemented \| test-defect \| environment \| nenhuma] |
| Falhas de baseline | [N testes que já falhavam (listados em Não verificado) \| nenhuma] |
| Features no escopo | [specs/NNN-nome (ativa), mais cada feature Unverified coberta, ou nenhuma] |

<!--
Uma execução de testes FAIL encerra a verificação aqui: veredito failed, e as seções
Convergência, Evidência de execução e Auditorias ficam SKIPPED (test run FAIL).
-->

### Convergência

- **Resultado** (por feature no escopo): [specs/NNN-nome: convergente / lacunas encontradas]
- **Rodada de convergência**: [primeira (ainda sem `Fase N: Convergência` no `tasks.md` da feature ativa) | posterior]
- **Tarefas anexadas**: `Fase [N]: Convergência` no `tasks.md` da feature ativa, [T0NN–T0NN] (com a feature de origem de cada uma), ou nenhuma

| Lacuna | Origem (spec, plan ou tarefa) | Tarefa anexada |
| --- | --- | --- |
| [O QUE FALTA OU ESTÁ DIFERENTE] | [FR-00N, cenário 2 da US1, seção do plan, T0NN] | [T0NN] |

**Polimento (não bloqueia)**: [achados LOW de uma rodada posterior, cada um com a evidência e a origem, ou nenhum]

<!--
Achados LOW viram tarefas só na primeira rodada de convergência. Da segunda rodada em diante,
um achado LOW novo é listado aqui e não ganha tarefa: não é lacuna e nunca muda o veredito.
Achados CRITICAL, HIGH e MEDIUM viram tarefas em toda rodada. Um achado de auditoria que é LOW, ou
consultivo com qualquer severidade (veja Auditorias), segue a mesma regra de rodada de um achado LOW
e é listado aqui numa rodada posterior.
-->

### Evidência de execução

| Etapa | Comando | Código de saída | Resultado observado |
| --- | --- | --- | --- |
| Build | `[COMANDO]` | [CÓDIGO DE SAÍDA] | [compilou sem erros, ou o erro] |
| Subida da aplicação | `[COMANDO]` | [CÓDIGO DE SAÍDA] | [ouvindo em URL, ou o erro], ou SKIPPED ([MOTIVO]) |
| Parada da aplicação (depois das auditorias) | `[COMANDO]` | [CÓDIGO DE SAÍDA] | [porta liberada], ou SKIPPED ([MOTIVO]) |

#### Fluxos críticos

| Fluxo | Passos | Esperado | Observado | Resultado |
| --- | --- | --- | --- | --- |
| [NOME DO FLUXO] | [requisição, caminho de cliques ou comando] | [ESPERADO] | [OBSERVADO] | PASS / FAIL / SKIPPED ([MOTIVO]) |

```text
[TRECHOS CURTOS DE SAÍDA QUE COMPROVAM OS RESULTADOS ACIMA]
```

### Auditorias

- **Executor**: `verify_all.py` / `checklist.py` / comandos do projeto (sem Python disponível)
- **Tipo de projeto**: [TIPO DE PROJETO]

| Auditoria | Comando | Resultado | Observações |
| --- | --- | --- | --- |
| [NOME DA AUDITORIA] | `[COMANDO]` | PASS / FAIL / SKIPPED ([MOTIVO]) | [no escopo: N achados; consultivos: N achados; linha de base (preexistentes): N achados em N arquivos; fora do escopo (terceiros/gerado): caminhos] |

<!--
Só os achados no escopo (arquivos que as features no escopo criaram ou alteraram) viram tarefas ou
failed. O que faz a auditoria dar FAIL conta em toda rodada. Achados consultivos (avisos, e achados
abaixo da severidade que reprova a auditoria) viram tarefas só na primeira rodada de convergência;
depois são Polimento. Achados de linha de base e fora do escopo ficam em Observações e nunca mudam o
veredito.
-->

### Não verificado

- [O que não pôde ser exercitado e por quê; o que está à espera de aprovação, como SKIPPED (waiting for approval) com o comando que aprova; achados consultivos do Security Scan; ou nada]

### Suposições

- [Suposição adotada nesta execução e o motivo, ou nenhuma]

### Veredito

**[converged+verified | gaps | failed]** — [uma ou duas frases com a evidência decisiva].

<!--
converged+verified: execução da suíte inteira PASS (falhas de baseline à parte); nenhuma
lacuna de convergência em nenhuma feature no escopo (a lista de Polimento não é lacuna); build e fluxos
críticos passam; nenhum achado de auditoria no escopo anexou ou citou uma tarefa nesta
execução (os de linha de base e fora do escopo nunca o fazem, nem os consultivos e LOW que uma rodada
posterior lista como Polimento).
gaps: execução de testes PASS e a execução passa, mas a convergência ou achados de auditoria no
escopo que não bloqueiam anexaram tarefas, ou tarefas abertas já cobrem uma lacuna (`tasks_open`).
failed: a execução de testes é FAIL, ou o build, um fluxo crítico ou uma auditoria
bloqueante falha (um achado high ou critical do Security Scan no escopo, ou o Lint Check FAIL em
arquivos no escopo). A aplicação que não sobe também dá failed.
-->

- **Correction cycle** (depois desta execução): debug rounds [N]/3 · rounds without convergence [N]/3
- **Unverified** (depois desta execução): [none | specs/NNN-nome, …]
- **Próximo passo**: [redevkit-deploy (disparado pelo usuário) ou redevkit-plan | redevkit-create ou redevkit-enhance (gaps) | redevkit-debug (failed) | redevkit-create (failed: not-implemented) | corrigir o ambiente e rodar o redevkit-verify de novo (failed: environment) | responder a pergunta que a execução de testes nomeia e rodar o redevkit-verify de novo (failed: test-defect) | G5 atingido: aguardando o usuário]
