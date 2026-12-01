/*
 * Revisão inteligente: as questões erradas voltam em caixas (1, 3, 7, 14 e 30 dias).
 * A sessão usa a aparência do quiz, uma questão depois da outra (sem o mapa), com destaque turquesa.
 * O gabarito só chega depois de cada resposta.
 */
(function () {
  'use strict';

  const app = window.ExplAIner;
  const $ = (id) => document.getElementById(id);
  const LETRAS_REVISAO = ['A', 'B', 'C', 'D'];
  const sessao = { questoes: [], indice: 0, escolhida: null, respondida: false, inicio: 0, subiram: 0, voltam: 0, aposentadas: 0, quemAbriu: null };

  function pintarCartao(resumo) {
    const cartao = $('cartao-revisao-hoje');
    const vencidas = Number(resumo?.vencidas || 0);
    const porCaixa = resumo?.por_caixa || {};
    const total = Object.values(porCaixa).reduce((soma, n) => soma + Number(n || 0), 0);
    cartao.hidden = !total;
    if (!total) return;
    $('titulo-revisao-hoje').textContent = vencidas
      ? `Revisão de hoje — ${vencidas} ${vencidas === 1 ? 'questão' : 'questões'} para fixar`
      : 'Revisão em dia!';
    $('texto-revisao-hoje').textContent = vencidas
      ? 'As questões que você errou voltam no momento certo para virar conhecimento de verdade.'
      : 'Nenhuma questão para hoje. As próximas voltam nos dias marcados.';
    $('abrir-revisao-hoje').hidden = !vencidas;
    const maior = Math.max(1, ...Object.values(porCaixa).map(Number));
    [...$('caixas-revisao').children].forEach((barra, indice) => {
      const quantidade = Number(porCaixa[String(indice + 1)] || 0);
      barra.style.setProperty('--altura', `${Math.max(8, (quantidade / maior) * 100)}%`);
      barra.title = `Caixa ${indice + 1}: ${quantidade}`;
    });
  }
  app.pintarCartaoRevisao = pintarCartao;

  function mostrarQuestao() {
    const questao = sessao.questoes[sessao.indice];
    sessao.escolhida = null;
    sessao.respondida = false;
    sessao.inicio = Date.now();
    $('contador-revisao').textContent = `Questão ${sessao.indice + 1} de ${sessao.questoes.length}`;
    $('progresso-revisao').style.width = `${(sessao.indice / sessao.questoes.length) * 100}%`;
    $('caixa-revisao').textContent = `Caixa ${questao.caixa}`;
    $('tema-revisao').textContent = [questao.materia, questao.tema].filter(Boolean).join(' · ').toUpperCase() || 'PARA FIXAR';
    app.textoComCodigo($('enunciado-revisao'), questao.enunciado);
    $('retorno-revisao').hidden = true;
    $('extra-revisao').hidden = true;
    $('dica-revisao').textContent = 'Escolha uma alternativa';
    const enviar = $('enviar-revisao');
    enviar.disabled = true;
    enviar.innerHTML = 'Enviar resposta <span aria-hidden="true">→</span>';
    const lista = $('respostas-revisao');
    lista.classList.remove('travada');
    lista.replaceChildren(...LETRAS_REVISAO.map((letra) => {
      const botao = document.createElement('button');
      botao.type = 'button';
      botao.className = 'opcao-resposta';
      botao.dataset.resposta = letra;
      const marcador = document.createElement('span');
      marcador.className = 'letra-resposta';
      marcador.textContent = letra;
      const texto = document.createElement('span');
      texto.className = 'texto-resposta';
      texto.textContent = questao.alternativas?.[letra] || 'Alternativa indisponível';
      botao.append(marcador, texto);
      botao.addEventListener('click', () => escolher(letra));
      return botao;
    }));
    $('moldura-revisao').focus({ preventScroll: true });
  }

  function escolher(letra) {
    if (sessao.respondida) return;
    sessao.escolhida = letra;
    $('respostas-revisao').querySelectorAll('.opcao-resposta').forEach((b) => b.classList.toggle('selecionada', b.dataset.resposta === letra));
    $('enviar-revisao').disabled = false;
    $('dica-revisao').textContent = `Alternativa ${letra} selecionada`;
  }

  async function enviar() {
    const botao = $('enviar-revisao');
    if (sessao.respondida) { avancar(); return; }
    if (!sessao.escolhida || botao.dataset.enviando) return;
    const questao = sessao.questoes[sessao.indice];
    botao.dataset.enviando = '1';
    botao.disabled = true;
    botao.textContent = 'Verificando…';
    $('respostas-revisao').querySelectorAll('.opcao-resposta').forEach((b) => { b.disabled = true; });
    try {
      const resultado = await api('/api/learning/review/answer', { method: 'POST', body: {
        id_questao: questao.id_questao, alternativa: sessao.escolhida,
        segundos: Math.round((Date.now() - sessao.inicio) / 1000),
      } });
      sessao.respondida = true;
      if (resultado.subiu) sessao.subiram += 1; else sessao.voltam += 1;
      if (resultado.aposentada) sessao.aposentadas += 1;
      $('respostas-revisao').querySelectorAll('.opcao-resposta').forEach((b) => {
        if (b.dataset.resposta === resultado.alternativa_correta) b.classList.add('correta');
        else if (b.dataset.resposta === sessao.escolhida && !resultado.correta) b.classList.add('incorreta');
      });
      const retorno = $('retorno-revisao');
      retorno.hidden = false;
      retorno.classList.toggle('errada', !resultado.correta);
      $('titulo-retorno-revisao').textContent = resultado.correta ? 'Fixou!' : 'Ainda não — e tudo bem.';
      $('texto-retorno-revisao').textContent = resultado.explicacao || '';
      $('caixa-retorno-revisao').textContent = resultado.aposentada
        ? 'Questão dominada: ela sai da revisão. 🎓'
        : resultado.correta
          ? `Subiu para a caixa ${resultado.caixa}. Ela volta em ${formatarData(resultado.proxima_em)}.`
          : 'Voltou para a caixa 1. Ela aparece de novo amanhã.';
      $('explicar-revisao').hidden = !(app.config && app.config.ia_disponivel) || resultado.correta;
      $('caixa-revisao').textContent = resultado.aposentada ? 'Dominada' : `Caixa ${resultado.caixa}`;
      $('caixa-revisao').parentElement.classList.remove('mudou');
      void $('caixa-revisao').parentElement.offsetWidth;
      $('caixa-revisao').parentElement.classList.add('mudou');
      if (resultado.correta) app.vibrar(30);
      app.emitir('revisao-resposta', { resultado });
      const ultima = sessao.indice >= sessao.questoes.length - 1;
      botao.innerHTML = ultima ? 'Ver resumo <span aria-hidden="true">→</span>' : 'Próxima <span aria-hidden="true">→</span>';
      botao.disabled = false;
      botao.focus({ preventScroll: true });
      $('progresso-revisao').style.width = `${((sessao.indice + 1) / sessao.questoes.length) * 100}%`;
    } catch (erro) {
      mostrarAvisoRapido(erro.message, { tipo: 'erro' });
      botao.disabled = false;
      botao.innerHTML = 'Tentar enviar de novo <span aria-hidden="true">→</span>';
      $('respostas-revisao').querySelectorAll('.opcao-resposta').forEach((b) => { b.disabled = false; });
      if (erro.status === 409 || erro.status === 404) avancar();
    } finally {
      delete botao.dataset.enviando;
    }
  }

  function avancar() {
    if (sessao.indice < sessao.questoes.length - 1) {
      sessao.indice += 1;
      mostrarQuestao();
      return;
    }
    $('conteudo-revisao').hidden = true;
    $('resultado-revisao').hidden = false;
    $('titulo-resultado-revisao').textContent = sessao.voltam ? 'Boa revisão!' : 'Revisão perfeita!';
    const partes = [];
    if (sessao.subiram) partes.push(`${sessao.subiram} ${sessao.subiram === 1 ? 'subiu' : 'subiram'} de nível`);
    if (sessao.voltam) partes.push(`${sessao.voltam} ${sessao.voltam === 1 ? 'volta' : 'voltam'} amanhã`);
    $('texto-resultado-revisao').textContent = `${partes.join(', ')}.${sessao.aposentadas ? ` ${sessao.aposentadas} ${sessao.aposentadas === 1 ? 'questão foi dominada' : 'questões foram dominadas'}!` : ''}`;
    $('concluir-revisao').focus({ preventScroll: true });
  }

  async function abrir() {
    const botao = $('abrir-revisao-hoje');
    botao.disabled = true;
    try {
      const dados = await api('/api/learning/review/today');
      pintarCartao(dados);
      if (!dados.questoes.length) { mostrarAvisoRapido('Nenhuma questão para revisar hoje. 🎉'); return; }
      Object.assign(sessao, { questoes: dados.questoes, indice: 0, subiram: 0, voltam: 0, aposentadas: 0, quemAbriu: document.activeElement });
      $('conteudo-revisao').hidden = false;
      $('resultado-revisao').hidden = true;
      $('janela-revisao').hidden = false;
      document.body.classList.add('revisao-aberta');
      mostrarQuestao();
    } catch (erro) {
      mostrarAvisoRapido(erro.message, { tipo: 'erro' });
    } finally {
      botao.disabled = false;
    }
  }
  app.abrirRevisao = abrir;

  async function fechar() {
    $('janela-revisao').hidden = true;
    document.body.classList.remove('revisao-aberta');
    if (sessao.quemAbriu && document.contains(sessao.quemAbriu)) sessao.quemAbriu.focus({ preventScroll: true });
    try {
      const resumo = await api('/api/learning/review/today');
      pintarCartao(resumo);
    } catch (_) { /* o cartão atualiza no próximo carregamento */ }
    app.emitir('revisao-fechada');
    atualizarPainel().catch(() => {});
  }

  $('abrir-revisao-hoje').addEventListener('click', abrir);
  $('enviar-revisao').addEventListener('click', enviar);
  $('fechar-revisao').addEventListener('click', fechar);
  $('concluir-revisao').addEventListener('click', fechar);
  $('reportar-revisao').addEventListener('click', () => {
    const questao = sessao.questoes[sessao.indice];
    if (questao) app.reportarQuestao(questao.id_questao);
  });
  $('explicar-revisao').addEventListener('click', async (evento) => {
    const botao = evento.currentTarget;
    const questao = sessao.questoes[sessao.indice];
    botao.disabled = true;
    try {
      $('extra-revisao').textContent = await app.explicarDeNovo(questao.id_questao);
      $('extra-revisao').hidden = false;
      botao.hidden = true;
    } catch (erro) { mostrarAvisoRapido(erro.message, { tipo: 'erro' }); } finally { botao.disabled = false; }
  });
  document.addEventListener('keydown', (evento) => {
    if ($('janela-revisao').hidden || !$('janela-denuncia').hidden) return;
    if (evento.key === 'Escape') { evento.preventDefault(); fechar(); return; }
    if ($('conteudo-revisao').hidden) return;
    const letra = { 1: 'A', 2: 'B', 3: 'C', 4: 'D', a: 'A', b: 'B', c: 'C', d: 'D' }[evento.key.toLowerCase()];
    if (letra && !sessao.respondida) { evento.preventDefault(); escolher(letra); return; }
    if (evento.key === 'Enter' && !$('enviar-revisao').disabled && evento.target.tagName !== 'BUTTON') {
      evento.preventDefault();
      enviar();
    }
  });
})();
