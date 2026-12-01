/*
 * Fluxo das atividades: peças de interface usadas por estudar.js.
 *
 * - Carregamento: camada que cobre e bloqueia a tela enquanto um desafio é gerado.
 * - Explicação do erro: painel sobre a questão, visível por 7,6 s (padrão), com barra de tempo,
 *   pausa, "Continuar agora" e modo manual conforme as preferências do aluno.
 * - Acerto: aviso curto (1,3 s) ou, com explicação longa ou leitura sem pressa, botão "Continuar".
 * - Avanço no caminho: anima o trecho da trilha entre a bolinha respondida e a próxima.
 *
 * Toda espera recebe um AbortSignal. Quando o fluxo é encerrado (o aluno sai do mapa, gera outro
 * desafio etc.), o sinal é abortado: temporizadores e animações param e nada mais acontece.
 */
(function () {
  'use strict';

  const TEMPO_EXPLICACAO_MS = 7600; // tempo padrão de leitura da explicação do erro
  const TEMPO_EXPLICACAO_LONGO_MS = 15000;
  const TEMPO_ACERTO_MS = 1300;
  const LIMITE_EXPLICACAO_CURTA = 140; // acima disto, o acerto espera o "Continuar"
  const PRAZO_GERACAO_MS = 95000; // acima dos 80 s que o servidor dá à IA
  const ETAPAS_GERACAO = [
    { ate: 8000, texto: 'Montando as questões…' },
    { ate: 25000, texto: 'Conferindo gabaritos e explicações…' },
    { ate: Infinity, texto: 'Quase lá — a IA está caprichando…' },
  ];
  const $ = (id) => document.getElementById(id);
  const app = (window.ExplAIner = window.ExplAIner || {});
  const menosMovimento = () => (app.menosMovimento ? app.menosMovimento() : window.matchMedia('(prefers-reduced-motion: reduce)').matches);
  const preferencia = (chave, padrao) => (app.preferencias ? app.preferencias.ler(chave) : padrao);

  // Tempo de leitura do erro conforme a preferência: null quando o aluno avança sozinho.
  function tempoDeLeitura() {
    if (preferencia('avanco_automatico', true) === false) return null;
    const escolha = preferencia('tempo_explicacao', 'padrao');
    if (escolha === 'manual') return null;
    return escolha === 'longo' ? TEMPO_EXPLICACAO_LONGO_MS : TEMPO_EXPLICACAO_MS;
  }

  class FluxoCancelado extends Error {
    constructor() { super('Fluxo cancelado'); this.name = 'FluxoCancelado'; }
  }
  const foiCancelado = (erro) => erro instanceof FluxoCancelado;

  function verificar(sinal) {
    if (sinal && sinal.aborted) throw new FluxoCancelado();
  }

  // Espera que respeita o cancelamento.
  function esperar(ms, sinal) {
    return new Promise((resolver, rejeitar) => {
      if (sinal && sinal.aborted) { rejeitar(new FluxoCancelado()); return; }
      const tempo = setTimeout(() => { sinal && sinal.removeEventListener('abort', aoAbortar); resolver(); }, ms);
      function aoAbortar() { clearTimeout(tempo); rejeitar(new FluxoCancelado()); }
      sinal && sinal.addEventListener('abort', aoAbortar, { once: true });
    });
  }

  // Espera o navegador pintar a tela (dois quadros), para começar a contar só com o painel visível.
  function depoisDePintar(sinal) {
    return new Promise((resolver, rejeitar) => {
      requestAnimationFrame(() => requestAnimationFrame(() => {
        if (sinal && sinal.aborted) rejeitar(new FluxoCancelado()); else resolver();
      }));
    });
  }

  /* ---------- Bloqueio do fundo ---------- */
  // Deixa inertes (sem clique, toque nem foco por teclado) todos os filhos do <body>,
  // menos os que devem continuar ativos. Devolve uma função que desfaz o bloqueio.
  function bloquearFundo(manterAtivos) {
    const alterados = [];
    [...document.body.children].forEach((filho) => {
      if (manterAtivos.includes(filho) || filho.tagName === 'SCRIPT' || filho.inert) return;
      filho.inert = true;
      alterados.push(filho);
    });
    return () => alterados.forEach((filho) => { filho.inert = false; });
  }

  // Escape fica bloqueado enquanto uma camada obrigatória está aberta (carregamento em curso
  // ou explicação do erro). O ouvinte fica na fase de captura, antes dos outros da página.
  // Na tela de falha da geração, Escape equivale a "Fechar".
  let explicacaoAberta = false;
  window.addEventListener('keydown', (evento) => {
    if (evento.key !== 'Escape') return;
    // Com o minijogo aberto durante a espera, o Esc fecha o jogo (a geração continua).
    if (app.minijogo && app.minijogo.estado().aberto && !explicacaoAberta) return;
    const geracaoEmCurso = carregamento._ativo && !carregamento._emErro;
    if (!geracaoEmCurso && !explicacaoAberta && !carregamento._emErro) return;
    evento.preventDefault();
    evento.stopImmediatePropagation();
    if (carregamento._emErro && !explicacaoAberta) carregamento._desistir();
  }, true);

  /* ---------- Carregamento ao gerar atividade ---------- */
  const carregamento = {
    _ativo: false,
    _emErro: false,
    _desbloquear: null,
    _focoAnterior: null,
    _aoTentar: null,
    _aoDesistir: null,
    _aoCancelar: null,
    _inicio: 0,
    _relogio: null,

    ativo() { return this._ativo; },

    // Mensagens honestas, trocadas pelo tempo que já passou (sem porcentagem inventada).
    _acompanhar() {
      clearInterval(this._relogio);
      this._inicio = performance.now();
      const etapa = $('etapa-gerando');
      let ultima = null;
      const atualizar = () => {
        const passou = performance.now() - this._inicio;
        const atual = ETAPAS_GERACAO.find((e) => passou < e.ate);
        if (etapa && atual && atual.texto !== ultima) {
          ultima = atual.texto;
          etapa.classList.remove('trocando');
          void etapa.offsetWidth;
          etapa.classList.add('trocando');
          etapa.textContent = atual.texto;
        }
        // Com o minijogo aberto, a camada fica escondida (a geração continua por trás).
        const jogando = Boolean(app.minijogo && app.minijogo.estado().aberto);
        $('camada-gerando').classList.toggle('minimizada', jogando && !this._emErro);
      };
      atualizar();
      this._relogio = setInterval(atualizar, 400);
    },

    iniciar({ titulo = 'Gerando sua atividade…', texto = 'A inteligência artificial está preparando as questões. Isso pode levar alguns segundos.' } = {}) {
      const camada = $('camada-gerando');
      $('titulo-gerando').textContent = titulo;
      $('texto-gerando').textContent = texto;
      $('estado-carregando-gerando').hidden = false;
      $('estado-erro-gerando').hidden = true;
      camada.classList.remove('saindo');
      this._emErro = false;
      this._aoTentar = null;
      this._aoDesistir = null;
      this._acompanhar();
      if (this._ativo) { $('cartao-gerando').focus({ preventScroll: true }); return; }
      this._ativo = true;
      this._focoAnterior = document.activeElement;
      camada.hidden = false;
      document.body.classList.add('gerando-atividade');
      this._desbloquear = bloquearFundo([camada, $('aviso-rapido')]);
      $('cartao-gerando').focus({ preventScroll: true });
    },

    // Mostra a falha dentro da própria camada, com "Tentar novamente" e "Fechar".
    falhar(mensagem, aoTentarDeNovo, aoDesistir) {
      clearInterval(this._relogio);
      $('camada-gerando').classList.remove('minimizada');
      $('estado-carregando-gerando').hidden = true;
      $('estado-erro-gerando').hidden = false;
      $('mensagem-erro-gerando').textContent = mensagem || 'Não foi possível gerar a atividade.';
      this._emErro = true;
      this._aoTentar = aoTentarDeNovo;
      this._aoDesistir = aoDesistir;
      $('tentar-gerar-novamente').focus({ preventScroll: true });
    },

    _tentar() {
      const acao = this._aoTentar;
      this._aoTentar = null; this._aoDesistir = null;
      if (acao) acao();
    },

    _desistir() {
      const acao = this._aoDesistir;
      this._aoTentar = null; this._aoDesistir = null;
      this.encerrar();
      if (acao) acao();
    },

    encerrar() {
      if (!this._ativo) return;
      clearInterval(this._relogio);
      this._aoCancelar = null;
      const camada = $('camada-gerando');
      camada.classList.remove('minimizada');
      this._emErro = false;
      this._ativo = false;
      if (this._desbloquear) this._desbloquear();
      this._desbloquear = null;
      document.body.classList.remove('gerando-atividade');
      const focoAnterior = this._focoAnterior;
      this._focoAnterior = null;
      if (menosMovimento()) {
        camada.hidden = true;
      } else {
        camada.classList.add('saindo');
        setTimeout(() => { if (!this._ativo) { camada.hidden = true; camada.classList.remove('saindo'); } }, 220);
      }
      if (focoAnterior && document.contains(focoAnterior) && !focoAnterior.closest('[inert]')) {
        focoAnterior.focus({ preventScroll: true });
      }
    },
  };

  // Executa uma geração com a camada de carregamento. A camada só sai quando a tarefa termina
  // de verdade. Em falha, mostra a mensagem com "Tentar novamente".
  // A tarefa recebe um AbortSignal: "Cancelar" e o prazo de 95 s abortam o pedido.
  // Devolve true se gerou, false se o aluno desistiu ou cancelou.
  function gerarComCarregamento(tarefa, opcoes = {}) {
    return new Promise((resolver, rejeitar) => {
      const tentar = async () => {
        carregamento.iniciar(opcoes);
        const controle = new AbortController();
        const prazo = setTimeout(() => controle.abort(new DOMException('Tempo esgotado', 'TimeoutError')), PRAZO_GERACAO_MS);
        let cancelado = false;
        carregamento._aoCancelar = () => { cancelado = true; controle.abort(); };
        try {
          await tarefa(controle.signal);
          clearTimeout(prazo);
          const jogando = Boolean(app.minijogo && app.minijogo.estado().aberto);
          carregamento.encerrar();
          if (jogando) avisarDesafioPronto();
          resolver(true);
        } catch (erro) {
          clearTimeout(prazo);
          if (cancelado) {
            carregamento.encerrar();
            if (app.avisos) {
              app.avisos.mostrar('Geração cancelada. Se o desafio ficar pronto mesmo assim, ele aparece em "Continuar desafio".');
            }
            resolver(false);
            return;
          }
          if (erro && erro.status === 401) { carregamento.encerrar(); rejeitar(erro); return; }
          const mensagem = erro && erro.name === 'AbortError'
            ? 'A geração demorou mais que o esperado. Tente de novo; se o desafio ficar pronto, ele aparece em "Continuar desafio".'
            : erro && erro.message;
          if (erro && erro.esperaAte && app.geracao) app.geracao.aguardarAte(erro.esperaAte);
          carregamento.falhar(mensagem, tentar, () => resolver(false));
        }
      };
      tentar();
    });
  }

  // Desafio pronto com o minijogo aberto: aviso discreto, sem fechar o jogo à força.
  function avisarDesafioPronto() {
    if (app.minijogo && app.minijogo.pausar) app.minijogo.pausar();
    if (!app.avisos) return;
    app.avisos.mostrar('Seu desafio está pronto!', {
      duracao: 12000,
      acao: { rotulo: 'Abrir', executar: () => app.minijogo && app.minijogo.fechar() },
    });
  }

  // Os botões da tela de falha existem uma vez só no HTML; os ouvintes também.
  document.addEventListener('DOMContentLoaded', () => {
    $('tentar-gerar-novamente').addEventListener('click', () => carregamento._tentar());
    $('fechar-erro-gerando').addEventListener('click', () => carregamento._desistir());
    const cancelar = $('cancelar-gerando');
    if (cancelar) cancelar.addEventListener('click', () => carregamento._aoCancelar && carregamento._aoCancelar());
    const jogar = $('jogar-enquanto-espera');
    if (jogar) {
      jogar.addEventListener('click', () => {
        if (!app.minijogo) return;
        app.minijogo.abrir();
        // A janela do jogo pode ter ficado inerte pelo bloqueio do fundo.
        const janela = $('janela-minijogo');
        if (janela) janela.inert = false;
        $('camada-gerando').classList.add('minimizada');
      });
    }
  });

  /* ---------- Explicação do erro ---------- */
  // Mostra o painel sobre a questão e resolve quando o tempo acaba ou o aluno toca em "Continuar".
  // Rejeita com FluxoCancelado se o sinal for abortado.
  // Passar o mouse sobre o cartão ou dar foco a ele pausa a contagem; ao sair, ela continua de onde parou.
  // `dados.acoes` (opcional): {explicarDeNovo, reportar} para os botões extras do cartão.
  let explicacaoAtual = null;

  async function mostrarExplicacaoErro(dados, sinal) {
    const janela = $('janela-explicacao');
    const cartao = $('cartao-explicacao');
    const barra = $('barra-tempo-explicacao');
    const progresso = $('progresso-tempo-explicacao');
    const segundos = $('segundos-explicacao');
    const aviso = janela.querySelector('.aviso-tempo-explicacao');
    const botaoPausa = $('pausar-explicacao');
    const botaoSeguir = $('continuar-explicacao');
    const extra = $('explicacao-extra');
    const total = tempoDeLeitura();
    const manual = total === null;

    if (app.textoComCodigo) app.textoComCodigo($('enunciado-explicacao'), dados.enunciado || '');
    else $('enunciado-explicacao').textContent = dados.enunciado || '';
    $('letra-marcada-explicacao').textContent = dados.letraMarcada;
    $('texto-marcado-explicacao').textContent = dados.textoMarcado || '';
    $('letra-correta-explicacao').textContent = dados.letraCorreta;
    $('texto-correto-explicacao').textContent = dados.textoCorreto || '';
    $('titulo-raciocinio-explicacao').textContent = `Por que a resposta certa é ${dados.letraCorreta}`;
    $('texto-explicacao').textContent = dados.explicacao
      || 'Esta questão não trouxe uma explicação. Compare a sua alternativa com a correta e releia o enunciado com atenção.';
    $('pontos-explicacao').textContent = dados.textoPontos || '';
    $('pontos-explicacao').hidden = !dados.textoPontos;
    if (extra) { extra.hidden = true; extra.textContent = ''; }

    const acoes = dados.acoes || {};
    const botaoOutroJeito = $('explicar-de-novo');
    const botaoReportar = $('reportar-explicacao');
    if (botaoOutroJeito) botaoOutroJeito.hidden = !acoes.explicarDeNovo;
    if (botaoReportar) botaoReportar.hidden = !acoes.reportar;

    aviso.hidden = manual;
    progresso.hidden = manual;
    if (botaoPausa) botaoPausa.hidden = manual;
    if (botaoSeguir) botaoSeguir.innerHTML = manual ? 'Continuar <span aria-hidden="true">→</span>' : 'Continuar agora <span aria-hidden="true">→</span>';
    cartao.classList.toggle('modo-manual', manual);
    if (!manual) {
      barra.style.transform = 'scaleX(1)';
      segundos.textContent = String(Math.ceil(total / 1000));
      progresso.setAttribute('aria-valuemax', String(total / 1000));
      progresso.setAttribute('aria-valuenow', String(total / 1000));
    }

    const quiz = $('janela-quiz');
    const quizEstavaInerte = quiz.inert;
    quiz.inert = true; // a questão fica visível ao fundo, mas sem interação
    explicacaoAberta = true;
    janela.hidden = false;

    let quadro = null;
    const removedores = [];
    let restante = total;
    let marco = performance.now();
    let pausadoPeloAluno = false;
    let pausasDeLeitura = 0; // mouse em cima, foco ou explicação extra aberta
    let ultimoSegundo = null;
    let terminou = false;
    let aoConcluir = null;   // ligado quando a contagem começa
    let pedidoAntecipado = false;

    const limpar = () => {
      if (quadro) cancelAnimationFrame(quadro);
      quadro = null;
      removedores.forEach((remover) => remover());
      explicacaoAberta = false;
      explicacaoAtual = null;
      janela.hidden = true;
      quiz.inert = quizEstavaInerte;
    };
    const correndo = () => !manual && !pausadoPeloAluno && pausasDeLeitura === 0;
    const atualizarPausa = () => {
      if (!botaoPausa) return;
      botaoPausa.innerHTML = pausadoPeloAluno
        ? '<i class="fa-solid fa-play" aria-hidden="true"></i> Continuar contagem'
        : '<i class="fa-solid fa-pause" aria-hidden="true"></i> Pausar';
      botaoPausa.setAttribute('aria-pressed', String(pausadoPeloAluno));
      cartao.classList.toggle('pausado', !correndo() && !manual);
    };
    // "Continuar" antes de a contagem começar fica guardado e vale assim que ela começar.
    const seguir = () => { if (aoConcluir) aoConcluir(); else pedidoAntecipado = true; };
    const ouvir = (alvo, evento, funcao) => {
      if (!alvo) return;
      alvo.addEventListener(evento, funcao);
      removedores.push(() => alvo.removeEventListener(evento, funcao));
    };
    // Os controles valem desde que o cartão aparece (antes mesmo de a contagem começar).
    ouvir(botaoPausa, 'click', () => { pausadoPeloAluno = !pausadoPeloAluno; atualizarPausa(); });
    ouvir(botaoSeguir, 'click', seguir);
    // Mouse em cima pausa, mas só com movimento de verdade: o cartão surgindo sob um cursor parado
    // não conta (senão o tempo padrão de 7,6 s mudaria sem o aluno fazer nada).
    let mouseDentro = false;
    ouvir(cartao, 'pointermove', (evento) => {
      if (mouseDentro || evento.pointerType !== 'mouse' || (!evento.movementX && !evento.movementY)) return;
      mouseDentro = true;
      pausasDeLeitura += 1;
      atualizarPausa();
    });
    ouvir(cartao, 'pointerleave', () => {
      if (!mouseDentro) return;
      mouseDentro = false;
      pausasDeLeitura = Math.max(0, pausasDeLeitura - 1);
      atualizarPausa();
    });
    ouvir(cartao, 'focusin', (evento) => { if (evento.target !== cartao) { pausasDeLeitura += 1; atualizarPausa(); } });
    ouvir(cartao, 'focusout', (evento) => { if (evento.target !== cartao) { pausasDeLeitura = Math.max(0, pausasDeLeitura - 1); atualizarPausa(); } });
    ouvir(cartao, 'keydown', (evento) => {
      if (evento.key === 'Enter' && (evento.target === cartao || evento.target === botaoSeguir)) {
        evento.preventDefault();
        seguir();
      }
    });
    ouvir(botaoOutroJeito, 'click', () => acoes.explicarDeNovo && acoes.explicarDeNovo(explicacaoAtual));
    ouvir(botaoReportar, 'click', () => acoes.reportar && acoes.reportar(explicacaoAtual));
    // Usado pela explicação extra e pela denúncia: a contagem para enquanto estão abertas.
    explicacaoAtual = {
      pausar() { pausasDeLeitura += 1; atualizarPausa(); },
      retomar() { pausasDeLeitura = Math.max(0, pausasDeLeitura - 1); atualizarPausa(); },
      mostrarExtra(texto) { if (extra) { extra.textContent = texto; extra.hidden = false; } },
    };
    atualizarPausa();

    try {
      // A contagem só começa com o painel pintado e com a animação de entrada terminada.
      await depoisDePintar(sinal);
      if (!menosMovimento()) await esperar(260, sinal);
      if (document.activeElement === document.body || !cartao.contains(document.activeElement)) cartao.focus({ preventScroll: true });
      verificar(sinal);
    } catch (erro) {
      limpar();
      throw erro;
    }

    return new Promise((resolver, rejeitar) => {
      const pintar = (agora) => {
        if (correndo()) restante = Math.max(0, restante - (agora - marco));
        marco = agora;
        barra.style.transform = `scaleX(${(restante / total).toFixed(4)})`;
        const s = Math.ceil(restante / 1000);
        if (s !== ultimoSegundo) {
          ultimoSegundo = s;
          segundos.textContent = String(s);
          progresso.setAttribute('aria-valuenow', (restante / 1000).toFixed(1));
        }
        if (restante <= 0) { concluir(); return; }
        quadro = requestAnimationFrame(pintar);
      };
      const concluir = () => {
        if (terminou) return;
        terminou = true;
        sinal && sinal.removeEventListener('abort', aoAbortar);
        barra.style.transform = 'scaleX(0)';
        limpar();
        resolver();
      };
      const aoAbortar = () => { if (terminou) return; terminou = true; limpar(); rejeitar(new FluxoCancelado()); };
      sinal && sinal.addEventListener('abort', aoAbortar, { once: true });
      aoConcluir = concluir;
      if (pedidoAntecipado) { concluir(); return; }
      marco = performance.now();
      if (!manual) quadro = requestAnimationFrame(pintar);
    });
  }

  // Depois de um acerto: com o avanço automático e explicação curta, segue em 1,3 s (como antes).
  // Senão, mostra "Continuar" (ou Enter) e espera o aluno.
  function aguardarAcerto({ explicacao = '', botao = null } = {}, sinal) {
    const automatico = preferencia('avanco_automatico', true) !== false
      && preferencia('tempo_explicacao', 'padrao') === 'padrao'
      && String(explicacao || '').length <= LIMITE_EXPLICACAO_CURTA;
    if (automatico || !botao) return esperar(TEMPO_ACERTO_MS, sinal);
    return new Promise((resolver, rejeitar) => {
      if (sinal && sinal.aborted) { rejeitar(new FluxoCancelado()); return; }
      botao.hidden = false;
      botao.disabled = false;
      botao.focus({ preventScroll: true });
      const terminar = (erro) => {
        botao.hidden = true;
        botao.removeEventListener('click', aoClicar);
        document.removeEventListener('keydown', aoTeclar, true);
        sinal && sinal.removeEventListener('abort', aoAbortar);
        if (erro) rejeitar(erro); else resolver();
      };
      const aoClicar = () => terminar();
      const aoTeclar = (evento) => {
        if (evento.key !== 'Enter' || evento.repeat) return;
        evento.preventDefault();
        evento.stopPropagation();
        terminar();
      };
      const aoAbortar = () => terminar(new FluxoCancelado());
      botao.addEventListener('click', aoClicar);
      document.addEventListener('keydown', aoTeclar, true);
      sinal && sinal.addEventListener('abort', aoAbortar, { once: true });
    });
  }

  /* ---------- Avanço no caminho ---------- */
  const ease = (t) => (t < 0.5 ? 4 * t * t * t : 1 - Math.pow(-2 * t + 2, 3) / 2);
  const bezier = (a, c, b, t) => ({
    x: (1 - t) * (1 - t) * a.x + 2 * (1 - t) * t * c.x + t * t * b.x,
    y: (1 - t) * (1 - t) * a.y + 2 * (1 - t) * t * c.y + t * t * b.y,
  });

  // Anima o trecho `segmento` (da bolinha `segmento` até a seguinte):
  // os pedaços da trilha mudam de cor em sequência, um marcador percorre a curva
  // e a área rola junto quando a próxima bolinha está fora da tela.
  function animarTrecho({ area, trilha, de, controle, ate, segmento, duracao = 950 }, sinal) {
    const pedacos = [...trilha.querySelectorAll(`.camada-trilha:not(.camada-trilha-sombra) .trecho-trilha[data-segmento="${segmento}"]`)];
    const rolagemInicial = { x: area.scrollLeft, y: area.scrollTop };
    const margem = 120;
    const alvo = {
      x: Math.min(Math.max(0, ate.x - area.clientWidth / 2), Math.max(0, area.scrollWidth - area.clientWidth)),
      y: Math.min(Math.max(0, ate.y - area.clientHeight / 2), Math.max(0, area.scrollHeight - area.clientHeight)),
    };
    const visivelX = ate.x - margem >= area.scrollLeft && ate.x + margem <= area.scrollLeft + area.clientWidth;
    const visivelY = ate.y - margem >= area.scrollTop && ate.y + margem <= area.scrollTop + area.clientHeight;
    const rolar = { x: !visivelX, y: !visivelY };

    if (menosMovimento()) {
      pedacos.forEach((p) => p.classList.add('feito'));
      if (rolar.x) area.scrollLeft = alvo.x;
      if (rolar.y) area.scrollTop = alvo.y;
      return esperar(250, sinal);
    }

    const marcador = document.createElement('span');
    marcador.className = 'marcador-avanco';
    marcador.setAttribute('aria-hidden', 'true');
    trilha.appendChild(marcador);

    return new Promise((resolver, rejeitar) => {
      let quadro = null;
      const inicio = performance.now();
      const limpar = () => { if (quadro) cancelAnimationFrame(quadro); marcador.remove(); };
      const aoAbortar = () => { limpar(); rejeitar(new FluxoCancelado()); };
      sinal && sinal.addEventListener('abort', aoAbortar, { once: true });
      const passo = (agora) => {
        const t = Math.min(1, (agora - inicio) / duracao);
        const k = ease(t);
        const ponto = bezier(de, controle, ate, k);
        marcador.style.left = `${ponto.x}px`;
        marcador.style.top = `${ponto.y}px`;
        const pintados = Math.round(k * pedacos.length);
        for (let i = 0; i < pintados; i += 1) pedacos[i].classList.add('feito');
        if (rolar.x) area.scrollLeft = rolagemInicial.x + (alvo.x - rolagemInicial.x) * k;
        if (rolar.y) area.scrollTop = rolagemInicial.y + (alvo.y - rolagemInicial.y) * k;
        if (t < 1) { quadro = requestAnimationFrame(passo); return; }
        sinal && sinal.removeEventListener('abort', aoAbortar);
        marcador.classList.add('chegou');
        setTimeout(() => marcador.remove(), 400);
        resolver();
      };
      quadro = requestAnimationFrame(passo);
    });
  }

  // Fecha uma janela com uma transição curta (ou na hora, com movimento reduzido).
  async function fecharComTransicao(janela, sinal) {
    if (janela.hidden) return;
    if (menosMovimento()) { janela.hidden = true; return; }
    janela.classList.add('fechando');
    try {
      await esperar(240, sinal);
    } finally {
      janela.classList.remove('fechando');
    }
    janela.hidden = true;
  }

  window.FluxoAtividade = {
    TEMPO_EXPLICACAO_MS,
    TEMPO_EXPLICACAO_LONGO_MS,
    TEMPO_ACERTO_MS,
    PRAZO_GERACAO_MS,
    aguardarAcerto,
    tempoDeLeitura,
    explicacaoAtual: () => explicacaoAtual,
    FluxoCancelado,
    foiCancelado,
    esperar,
    verificar,
    menosMovimento,
    carregamento,
    gerarComCarregamento,
    mostrarExplicacaoErro,
    animarTrecho,
    fecharComTransicao,
  };
})();
