---
type: bug-test
---

# Verificação de bug: [TÍTULO CURTO]

- **Slug**: [SLUG]
- **Testado em**: [AAAA-MM-DD]
- **Avaliação**: `assessment.md` (mesmo diretório)
- **Correção**: `fix.md` (mesmo diretório)
- **Resultado**: [verified | partial | failed]

<!--
Preenchido pela skill `redevkit-bug-test`: leia-a antes de escrever este arquivo.
Mantenha estes tokens em inglês: verified, partial, failed, PASS, FAIL, SKIPPED, clean, dirty.
verified: o `fix.md` tem o status applied, a reprodução original foi exercitada e não falha
mais, o teste de regressão passa e a suíte relevante está verde.
partial: o sintoma sumiu, mas uma verificação é inconclusiva ou foi pulada (inclusive uma
reprodução que não pôde ser exercitada), ou surgiu uma regressão não relacionada.
failed: o sintoma ainda se reproduz, ou a correção quebra a suíte.
Um `fix.md` com status partial ou not-applied nunca termina verified: failed quando o sintoma se
reproduz ou a correção quebra a suíte; senão, partial.
-->

## Resumo

[Uma ou duas frases: o bug ainda se reproduz, a correção se sustentou, houve regressões.]

## Verificações

| Verificação | Comando ou ação | Código de saída | Resultado | Observações |
| --- | --- | --- | --- | --- |
| Reprodução original (após a correção) | `[COMANDO OU PASSOS]` | [CÓDIGO DE SAÍDA] | PASS / FAIL / SKIPPED ([MOTIVO]) | [PASS = o sintoma não ocorre mais] |
| Teste de regressão | `[COMANDO]` | [CÓDIGO DE SAÍDA] | PASS / FAIL / SKIPPED ([MOTIVO]) | [OBSERVAÇÃO] |
| Suíte relevante | `[COMANDO]` | [CÓDIGO DE SAÍDA] | PASS / FAIL / SKIPPED ([MOTIVO]) | [N aprovados, N falharam, N pulados] |
| Lint / checagem de tipos | `[COMANDO]` | [CÓDIGO DE SAÍDA] | PASS / FAIL / SKIPPED ([MOTIVO]) | [OBSERVAÇÃO] |

## Trechos de saída

```text
[LINHAS FINAIS DO RESUMO OU A ASSERÇÃO QUE FALHOU]
```

## Estado do código

- **Commit (HEAD)**: `[SHA]` ou `n/a (não é um repositório git)`
- **Árvore de trabalho**: [clean / dirty — arquivos alterados]

## Riscos residuais

- [Ambiente não coberto, comportamento intermitente, ou nenhum]

## Recomendação

[Todo resultado volta ao laço que enviou a falha: redevkit-test (escopo spec) ou
redevkit-verify (escopo global).
verified: o bug é encerrado quando o verify confirmar a correção /
partial: dizer o que ainda não foi provado /
failed: o próximo debug abre um bug novo ligado a este.]
