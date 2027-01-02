# Guias em PDF

| Arquivo | Para quem |
| --- | --- |
| [RDK4DUMMIES.pdf](RDK4DUMMIES.pdf) | Quem não programa: curso em 14 aulas |
| [RDKMANUAL.pdf](RDKMANUAL.pdf) | Quem usa o kit: manual completo |
| [RDKAGENTS.pdf](RDKAGENTS.pdf) | Quem quer escolher ou ajustar um agente: catálogo |

Autoria: Ricardo Candido / Reprograme. Os guias não entram no pacote do npm.

## Gerar de novo

Requisitos: Windows com Chrome ou Edge, Node.js 26, Python 3 com `pymupdf` e `fonttools`. As fontes
Bahnschrift, Segoe UI e Consolas vêm do Windows e não são copiadas para o repositório.

```bash
node docs/pdf/src/build.mjs            # os três
node docs/pdf/src/build.mjs manual     # um só: manual, agentes ou leigos
```

O comando mostra a ocupação de cada página e falha se algum texto não couber, ficar menor que 8 pt
ou perder um caractere, e se uma página sair quase vazia. Ele também avisa quando o contraste fica abaixo de 4,5:1.

## Onde mexer

| Arquivo em `src/` | Conteúdo |
| --- | --- |
| `manual.mjs`, `agentes.mjs`, `leigos.mjs` | O texto de cada guia |
| `figuras.mjs` | Capas e figuras, em SVG |
| `base.css` | Cores, tipografia e espaços |
| `lib.mjs` | Componentes e paginação |
| `logo.svg` | Logotipo da Reprograme em vetor |
| `finish.py` | Metadados, marcadores e conferência |

## A cada versão do kit

A versão, as contagens, as ferramentas e as skills dos agentes são lidas do kit. Estes dados são
escritos à mão e precisam de revisão:

- a saída do `init` e do `doctor`, com os totais de arquivos e de permissões (`manual.mjs`);
- a tabela "O que já foi testado" (`manual.mjs`) e as medições da aula 10 (`leigos.mjs`);
- a tabela de pedidos por agente (`ROUTES`, em `manual.mjs`), que segue a fase `redevkit-route`;
- o mês da edição, nas três capas.
