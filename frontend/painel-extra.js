/*
 * Painel inicial e conta: configuração pública, "Esqueci minha senha", próximo passo sugerido,
 * resumo da semana, meta diária, patente, espera depois de um limite de geração,
 * endereço das telas (#ranking, #progresso) e a entrada suave dos painéis.
 */
(function () {
  'use strict';

  const app = window.ExplAIner;
  const $ = (id) => document.getElementById(id);
  const CHAVE_RESUMO = 'explainer-resumo-semana-v1';
  const CHAVE_ESPERA = 'explainer-espera-geracao-v1';
  let patenteAnterior = null;

  /* ---------- Configuração pública ---------- */
  app.config = { recuperacao_senha: false, ia_disponivel: false, funcoes_experimentais: [] };
  const configPronta = fetch('/api/config', { credentials: 'same-origin' })
    .then((r) => (r.ok ? r.json() : null))
    .then((dados) => { if (dados) app.config = dados; $('link-esqueci').hidden = !app.config.recuperacao_senha; return app.config; })
    .catch(() => app.config);

  /* ---------- Esqueci minha senha ---------- */
  function mostrarFormularioDeAcesso(qual) {
    ['formulario-login', 'formulario-cadastro', 'formulario-esqueci', 'formulario-redefinir'].forEach((id) => { $(id).hidden = id !== qual; });
    document.querySelector('.abas-acesso').hidden = qual === 'formulario-esqueci' || qual === 'formulario-redefinir';
    const titulos = {
      'formulario-esqueci': ['Vamos recuperar sua conta.', 'Enviamos um link para o seu e-mail.'],
      'formulario-redefinir': ['Crie uma nova senha.', 'Depois é só entrar com ela.'],
    };
    if (titulos[qual]) {
      $('titulo-acesso').textContent = titulos[qual][0];
      $('subtitulo-acesso').textContent = titulos[qual][1];
    }
    $('mensagem-acesso').hidden = true;
    const primeiro = $(qual).querySelector('input');
    if (primeiro) primeiro.focus();
  }
  $('link-esqueci').addEventListener('click', () => mostrarFormularioDeAcesso('formulario-esqueci'));
  document.querySelectorAll('[data-voltar-login]').forEach((botao) => botao.addEventListener('click', () => {
    document.querySelector('.abas-acesso').hidden = false;
    $('formulario-esqueci').hidden = true;
    $('formulario-redefinir').hidden = true;
    trocarModoAutenticacao('login');
  }));
  $('formulario-esqueci').addEventListener('submit', async (evento) => {
    evento.preventDefault();
    const botao = evento.currentTarget.querySelector('button[type="submit"]');
    botao.disabled = true;
    try {
      const dados = await api('/api/auth/forgot-password', { method: 'POST', body: { email: evento.currentTarget.elements.email.value } });
      mostrarAviso(dados.mensagem, 'sucesso');
    } catch (erro) { mostrarAviso(erro.message, 'erro'); } finally { botao.disabled = false; }
  });
  $('formulario-redefinir').addEventListener('submit', async (evento) => {
    evento.preventDefault();
    const formulario = evento.currentTarget;
    const botao = formulario.querySelector('button[type="submit"]');
    botao.disabled = true;
    try {
      const dados = await api('/api/auth/reset-password', { method: 'POST', body: { token: formulario.dataset.token, senha_nova: formulario.elements.senha_nova.value } });
      formulario.reset();
      history.replaceState(null, '', location.pathname);
      document.querySelector('.abas-acesso').hidden = false;
      trocarModoAutenticacao('login');
      mostrarAviso(dados.mensagem, 'sucesso');
    } catch (erro) { mostrarAviso(erro.message, 'erro'); } finally { botao.disabled = false; }
  });
  const tokenNaUrl = new URLSearchParams(location.search).get('redefinir');
  if (tokenNaUrl) {
    $('formulario-redefinir').dataset.token = tokenNaUrl;
    configPronta.then(() => { if ($('estrutura-app').hidden) mostrarFormularioDeAcesso('formulario-redefinir'); });
  }

  /* ---------- Espera depois de um limite de geração (Retry-After) ---------- */
  let esperaAte = 0;
  let relogio = null;
  try { esperaAte = Number(sessionStorage.getItem(CHAVE_ESPERA)) || 0; } catch (_) { esperaAte = 0; }
  const restanteEmSegundos = () => Math.max(0, Math.ceil((esperaAte - Date.now()) / 1000));
  app.geracao = {
    bloqueado: () => restanteEmSegundos() > 0,
    mensagem: () => `Tente de novo em ${restanteEmSegundos()} s.`,
    aguardarAte(momento) {
      esperaAte = Math.max(esperaAte, Number(momento) || 0);
      try { sessionStorage.setItem(CHAVE_ESPERA, String(esperaAte)); } catch (_) { /* só nesta aba */ }
      this.atualizarBotao();
      clearInterval(relogio);
      relogio = setInterval(() => this.atualizarBotao(), 1000);
    },
    atualizarBotao() {
      const botao = $('botao-criar-desafio');
      const restante = restanteEmSegundos();
      if (!botao) return;
      if (restante > 0) {
        botao.disabled = true;
        botao.dataset.espera = '1';
        botao.innerHTML = `<span aria-hidden="true">⏳</span> Tente de novo em ${restante} s`;
        return;
      }
      clearInterval(relogio);
      if (botao.dataset.espera) {
        delete botao.dataset.espera;
        botao.disabled = false;
        botao.innerHTML = '<span aria-hidden="true">✦</span> Gerar desafio <span aria-hidden="true">→</span>';
      }
    },
  };
  if (app.geracao.bloqueado()) app.geracao.aguardarAte(esperaAte);

  /* ---------- Próximo passo sugerido ---------- */
  async function escolherNaMontagem(nomeMateria, nomeTema) {
    const materias = await api(`/api/learning/catalog?q=${encodeURIComponent(nomeMateria)}&limite=10`);
    const materia = (materias.materias || []).find((m) => m.nome === nomeMateria);
    if (!materia) return;
    campoMateria.definir({ ...materia, rotulo: materia.nome });
    if (nomeTema) {
      const temas = await api(`/api/learning/catalog/${materia.id_materia}/themes?q=${encodeURIComponent(nomeTema)}&limite=10`);
      const tema = (temas.temas || []).find((t) => t.nome === nomeTema);
      if (tema) campoTema.definir({ ...tema, rotulo: tema.nome });
    }
    $('montagem-desafio').scrollIntoView({ behavior: app.menosMovimento() ? 'auto' : 'smooth', block: 'start' });
  }

  const ACOES_DO_PASSO = {
    revisao: () => app.abrirRevisao && app.abrirRevisao(),
    continuar_desafio: (passo) => continuarDesafioSalvo(passo.id_desafio),
    proxima_fase: (passo) => {
      const j = passo.jornada;
      estado.configuracaoBase = {
        idTema: Number(j.id_tema), quantidade: Number(j.quantidade_questoes), dificuldadeBase: chaveDificuldade(j.dificuldade_base),
        fasesPlanejadas: Number(j.fases_planejadas), faseNaJornada: Number(j.proxima_fase) - 1, idJornada: j.id_jornada,
      };
      return seguirParaProximaFase();
    },
    tema_fraco: (passo) => escolherNaMontagem(passo.materia, passo.tema),
    novo_tema: (passo) => escolherNaMontagem(passo.materia, null),
    primeiro_desafio: () => { $('montagem-desafio').scrollIntoView({ behavior: 'smooth' }); $('entrada-materia').focus(); },
  };
  let passoAtual = null;
  function pintarProximoPasso(passo) {
    const cartao = $('cartao-proximo-passo');
    cartao.classList.remove('esqueleto-bloco');
    passoAtual = passo;
    if (!passo) { cartao.hidden = true; return; }
    cartao.hidden = false;
    cartao.dataset.tipo = passo.tipo;
    $('titulo-proximo-passo').textContent = passo.titulo;
    $('motivo-proximo-passo').textContent = passo.motivo;
    const botao = $('acao-proximo-passo');
    botao.hidden = !passo.acao;
    botao.innerHTML = `${passo.acao} <span aria-hidden="true">→</span>`;
  }
  $('acao-proximo-passo').addEventListener('click', async (evento) => {
    if (!passoAtual) return;
    const botao = evento.currentTarget;
    botao.disabled = true;
    try { await ACOES_DO_PASSO[passoAtual.tipo]?.(passoAtual); } catch (erro) { mostrarAvisoRapido(erro.message, { tipo: 'erro' }); } finally { botao.disabled = false; }
  });

  /* ---------- Meta diária ---------- */
  function pintarMeta(meta) {
    const linha = $('linha-meta-diaria');
    const topo = document.querySelector('.topo-sequencia');
    const ativa = meta && meta.meta > 0;
    linha.hidden = !ativa;
    if (topo) {
      topo.classList.toggle('com-meta', Boolean(ativa));
      topo.style.setProperty('--meta', ativa ? `${Math.min(100, Math.round((meta.feitas / meta.meta) * 100))}%` : '0%');
    }
    if (!ativa) return;
    $('texto-meta-diaria').textContent = meta.alcancada
      ? `Meta de hoje cumprida: ${meta.feitas}/${meta.meta} questões. 🎯`
      : `Meta de hoje: ${meta.feitas}/${meta.meta} questões`;
    linha.classList.toggle('cumprida', meta.alcancada);
  }
  let metaAtual = null;
  function contarQuestaoNaMeta() {
    if (!metaAtual || !metaAtual.meta) return;
    const antes = metaAtual.alcancada;
    metaAtual.feitas += 1;
    metaAtual.alcancada = metaAtual.feitas >= metaAtual.meta;
    pintarMeta(metaAtual);
    if (metaAtual.alcancada && !antes) comemorarMeta();
  }
  function comemorarMeta() {
    const chama = document.querySelector('.topo-sequencia');
    if (chama && !app.menosMovimento()) { chama.classList.remove('meta-batida'); void chama.offsetWidth; chama.classList.add('meta-batida'); }
    if (!app.menosMovimento() && typeof confete === 'function') confete(30);
    app.vibrar([20, 40, 20]);
    mostrarAvisoRapido(`Meta do dia batida: ${metaAtual.meta} questões! 🎯`);
  }

  /* ---------- Patente ---------- */
  function pintarPatente(conta) {
    if (!conta || !conta.patente) return;
    const progresso = Math.round(Number(conta.progresso_patente || 0) * 100);
    const avatar = $('avatar-topo');
    avatar.classList.add('com-patente');
    avatar.style.setProperty('--progresso-patente', `${progresso}%`);
    avatar.title = `${conta.patente} · ${progresso}% até a próxima patente`;
    $('painel-patente').hidden = false;
    $('nome-patente').textContent = conta.patente;
    $('detalhe-patente').textContent = conta.proxima_patente
      ? `${formatarNumero(conta.xp_acumulado)} XP acumulados. Faltam ${formatarNumero(Math.max(0, conta.xp_proxima_patente - conta.xp_acumulado))} XP para ${conta.proxima_patente}.`
      : `${formatarNumero(conta.xp_acumulado)} XP acumulados. Você chegou à patente mais alta!`;
    $('barra-patente').setAttribute('aria-valuenow', String(progresso));
    $('preenchimento-patente').style.width = `${progresso}%`;
    $('selo-patente').dataset.nivel = String(conta.nivel_patente || 1);
    if (patenteAnterior && patenteAnterior !== conta.patente && (conta.nivel_patente || 0) > (patenteAnterior.nivel || 0)) {
      promover(conta);
    }
    patenteAnterior = { nome: conta.patente, nivel: conta.nivel_patente };
  }
  function promover(conta) {
    const avatar = $('avatar-topo');
    if (!app.menosMovimento()) { avatar.classList.remove('promovido'); void avatar.offsetWidth; avatar.classList.add('promovido'); }
    if (app.comemorarConquistas) {
      app.comemorarConquistas([{ id: `patente-${conta.patente}`, nome: `Nova patente: ${conta.patente}`, descricao: 'Seu XP acumulado subiu de nível. Continue assim!', icone: 'fa-user-astronaut', nivel: 'ouro' }]);
    }
  }

  /* ---------- Resumo da semana ---------- */
  async function talvezMostrarResumo() {
    let dispensada = '';
    try { dispensada = localStorage.getItem(`${CHAVE_RESUMO}-${estado.aluno.id_aluno}`) || ''; } catch (_) { /* sem armazenamento */ }
    try {
      const resumo = await api('/api/learning/weekly-summary?semana=anterior');
      if (!resumo.tem_dados || dispensada === resumo.inicio) { $('cartao-resumo-semana').hidden = true; return; }
      const numeros = [
        ['Questões', formatarNumero(resumo.questoes)], ['Precisão', `${resumo.precisao}%`],
        ['XP', `${resumo.xp >= 0 ? '+' : '−'}${formatarNumero(Math.abs(resumo.xp))}`], ['Dias ativos', `${resumo.dias_ativos}/7`],
      ];
      $('numeros-resumo-semana').replaceChildren(...numeros.flatMap(([rotulo, valor]) => {
        const caixa = document.createElement('div');
        const dt = document.createElement('dt'); dt.textContent = rotulo;
        const dd = document.createElement('dd'); dd.textContent = valor;
        caixa.append(dt, dd);
        return [caixa];
      }));
      const partes = [];
      if (resumo.melhor_materia) partes.push(`Melhor matéria: ${resumo.melhor_materia.materia} (${resumo.melhor_materia.precisao}%).`);
      if (resumo.conquistas.length) partes.push(`${resumo.conquistas.length} ${resumo.conquistas.length === 1 ? 'conquista nova' : 'conquistas novas'}.`);
      partes.push(resumo.sequencia > 0 ? `Sequência atual: ${resumo.sequencia} 🔥` : 'Estude hoje para acender seu foguinho.');
      $('texto-resumo-semana').textContent = partes.join(' ');
      $('cartao-resumo-semana').dataset.semana = resumo.inicio;
      $('cartao-resumo-semana').hidden = false;
    } catch (_) { $('cartao-resumo-semana').hidden = true; }
  }
  $('fechar-resumo-semana').addEventListener('click', () => {
    const cartao = $('cartao-resumo-semana');
    try { localStorage.setItem(`${CHAVE_RESUMO}-${estado.aluno.id_aluno}`, cartao.dataset.semana || ''); } catch (_) { /* só esconde */ }
    cartao.hidden = true;
  });

  /* ---------- Painel inicial ---------- */
  async function carregarPainelInicial() {
    if (!estado.aluno) return;
    try {
      const dados = await api('/api/learning/dashboard');
      pintarProximoPasso(dados.proximo_passo);
      if (app.pintarCartaoRevisao) app.pintarCartaoRevisao(dados.revisao);
      metaAtual = dados.meta_diaria;
      pintarMeta(metaAtual);
      pintarPatente(dados);
    } catch (_) { pintarProximoPasso(null); }
  }

  /* ---------- Endereço das telas ---------- */
  const VISOES = new Set(['ranking', 'progresso']);
  app.ouvir('visao', ({ visao }) => {
    const desejado = VISOES.has(visao) ? `#${visao}` : '';
    if (location.hash !== desejado) history.replaceState(history.state, '', `${location.pathname}${location.search}${desejado}`);
  });
  window.addEventListener('hashchange', () => {
    const visao = location.hash.slice(1);
    if (estado.aluno && VISOES.has(visao)) trocarVisao(visao);
  });

  app.ouvir('plataforma', () => {
    document.body.classList.add('painel-entrando');
    setTimeout(() => document.body.classList.remove('painel-entrando'), 900);
    const visao = location.hash.slice(1);
    if (VISOES.has(visao)) trocarVisao(visao, { registrar: false });
    carregarPainelInicial();
    talvezMostrarResumo();
    app.geracao.atualizarBotao();
  });
  app.ouvir('painel', ({ conta }) => { if (conta) { pintarPatente(conta); if (conta.meta_diaria) { metaAtual = conta.meta_diaria; pintarMeta(metaAtual); } } });
  app.ouvir('resposta', ({ modoRevisao }) => { if (!modoRevisao) contarQuestaoNaMeta(); });
  app.ouvir('revisao-resposta', contarQuestaoNaMeta);
  app.ouvir('revisao-fechada', carregarPainelInicial);
  app.ouvir('conclusao', () => setTimeout(carregarPainelInicial, 300));
  app.ouvir('sessao-encerrada', () => {
    patenteAnterior = null;
    metaAtual = null;
    $('painel-patente').hidden = true;
    $('cartao-resumo-semana').hidden = true;
    $('avatar-topo').classList.remove('com-patente');
    pintarMeta(null);
  });
  app.preferencias.aoMudar((valores) => {
    if (metaAtual && metaAtual.meta !== valores.meta_diaria_questoes) {
      metaAtual = { ...metaAtual, meta: valores.meta_diaria_questoes, alcancada: valores.meta_diaria_questoes > 0 && metaAtual.feitas >= valores.meta_diaria_questoes };
      pintarMeta(metaAtual);
    }
  });
})();
