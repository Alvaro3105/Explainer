/*
 * Extras do quiz: atalhos de teclado, denúncia de questão, "Explique de outro jeito",
 * detalhes da tela de conclusão (pontos por origem, tempo, sugestão e revisão dos erros)
 * e o "+15" que sobe perto do contador de pontos.
 */
(function () {
  'use strict';

  const app = window.ExplAIner;
  const $ = (id) => document.getElementById(id);
  const formatar = (valor) => new Intl.NumberFormat('pt-BR').format(Number(valor) || 0);

  /* ---------- Atalhos de teclado ---------- */
  const TECLAS = { 1: 'A', 2: 'B', 3: 'C', 4: 'D', a: 'A', b: 'B', c: 'C', d: 'D' };
  document.addEventListener('keydown', (evento) => {
    const quiz = $('janela-quiz');
    if (quiz.hidden || quiz.inert || $('conteudo-quiz').hidden || evento.altKey || evento.ctrlKey || evento.metaKey) return;
    if (!$('janela-denuncia').hidden || !$('janela-confirmar').hidden) return;
    const alvo = evento.target;
    if (alvo && (alvo.tagName === 'INPUT' || alvo.tagName === 'TEXTAREA' || alvo.isContentEditable)) return;
    const letra = TECLAS[evento.key.toLowerCase()];
    if (letra && estado.fluxo === 'respondendo') {
      evento.preventDefault();
      selecionarAlternativa(letra);
      const botao = document.querySelector(`.opcao-resposta[data-resposta="${letra}"]`);
      if (botao) botao.focus({ preventScroll: true });
      return;
    }
    if (evento.key === 'Enter' && estado.fluxo === 'respondendo' && !$('proxima-questao').disabled) {
      // Enter num botão de alternativa escolhe aquela alternativa; o envio fica com o botão principal.
      if (alvo && alvo.classList && alvo.classList.contains('opcao-resposta')) {
        evento.preventDefault();
        alvo.click();
        $('proxima-questao').click();
        return;
      }
      if (alvo === $('proxima-questao')) return;
      evento.preventDefault();
      $('proxima-questao').click();
      return;
    }
    if (evento.key === 'Escape' && !$('fechar-quiz').disabled) {
      evento.preventDefault();
      $('fechar-quiz').click();
    }
  });

  /* ---------- Denúncia de questão ---------- */
  let denunciaAtual = null;
  app.reportarQuestao = (idQuestao, { aoAbrir = null, aoFechar = null } = {}) => {
    const janela = $('janela-denuncia');
    const formulario = $('formulario-denuncia');
    formulario.reset();
    denunciaAtual = { idQuestao, aoFechar, quemAbriu: document.activeElement };
    if (aoAbrir) aoAbrir();
    janela.hidden = false;
    formulario.querySelector('input[name="motivo"]').focus();
  };
  function fecharDenuncia() {
    const janela = $('janela-denuncia');
    if (janela.hidden) return;
    janela.hidden = true;
    const atual = denunciaAtual;
    denunciaAtual = null;
    if (atual?.aoFechar) atual.aoFechar();
    if (atual?.quemAbriu && document.contains(atual.quemAbriu)) atual.quemAbriu.focus({ preventScroll: true });
  }
  $('cancelar-denuncia').addEventListener('click', fecharDenuncia);
  $('janela-denuncia').addEventListener('keydown', (evento) => {
    if (evento.key === 'Escape') { evento.preventDefault(); evento.stopPropagation(); fecharDenuncia(); }
  });
  $('formulario-denuncia').addEventListener('submit', async (evento) => {
    evento.preventDefault();
    if (!denunciaAtual) return;
    const dados = Object.fromEntries(new FormData(evento.currentTarget));
    const botao = evento.currentTarget.querySelector('button[type="submit"]');
    botao.disabled = true;
    try {
      const resposta = await api(`/api/learning/questions/${denunciaAtual.idQuestao}/report`, {
        method: 'POST', body: { motivo: dados.motivo, detalhe: (dados.detalhe || '').trim() },
      });
      fecharDenuncia();
      mostrarAvisoRapido(resposta.ja_denunciada ? 'Você já tinha reportado esta questão. Obrigado!' : 'Obrigado! A equipe vai conferir esta questão.');
    } catch (erro) {
      mostrarAvisoRapido(erro.message, { tipo: 'erro' });
    } finally {
      botao.disabled = false;
    }
  });
  $('reportar-acerto').addEventListener('click', () => {
    const questao = estado.questoes[estado.indiceQuestao];
    if (questao) app.reportarQuestao(questao.id_questao);
  });

  /* ---------- "Explique de outro jeito" ---------- */
  app.explicarDeNovo = async (idQuestao) => {
    const dados = await api(`/api/learning/questions/${idQuestao}/explain-again`, { method: 'POST', body: {} });
    return dados.explicacao;
  };

  // Ações do cartão de explicação do erro (usadas pelo FluxoAtividade).
  app.acoesDaExplicacao = (questao) => ({
    explicarDeNovo: app.config && app.config.ia_disponivel ? async (controle) => {
      const botao = $('explicar-de-novo');
      if (!controle || botao.disabled) return;
      controle.pausar(); // a contagem fica parada enquanto a explicação extra estiver na tela
      botao.disabled = true;
      botao.textContent = 'Pensando em outro jeito…';
      try {
        controle.mostrarExtra(await app.explicarDeNovo(questao.id_questao));
        botao.hidden = true;
      } catch (erro) {
        mostrarAvisoRapido(erro.message, { tipo: 'erro' });
        controle.retomar();
      } finally {
        botao.disabled = false;
        botao.innerHTML = '<i class="fa-solid fa-lightbulb" aria-hidden="true"></i> Explique de outro jeito';
      }
    } : null,
    reportar: (controle) => app.reportarQuestao(questao.id_questao, {
      aoAbrir: () => controle && controle.pausar(),
      aoFechar: () => controle && controle.retomar(),
    }),
  });

  /* ---------- Pontos subindo e vibração ---------- */
  app.ouvir('resposta', ({ resultado }) => {
    const ganho = Number(resultado.pontos_ganhos || 0);
    if (ganho) {
      app.mostrarGanho($('total-xp-quiz')?.parentElement, ganho);
      app.mostrarGanho($('pontos-topo')?.parentElement, ganho);
    }
    if (resultado.correta) app.vibrar(30);
  });

  /* ---------- Tela de conclusão ---------- */
  const ROTULOS_XP = [
    ['acertos', 'Acertos'], ['erros', 'Erros'], ['bonus_fase', 'Bônus de fase'],
    ['bonus_perfeito', 'Bônus perfeito'], ['bonus_jornada', 'Bônus de jornada'],
  ];
  let sugestaoAtual = null;

  function limparConclusao() {
    ['detalhe-xp-resultado', 'tempo-resultado', 'sugestao-resultado', 'revisar-erros', 'lista-correcao-resultado']
      .forEach((id) => { const el = $(id); if (el) el.hidden = true; });
    $('detalhe-xp-resultado').replaceChildren();
    $('lista-correcao-resultado').replaceChildren();
  }

  function segundosLegiveis(total) {
    const s = Math.max(0, Math.round(total || 0));
    if (s < 60) return `${s} s`;
    return `${Math.floor(s / 60)} min ${String(s % 60).padStart(2, '0')} s`;
  }

  async function mostrarDetalhesDaConclusao({ resultado, ehRevisao }) {
    limparConclusao();
    const lista = $('detalhe-xp-resultado');
    const detalhe = resultado.detalhe_pontos;
    if (detalhe && !ehRevisao) {
      const linhas = ROTULOS_XP.filter(([chave]) => detalhe[chave]);
      linhas.forEach(([chave, rotulo]) => {
        const item = document.createElement('li');
        item.className = Number(detalhe[chave]) < 0 ? 'negativo' : '';
        const nome = document.createElement('span');
        nome.textContent = rotulo;
        const valor = document.createElement('strong');
        valor.textContent = '0';
        item.append(nome, valor);
        lista.appendChild(item);
      });
      lista.hidden = !linhas.length;
      // Cada linha conta em sequência (com movimento reduzido, os valores aparecem prontos).
      for (const [indice, [chave]] of linhas.entries()) {
        const valor = Number(detalhe[chave]);
        const alvo = lista.children[indice].querySelector('strong');
        alvo.textContent = valor < 0 ? '−0' : '+0';
        app.contarAte(alvo, Math.abs(valor), { prefixo: valor < 0 ? '−' : '+' });
        if (app.comemoracao && !app.menosMovimento()) app.comemoracao.tique();
        if (!app.menosMovimento()) await new Promise((r) => setTimeout(r, 220));
      }
      if (linhas.length && app.comemoracao && !app.menosMovimento()) app.comemoracao.plim();
    }
    if (resultado.tempo_total_segundos) {
      const tempo = $('tempo-resultado');
      tempo.textContent = `⏱ ${segundosLegiveis(resultado.tempo_total_segundos)} no total · ${segundosLegiveis(resultado.tempo_medio_segundos)} por questão`;
      tempo.hidden = false;
    }
    const erradas = resultado.questoes_erradas || [];
    $('revisar-erros').hidden = !erradas.length;
    $('revisar-erros').dataset.idDesafio = String(estado.desafio?.id_desafio || '');
    sugestaoAtual = resultado.sugestao || null;
    if (sugestaoAtual) {
      $('texto-sugestao-resultado').textContent = sugestaoAtual.texto;
      $('sugestao-resultado').hidden = false;
    }
  }

  $('revisar-erros').addEventListener('click', async (evento) => {
    const botao = evento.currentTarget;
    const lista = $('lista-correcao-resultado');
    if (!lista.hidden) { lista.hidden = true; botao.setAttribute('aria-expanded', 'false'); return; }
    botao.disabled = true;
    try {
      const dados = await api(`/api/learning/challenges/${botao.dataset.idDesafio}`);
      lista.replaceChildren(...(dados.correcao || []).filter((q) => !q.correta).map(app.criarItemCorrecao));
      lista.hidden = false;
      botao.setAttribute('aria-expanded', 'true');
    } catch (erro) {
      mostrarAvisoRapido(erro.message, { tipo: 'erro' });
    } finally {
      botao.disabled = false;
    }
  });

  // Item da revisão de uma questão: enunciado, escolha, resposta certa, explicação e tempo.
  app.criarItemCorrecao = (questao) => {
    const item = document.createElement('li');
    item.className = `item-correcao ${questao.correta ? 'acertou' : 'errou'}`;
    const enunciado = document.createElement('p');
    enunciado.className = 'enunciado-correcao';
    app.textoComCodigo(enunciado, questao.enunciado);
    const respostas = document.createElement('div');
    respostas.className = 'respostas-correcao';
    const linha = (rotulo, letra, classe) => {
      const caixa = document.createElement('span');
      caixa.className = classe;
      caixa.textContent = `${rotulo}: ${letra || '—'}${letra && questao.alternativas?.[letra] ? ` — ${questao.alternativas[letra]}` : ''}`;
      return caixa;
    };
    respostas.append(
      linha(questao.correta ? '✓ Sua resposta' : '✗ Sua resposta', questao.alternativa_escolhida, questao.correta ? 'certa' : 'errada'),
      ...(questao.correta ? [] : [linha('✓ Correta', questao.alternativa_correta, 'certa')]),
    );
    const explicacao = document.createElement('p');
    explicacao.className = 'explicacao-correcao';
    explicacao.textContent = questao.explicacao;
    const rodape = document.createElement('div');
    rodape.className = 'rodape-correcao';
    const tempo = document.createElement('small');
    tempo.textContent = `⏱ ${segundosLegiveis(questao.segundos_gastos)}`;
    const reportar = document.createElement('button');
    reportar.type = 'button';
    reportar.className = 'botao-texto reportar-questao';
    reportar.innerHTML = '<i class="fa-regular fa-flag" aria-hidden="true"></i> Reportar';
    reportar.addEventListener('click', () => app.reportarQuestao(questao.id_questao));
    rodape.append(tempo, reportar);
    if (app.config && app.config.ia_disponivel) {
      const outro = document.createElement('button');
      outro.type = 'button';
      outro.className = 'botao-texto';
      outro.innerHTML = '<i class="fa-solid fa-lightbulb" aria-hidden="true"></i> Explique de outro jeito';
      outro.addEventListener('click', async () => {
        outro.disabled = true;
        try {
          const extra = document.createElement('div');
          extra.className = 'explicacao-extra';
          extra.textContent = await app.explicarDeNovo(questao.id_questao);
          explicacao.after(extra);
          outro.remove();
        } catch (erro) { mostrarAvisoRapido(erro.message, { tipo: 'erro' }); outro.disabled = false; }
      });
      rodape.appendChild(outro);
    }
    item.append(enunciado, respostas, explicacao, rodape);
    return item;
  };

  $('aplicar-sugestao').addEventListener('click', () => {
    if (!sugestaoAtual) return;
    const campo = document.querySelector(`input[name="dificuldade"][value="${sugestaoAtual.dificuldade}"]`);
    if (campo) {
      campo.checked = true;
      campo.dispatchEvent(new Event('change', { bubbles: true }));
    }
    $('sugestao-resultado').hidden = true;
    mostrarAvisoRapido(`Pronto: a próxima jornada começa no modo ${sugestaoAtual.dificuldade === 'dificil' ? 'Difícil' : 'Fácil'}.`);
  });
  $('dispensar-sugestao').addEventListener('click', () => { $('sugestao-resultado').hidden = true; });

  app.ouvir('conclusao', (dados) => { mostrarDetalhesDaConclusao(dados); });
  app.ouvir('questao-aberta', limparConclusao);
})();
