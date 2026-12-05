---
type: pqc-audit
---

# Auditoria pós-quântica: [NOME DO PROJETO OU DA FEATURE]

- **Feature**: `specs/[NNN-nome-curto]/`, ou `parked` (ainda não planejada), ou `none` (nada a corrigir)
- **Perfil**: [commercial | cnsa2]
- **Escopo**: [caminhos auditados] · **Fora do escopo**: [caminhos e sistemas não auditados]
- **Fonte**: advisory PP-26-4956 da NSA, resumido na referência `post-quantum.md` do
  vulnerability-scanner

<!--
Somente acréscimo (append-only): cada execução do redevkit-post-quantum acrescenta uma seção
"Execução" no fim deste arquivo. Nunca edite nem apague uma execução anterior. Mantenha estes
tokens em inglês: commercial, cnsa2, critical, high, medium, low, info, FIX, FIX_WITH_APPROVAL,
MITIGATE, VENDOR_ACTION, PLATFORM_CHANGE, TRACK_ONLY, covered, partial, skipped,
not-applicable, open, fixed-in-code, observed, new, PASS, FAIL, SKIPPED, clean, dirty, parked,
none, e a linha de cabeçalho "Superseded by" (acrescentada quando uma auditoria nova substitui
uma estacionada).
Sensível: este arquivo lista fraquezas com arquivo e linha. Num repositório público, trate-o
como qualquer relatório de segurança. Material de confiança aparece só por caminho e tipo,
nunca pelo valor.
-->

## Execução [AAAA-MM-DD HH:MM]

- **Executado por**: redevkit-post-quantum
- **Suposições**: [padrões adotados sem resposta, ou nenhuma]

### Estado do código

| Campo | Valor |
| --- | --- |
| Commit (HEAD) | `[SHA]` ou `n/a (não é um repositório git)` |
| Branch | `[BRANCH]` |
| Árvore de trabalho | clean / dirty |
| Tree fingerprint | `sha256:[HASH]` ou `n/a (no Python interpreter)` |

### Etapas executadas

| Etapa | Como rodou | Resultado |
| --- | --- | --- |
| Scanner | `pqc_audit.py --profile [PERFIL] --output json` | saída [CÓDIGO]: [TOTAIS], ou `SKIPPED (motivo)` |
| Checagem de segredos | `security_scan.py --scan-type secrets` (só quando há chaves privadas no inventário) | [RESULTADO], ou não necessária |
| L1 inventário e legado | paralelo / inline ([MOTIVO]) | complete / partial / blocked |
| L2 transporte e plataforma | paralelo / inline ([MOTIVO]) | complete / partial / blocked |
| L3 confiança e assinatura | paralelo / inline ([MOTIVO]) | complete / partial / blocked |

### Cobertura por ação da NSA

| Ação | Status | Evidência | Não coberto |
| --- | --- | --- | --- |
| 1 Inventariar a criptografia | covered / partial / skipped / not-applicable | [O QUE FOI CHECADO] | [LACUNAS] |
| 2 TLS 1.3 com perfis aprovados | | | |
| 3 CAs e raízes de confiança pós-quânticas | | | |
| 4 Certificados, PKI e assinatura de código | | | |
| 5 Atualizações que habilitam PQC | | | |
| 6 Triagem do que não pode ser atualizado | | | |

### Achados

<!--
Status: open; fixed-in-code (esta execução não o vê mais: o scanner e as frentes acharam a
correção); observed (você deu evidência de runtime depois do deploy, como um handshake ou uma
linha de log TLS com o grupo novo, registrada numa execução seguinte); new (visto pela
primeira vez nesta execução). Só
os achados FIX e os FIX_WITH_APPROVAL aprovados viram requisitos na spec.
-->

| ID | Ação | Risco | Destino | Evidência | Algoritmo ou configuração | Exposição | Horizonte de sigilo | Suporte a PQC | Confiança | Status | Recomendação |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| PQC-001 | [1-6] | [RISCO] | [DESTINO] | `[ARQUIVO:LINHA]` | [ALGORITMO] | [EXPOSIÇÃO] | [long/medium/short/unknown] | [confirmed (URL)/partial/unavailable/unknown] | [high/medium/low] | open | [O QUE MUDAR] |

**Pistas descartadas:** [IDs do scanner e o motivo, uma linha cada, ou nenhuma]

### Diferença em relação à execução anterior

[Primeira execução, ou: fixed-in-code [IDS]; ainda open [IDS]; new [IDS]]

### Plano de mitigação (ação 6)

| ID | Destino | Produto ou componente | Algoritmo | Dono | Controle compensatório | Pergunta ao fornecedor | Data de revisão |
| --- | --- | --- | --- | --- | --- | --- | --- |
| PQC-0NN | [MITIGATE/VENDOR_ACTION/PLATFORM_CHANGE/TRACK_ONLY/FIX_WITH_APPROVAL pendente] | [COMPONENTE] | [ALGORITMO] | [DONO ou unknown] | [CONTROLE] | [PERGUNTA ou n/a] | [AAAA-MM-DD] |

### Inventário

- **Pós-quântico já presente**: [arquivo:linha e algoritmo, ou nenhum]
- **Material de confiança**: [caminho e tipo (certificate, private-key, keystore...), ou nenhum]
- **Bibliotecas de criptografia**: [manifesto, biblioteca, nota]
- **Declarações de runtime**: [arquivo, runtime, versão declarada, nota]

### Brief para o redevkit-plan

<!-- Só em execuções estacionadas (.redevkit/post-quantum/). Remova esta seção na pasta da feature. -->

```text
Feature: Migração para criptografia pós-quântica ([PERFIL])
Problema: [O QUE ESTÁ EXPOSTO E POR QUE IMPORTA, UMA LINHA]
Abordagem: achados por risco, assinaturas em três etapas, regras do post-quantum.md § 5
Dentro do escopo: [IDS DOS ACHADOS: FIX e FIX_WITH_APPROVAL aprovados]
Fora do escopo: [IDS DO PLANO DE MITIGAÇÃO]
Métricas de sucesso: a reauditoria com o mesmo perfil e escopo não mostra achado FIX aberto; [OUTRAS]
Restrições e suposições: [RESUMO]
Fonte: .redevkit/post-quantum/[ARQUIVO]
```
