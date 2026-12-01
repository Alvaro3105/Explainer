/*
 * Painel de configurações: cada escolha vale na hora, fica no navegador (primeira pintura)
 * e é salva na conta (PATCH /api/learning/preferences, 400 ms depois da última mudança).
 */
(function () {
  'use strict';

  const app = window.ExplAIner;
  const prefs = app.preferencias;
  const painel = document.getElementById('painel-config');
  let pendentes = {};
  let tempoSalvar = null;

  function pintarControles(valores) {
    const tema = document.getElementById('chave-tema');
    if (tema) tema.checked = valores.tema === 'claro';
    painel.querySelectorAll('input[data-preferencia]').forEach((caixa) => {
      caixa.checked = Boolean(valores[caixa.dataset.preferencia]);
    });
    painel.querySelectorAll('.segmentado[data-preferencia]').forEach((grupo) => {
      const atual = String(valores[grupo.dataset.preferencia]);
      grupo.querySelectorAll('[data-valor]').forEach((botao) => {
        const ativo = botao.dataset.valor === atual;
        botao.classList.toggle('ativo', ativo);
        botao.setAttribute('aria-checked', String(ativo));
        botao.tabIndex = ativo ? 0 : -1;
      });
    });
    // O tempo de leitura só faz sentido com o avanço automático ligado.
    const tempo = painel.querySelector('[data-preferencia="tempo_explicacao"]');
    if (tempo) tempo.closest('.linha-config').classList.toggle('desligada', valores.avanco_automatico === false);
  }

  function mudar(chave, valor) {
    prefs.aplicar({ [chave]: valor });
    pintarControles(prefs.valores);
    pendentes[chave] = valor;
    clearTimeout(tempoSalvar);
    tempoSalvar = setTimeout(salvar, 400);
  }

  async function salvar() {
    if (!Object.keys(pendentes).length || typeof estado === 'undefined' || !estado.aluno) return;
    const corpo = pendentes;
    pendentes = {};
    try {
      await api('/api/learning/preferences', { method: 'PATCH', body: corpo });
    } catch (erro) {
      // Fica valendo no navegador; tenta de novo na próxima mudança.
      pendentes = { ...corpo, ...pendentes };
      if (erro.status !== 401) mostrarAvisoRapido('Não foi possível salvar suas preferências na conta agora.');
    }
  }

  async function carregarDaConta() {
    try {
      const { preferencias } = await api('/api/learning/preferences');
      // O que ainda não foi enviado vence o que veio do servidor.
      prefs.aplicar({ ...preferencias, ...pendentes });
      pintarControles(prefs.valores);
    } catch (_) { /* sem conexão: continua com as do navegador */ }
  }

  // Modo claro: a chave antiga continua funcionando (estudar.js grava explainer-theme-v4).
  document.getElementById('chave-tema').addEventListener('change', (evento) => {
    mudar('tema', evento.target.checked ? 'claro' : 'escuro');
  });
  painel.querySelectorAll('input[data-preferencia]').forEach((caixa) => {
    caixa.addEventListener('change', () => mudar(caixa.dataset.preferencia, caixa.checked));
  });
  painel.querySelectorAll('.segmentado[data-preferencia]').forEach((grupo) => {
    const numero = grupo.hasAttribute('data-numero');
    const botoes = [...grupo.querySelectorAll('[data-valor]')];
    botoes.forEach((botao, indice) => {
      botao.addEventListener('click', () => mudar(grupo.dataset.preferencia, numero ? Number(botao.dataset.valor) : botao.dataset.valor));
      // Setas mudam a opção, como num grupo de rádio.
      botao.addEventListener('keydown', (evento) => {
        const passo = { ArrowRight: 1, ArrowDown: 1, ArrowLeft: -1, ArrowUp: -1 }[evento.key];
        if (!passo) return;
        evento.preventDefault();
        const proximo = botoes[(indice + passo + botoes.length) % botoes.length];
        proximo.focus();
        proximo.click();
      });
    });
  });

  // Abrir as configurações leva o foco para dentro; Esc fecha e devolve o foco.
  let quemAbriu = null;
  document.getElementById('abrir-config').addEventListener('click', () => {
    quemAbriu = document.activeElement;
    pintarControles(prefs.valores);
    setTimeout(() => document.getElementById('fechar-config').focus(), 0);
  });
  const devolverFoco = () => { if (quemAbriu && document.contains(quemAbriu)) quemAbriu.focus({ preventScroll: true }); quemAbriu = null; };
  document.getElementById('fechar-config').addEventListener('click', devolverFoco);
  document.addEventListener('keydown', (evento) => { if (evento.key === 'Escape' && quemAbriu) devolverFoco(); });

  window.addEventListener('pagehide', salvar);
  app.ouvir('plataforma', carregarDaConta);
  app.ouvir('sessao-encerrada', () => { pendentes = {}; clearTimeout(tempoSalvar); });
  pintarControles(prefs.valores);
})();
