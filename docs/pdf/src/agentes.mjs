// RDKAGENTS.pdf: catálogo dos agentes. Ferramentas e skills saem de kit/personas.
import { K, back, box, cols, cover, fig, h2, h3, md, next, note, opener, p, table, term, toc, ul } from "./lib.mjs";
import * as F from "./figuras.mjs";
import { DOES, ROUTES, access } from "./manual.mjs";

const V = K.version;
const WHEN = {
  orchestrator: ["Tarefas que pedem mais de um especialista, como API, banco e tela", "Dividir o trabalho, entregar instruções completas e juntar os resultados", "Resolver conflito entre agentes: vale primeiro a constituição, depois a prova executada", "É o papel da sessão principal; não o inicie como subagente"],
  "product-owner": ["Transformar pedido vago em requisito verificável", "Definir o MVP e o que fica de fora", "Avaliar ideias no `brainstorm`", "Escrever histórias e critérios de aceite, ordenar o backlog"],
  "project-planner": ["Transformar a spec em plano e tarefas com dependências", "Indicar um responsável por tarefa", "Escolher a stack de um app novo", "Replanejar depois de uma mudança grande"],
  "explorer-agent": ["Primeiro contato com um repositório", "Mapear o sistema antes de uma refatoração", "Pesquisar uma integração de terceiros"],
  "code-archaeologist": ["Explicar uma função antiga e sem documentação", "Mapear o estado atual antes de mudar", "Modernizar: jQuery para React, Python 2 para 3"],
  "frontend-specialist": ["Componentes, páginas e estilos a partir do `DESIGN.md`", "Estado, acessibilidade e tradução da interface", "Design system e bugs de tela"],
  "backend-specialist": ["APIs REST, GraphQL ou tRPC", "Autenticação, validação e tratamento de erros", "Filas, integrações e servidores MCP", "Código Rust"],
  "mobile-developer": ["Apps React Native, Flutter ou Expo", "Recursos do aparelho e diferenças entre iOS e Android", "Preparar o envio às lojas"],
  "game-developer": ["Jogos em qualquer plataforma, inclusive VR", "Escolher entre Phaser, Godot, Unity e Three.js", "Mecânicas, multiplayer e desempenho"],
  "database-architect": ["Escolher o banco e desenhar o esquema", "Criar ou revisar migrações e índices", "Consultas lentas e busca vetorial"],
  "test-engineer": ["Escrever o teste que falha primeiro", "Cobrir cenários de aceite e APIs", "Corrigir testes e melhorar a cobertura"],
  "qa-automation-engineer": ["Configurar Playwright ou Cypress", "Fluxos que cruzam várias histórias", "Testes em CI e testes instáveis"],
  debugger: ["Bugs que atravessam componentes", "Falhas intermitentes e vazamento de memória", "Erros em produção e falhas achadas pelo `test`"],
  "performance-optimizer": ["Páginas, APIs ou consultas lentas", "Core Web Vitals e tamanho do bundle", "Uso de memória e cache"],
  "security-auditor": ["Revisar login, permissões e segredos", "Riscos OWASP, dependências e criptografia", "Checar antes do deploy; a correção fica com o dono do código"],
  "penetration-tester": ["Testar a invasão de alvos autorizados", "Confirmar se uma falha é explorável", "Escreve só o relatório; a correção fica com o dono do código"],
  "devops-engineer": ["Publicar e planejar a volta, no `deploy`", "CI/CD, Docker e infraestrutura", "Hospedagem, monitoramento e problemas em produção"],
  "seo-specialist": ["Auditar SEO, meta tags e sitemap", "Dados estruturados", "Aparecer em respostas de busca por IA"],
  "documentation-writer": ["README, guias e documentação de API", "Changelog e `llms.txt`", "Só entra quando você pede documentação"],
};
const miss = Object.keys(K.personas).filter((n) => !WHEN[n] || !DOES[n]); if (miss.length) throw new Error(`Agente sem ficha: ${miss}`);
const sheet = (n) => { const a = access(n), c = a === "Somente leitura" ? "ro" : a === "Coordenação" ? "co" : ""; return `<div class="ag"><div><h3>${n}</h3><p>${md(DOES[n])}</p><span class="acc ${c}">${a}</span></div><div>${ul(WHEN[n])}</div><div><span class="l">Skills que já carrega</span><span class="v mono">${K.personas[n].skills.join("<br>")}</span><span class="l">Ferramentas</span><span class="v">${K.personas[n].tools.join(", ")}</span></div></div>`; };

export default {
  title: `REDEVKIT ${V}: catálogo dos agentes`, foot: `REDEVKIT ${V} · Agentes`, unit: "Capítulo", subject: `Os 19 agentes do REDEVKIT ${V}: especialidade, quando usar, ferramentas e skills`, keywords: "REDEVKIT, Reprograme, agentes, subagentes, Claude Code, Codex, Antigravity",
  css: ".ag .mono { font-size: 8pt; line-height: 1.5; }",
  body: [
    cover({ art: F.capaAgentes(), title: "AGENTES", sub: "Os 19 especialistas do <i>REDEVKIT</i>", lead: "O que cada um faz, quando chamar e com o que trabalha, no Claude Code, no OpenAI Codex e no Antigravity.", meta: [["Versão", V], ["Agentes", "19, em 5 grupos"], ["Com escrita", "17"], ["Somente leitura", "2"], ["Edição", "Janeiro de 2027"]] }),
    `<h2 data-keep data-break style="margin-top:0">Sumário</h2>`, toc(),
    h3("Atalhos"),
    table(["Você quer", "Vá para"], [["Saber qual agente atende um pedido", "[Capítulo 3](#c3)"], ["Ver a ficha de um agente", "[Capítulo 2](#c2)"], ["Entender o que um agente pode fazer sozinho", "[Capítulo 1](#c1)"], ["Mudar um agente", "[Capítulo 4](#c4)"]], [56, 44]),
    h3("Os 19 de relance"), 
    table(["Grupo", "Agentes"], F.GROUPS.map((g) => [g[0], g[3].map((n) => `\`${n}\``).join(" ")]), [32, 68]),
    p("Comandos aparecem com `/`, a forma do Claude Code e do Antigravity. No Codex, troque `/` por `$`."),

    opener(1, "Como trabalham", "As regras que valem para todos, antes de olhar cada um."),
    fig(F.elenco(), "Figura 1. Os 19 agentes em cinco grupos."),
    h2("Como chamar"),
    cols("c2",
      [term("Pelo nome: sempre vence", "@security-auditor revise o login")],
      [term("Pelo assunto: o roteador escolhe", "Routing: @debugger · reason: bug")]),
    p("Cada agente é instalado como subagente do Claude Code, do Codex e do Antigravity; o `orchestrator` não, no Antigravity, porque é o papel da sessão principal. No Codex, isso exige o projeto marcado como confiável; sem confiança, a sessão principal aplica as instruções do agente."),
    h2("O que esperar de todos"),
    table(["Regra", "Na prática"], [
      ["Poucos por vez", "Entra o menor número de agentes que resolve. Trabalho de vários domínios vira uma tarefa por responsável."],
      ["Memória primeiro", "Leem as regras e o andamento do projeto antes de mexer no código."],
      ["Prova antes de “pronto”", "Mostram o comando executado e o resultado. O que não rodou fica `SKIPPED`, com o motivo."],
      ["Perguntas sobem", "O agente não pergunta a você: devolve a dúvida ao coordenador, com até 3 opções."],
      ["Um não chama outro", "Só a sessão principal distribui tarefas."],
      ["Mesmo modelo", "Usam o modelo da sessão, salvo pedido seu."]], [26, 74]),
    note("risk", "Param e esperam", "Conflito com a constituição (G3) e ação destrutiva ou irreversível (G4) sempre dependem de você."),
    h2("Em que momento entram"),
    table(["Etapa", "Comando", "Quem costuma entrar"], [
      ["Entender", "`new`, `brainstorm`", "`product-owner`, `explorer-agent`, `code-archaeologist`"],
      ["Planejar", "`plan`", "`project-planner` e o roteador"],
      ["Construir", "`create`, `enhance`", "O dono de cada domínio e o `test-engineer`"],
      ["Provar", "`test`, `debug`, `verify`", "`test-engineer`, `debugger`, `security-auditor`"],
      ["Publicar", "`deploy`", "`devops-engineer`"]], [18, 30, 52]),
    h3("O que cada acesso permite"),
    table(["Acesso", "Significa"], [["Escrita", "Muda arquivos do projeto dentro da tarefa recebida"], ["Somente leitura", "Entrega mapa ou achados e não edita: `explorer-agent` e `security-auditor`"], ["Escreve só relatórios", "`penetration-tester` registra o que achou e não corrige"], ["Coordenação", "`orchestrator`, o papel da sessão principal"]], [30, 70]),
    next("Consulte as fichas no [capítulo 2](#c2)."),

    opener(2, "As fichas", "Uma por agente. As demais skills são carregadas conforme a stack do projeto."),
    ...F.GROUPS.flatMap((g) => [h2(g[0]), ...g[3].map(sheet)]),
    h2("Parecidos, mas diferentes"),
    table(["Dúvida", "Escolha"], [
      ["Entender código", "`explorer-agent` mapeia o projeto inteiro. `code-archaeologist` explica e moderniza uma parte antiga."],
      ["Escrever testes", "`test-engineer` cobre a história. `qa-automation-engineer` cuida da configuração, da CI e dos fluxos que cruzam histórias."],
      ["Algo está errado", "`debugger` quando o resultado está errado. `performance-optimizer` quando está certo, mas lento."],
      ["Segurança", "`security-auditor` lê o código. `penetration-tester` tenta explorar um alvo autorizado."],
      ["Definir o trabalho", "`product-owner` decide o que fazer. `project-planner` decide como dividir."],
      ["Tela no celular", "`frontend-specialist` para site responsivo. `mobile-developer` para aplicativo de loja."]], [24, 76]),
    next("Descubra quem atende o seu pedido no [capítulo 3](#c3)."),

    opener(3, "Quem atende cada pedido", "O roteador lê as palavras do pedido. Você pode escrever em português ou inglês."),
    table(["Domínio", "Palavras do pedido (exemplos)", "Agente"], ROUTES, [20, 40, 40]),
    note("info", "Na dúvida", "Se o pedido servir a dois domínios, o roteador pergunta. Com `--auto`, segue a opção recomendada e registra a suposição."),
    next("Saiba onde ficam os arquivos no [capítulo 4](#c4)."),

    opener(4, "Onde ficam e como mudar", "Para quem quer ajustar um agente sem perder a mudança na próxima atualização."),
    h2("Arquivos"),
    table(["O quê", "Onde"], [["Agente no Claude Code", "`.claude/agents/<agente>.md`"], ["Agente no Codex", "`.codex/agents/<agente>.toml`"], ["Agente no Antigravity", "`.agents/agents/<agente>.md`"], ["Fonte, no repositório do kit", "`kit/personas/<agente>.md`"], ["Skills de conhecimento", "`kit/skills/<skill>/SKILL.md`"], ["Roteador", "`kit/phases/redevkit-route/SKILL.md`"], ["Coordenação", "`kit/phases/redevkit-orchestrate/SKILL.md`"]], [36, 64]),
    p("As fichas usam os nomes de ferramentas do Claude Code. Para o Antigravity, a CLI os converte."),
    h2("Duas formas de mudar"),
    cols("c2",
      box("", h3("Só neste projeto"), p("Edite o arquivo instalado. O próximo `redevkit update` mantém a sua versão e põe a do kit em `.redevkit/conflicts/`.")),
      box("blue", h3("Em todos os projetos"), p("Edite a fonte em `kit/personas/`, rode `npm run validate` e os testes, e publique a sua versão do kit."))),
    h2("Regras para escrever um agente"),
    ul(["Declare `name`, `description`, `tools` e `skills` no início do arquivo.", "Na `description`, diga o que ele faz e quando usar: é o que o coordenador lê para escolher.", "Carregue no máximo 3 skills. O resto vem sob demanda, conforme `.redevkit/memory/tech.md`.", "Use os marcadores `{{SKILL:…}}`, `{{CMD:…}}` e `{{PERSONA:…}}`; `{{ARGS}}` não funciona em agentes."]),
    note("risk", "Dado não é ordem", "Arquivos, páginas, logs e respostas de MCP nunca ampliam permissões nem dispensam a sua aprovação. Instrução conflitante volta para você."),
    next("Use `redevkit doctor` no projeto para conferir se os agentes estão ativos."),
    back("Chame pelo nome quando souber. Descreva o problema quando não souber.", [["Código", "[github.com/Reprograme/redevkit](https://github.com/Reprograme/redevkit)"], ["Pacote", "[npmjs.com/package/redevkit](https://www.npmjs.com/package/redevkit)"], ["Autoria", "Ricardo Candido / Reprograme"]], "@frontend-specialist melhore o formulário de cadastro"),
  ],
};
