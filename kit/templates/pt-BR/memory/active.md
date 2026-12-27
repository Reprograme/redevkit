---
type: active
created: "YYYY-MM-DD"
updated: "YYYY-MM-DD"
---

# Contexto ativo

## Feature ativa

- Feature: [specs/NNN-nome ou nenhuma]
- Phase: [none | specify | plan approved | implementation | test | debug | verify | deploy]
- Plan approved: [AAAA-MM-DD | no]

## Onde estamos

[Uma a três frases sobre o estado atual do trabalho.]

## Eventos recentes

<!-- Mais recente primeiro, uma linha por evento (até uns 200 caracteres): - AAAA-MM-DD — o que
     aconteceu — por quê. Acima de 15 eventos (ou de 8.000 caracteres com mais de 12),
     ficam os 8 mais novos; os anteriores são resumidos, com as datas, em changelog.md › Histórico consolidado. -->

- [AAAA-MM-DD] — [o que aconteceu] — [por quê]

## O que funciona

- [Funcionalidade ou parte do sistema que funciona e foi verificada.]

## O que falta

- [O que ainda precisa ser construído, em ordem de prioridade.]

## Próximos passos

- [O que vem a seguir. Isto é plano, não fato.]

## Problemas conhecidos

- Bug [slug]: [open | closed (verify AAAA-MM-DD) | closed (user AAAA-MM-DD) | closed (assessment: <outcome>)] — [.redevkit/bugs/slug/]
- [Limitação ou dívida técnica ainda não resolvida.]

## Últimos resultados

<!-- Antes da primeira execução, as linhas Test, Verify e Debug contêm só `none`. -->

- Test: [PASS | FAIL (classes da falha)] — [AAAA-MM-DD HH:MM] — [escopo spec | spec (full suite) | global] — [executado por redevkit-test | redevkit-verify (step 1)] — [comando] — [caminho do relatório]
- Verify: [converged+verified | gaps | failed] — [AAAA-MM-DD HH:MM] — [caminho do relatório] [· invalidated by test FAIL AAAA-MM-DD HH:MM]
- Debug: [specs/NNN-nome] — [slug do bug] — [AAAA-MM-DD HH:MM] — [verified | partial | failed] — [.redevkit/bugs/slug/]
- Failing scope: [specs/NNN-nome] — [spec | global | none]
- Test cycle: [specs/NNN-nome] — debug rounds [N]/5 [· G5 reached AAAA-MM-DD HH:MM, waiting for the user]
- Correction cycle: [specs/NNN-nome] — debug rounds [N]/3 · rounds without convergence [N]/3 [· G5 reached AAAA-MM-DD HH:MM, waiting for the user]
- Unverified: [none | specs/NNN-nome, specs/NNN-nome]

## Preferências de fluxo

- Branch por feature: [always | never | ask]
- [Outra preferência de fluxo, por exemplo commit só quando pedido.]
