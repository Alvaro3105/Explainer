/*
 * Comemoração da missão concluída, em níveis:
 *   aprovado  -> medalha cai, pontos contam, fanfarra curta
 *   otimo     -> + confete em uma onda e "+N" voando até o contador
 *   perfeito  -> + carimbo "PERFEITO!", confete em duas ondas com estrelas, fanfarra completa
 *   sequencia -> confete com estrelas e fanfarra completa (5 desafios seguidos)
 *   jornada   -> tudo, mais o foguete subindo e a vitória da jornada
 * O carimbo "PERFEITO!" aparece em qualquer nível quando a fase não teve erro.
 * Regras: clique, Esc ou Enter pulam a animação; os botões ficam travados no máximo 600 ms;
 * movimento reduzido = sem confete e sem voo (os valores aparecem prontos); som só com a preferência ligada.
 * Todo texto entra por textContent.
 */
(function () {
  'use strict';

  const app = (window.ExplAIner = window.ExplAIner || {});
  const $ = (id) => document.getElementById(id);
  const TRAVA_MAXIMA_MS = 600;
  const LIMITE_CONFETE = 170;
  const LIMITE_CONFETE_PEQUENO = 60;
  const CORES = ['#D1DC5A', '#33B4BD', '#7C79FF', '#FF8918', '#FEC701', '#EA2B2B', '#F6F9FC'];
  const SOM_DO_NIVEL = {
    aprovado: 'fanfarra_curta', otimo: 'fanfarra', perfeito: 'fanfarra_completa',
    sequencia: 'fanfarra_completa', jornada: 'vitoria_jornada',
  };

  let atual = null;   // comemoração em andamento: { temporizadores, pular }

  const tocar = (nome) => (app.sons ? app.sons.tocar(nome) : false);
  const menosMovimento = () => (app.menosMovimento ? app.menosMovimento() : false);

  function anunciar(texto) {
    let regiao = $('anuncio-comemoracao');
    if (!regiao) {
      regiao = document.createElement('div');
      regiao.id = 'anuncio-comemoracao';
      regiao.className = 'so-leitor-de-tela';
      regiao.setAttribute('aria-live', 'polite');
      regiao.setAttribute('role', 'status');
      document.body.appendChild(regiao);
    }
    regiao.textContent = '';
    setTimeout(() => { regiao.textContent = texto; }, 50);
  }

  function limiteDeConfete() {
    const pequeno = window.innerWidth < 420 || document.body.classList.contains('texto-grande');
    return pequeno ? LIMITE_CONFETE_PEQUENO : LIMITE_CONFETE;
  }

  // Confete que estoura do cartão: retângulos, bolinhas e estrelas, com giro 3D.
  function confete({ quantidade = 120, origem = null, atraso = 0, estrelas = false } = {}) {
    if (menosMovimento()) return 0;
    const camada = $('camada-comemoracao');
    if (!camada) return 0;
    const jaNaTela = camada.querySelectorAll('.peca-confete').length;
    const total = Math.max(0, Math.min(quantidade, limiteDeConfete() - jaNaTela));
    const caixa = origem ? origem.getBoundingClientRect() : null;
    const x0 = caixa ? caixa.left + caixa.width / 2 : window.innerWidth / 2;
    const y0 = caixa ? caixa.top + Math.min(caixa.height / 3, 160) : window.innerHeight / 3;
    for (let i = 0; i < total; i += 1) {
      const peca = document.createElement('i');
      const sorte = Math.random();
      const forma = estrelas && sorte < 0.25 ? ' estrela' : sorte < 0.5 ? ' redondo' : '';
      peca.className = `peca-confete explosao${forma}`;
      const angulo = Math.random() * Math.PI * 2;
      const forca = 140 + Math.random() * 260;
      peca.style.left = `${x0}px`;
      peca.style.top = `${y0}px`;
      peca.style.setProperty('--cor', CORES[i % CORES.length]);
      peca.style.setProperty('--largura', `${7 + Math.random() * 8}px`);
      peca.style.setProperty('--altura', `${10 + Math.random() * 12}px`);
      peca.style.setProperty('--duracao', `${2.4 + Math.random() * 1.8}s`);
      peca.style.setProperty('--atraso', `${atraso + Math.random() * 0.25}s`);
      peca.style.setProperty('--sx', `${Math.cos(angulo) * forca}px`);
      peca.style.setProperty('--sy', `${Math.sin(angulo) * forca - 160}px`);
      peca.style.setProperty('--giro', `${360 + Math.random() * 900}deg`);
      peca.style.setProperty('--giro3d', `${180 + Math.random() * 540}deg`);
      peca.addEventListener('animationend', () => peca.remove());
      camada.appendChild(peca);
    }
    return total;
  }

  // "+N" que sai dos pontos ganhos e voa até o contador do topo.
  function voarPontos(valor, de, para) {
    if (!de || !para || menosMovimento() || !(valor > 0)) return;
    const a = de.getBoundingClientRect();
    const b = para.getBoundingClientRect();
    const voo = document.createElement('span');
    voo.className = 'pontos-voando';
    voo.textContent = `+${valor}`;
    voo.style.left = `${a.left + a.width / 2}px`;
    voo.style.top = `${a.top}px`;
    document.body.appendChild(voo);
    const dx = b.left + b.width / 2 - (a.left + a.width / 2);
    const dy = b.top - a.top;
    const animacao = voo.animate([
      { transform: 'translate(-50%, 0) scale(1)', opacity: 1 },
      { transform: `translate(calc(-50% + ${dx * 0.4}px), ${dy * 0.4 - 40}px) scale(1.25)`, opacity: 1, offset: 0.45 },
      { transform: `translate(calc(-50% + ${dx}px), ${dy}px) scale(.6)`, opacity: 0.2 },
    ], { duration: 900, easing: 'cubic-bezier(.3,.7,.4,1)' });
    animacao.onfinish = () => {
      voo.remove();
      para.classList.remove('contador-pulou');
      void para.offsetWidth;
      para.classList.add('contador-pulou');
      tocar('plim');
    };
  }

  function foguete() {
    if (menosMovimento()) return;
    const camada = $('camada-comemoracao');
    const item = document.createElement('span');
    item.className = 'foguete-jornada';
    item.textContent = '🚀';
    item.addEventListener('animationend', () => item.remove());
    camada.appendChild(item);
  }

  function carimbo(cartao) {
    if (!cartao) return null;
    let marca = cartao.querySelector('.carimbo-perfeito');
    if (!marca) {
      marca = document.createElement('div');
      marca.className = 'carimbo-perfeito';
      marca.setAttribute('aria-hidden', 'true');
      marca.textContent = 'PERFEITO!';
      cartao.appendChild(marca);
    }
    marca.classList.remove('carimbado');
    void marca.offsetWidth;
    marca.classList.add('carimbado');
    return marca;
  }

  function limparCartao(cartao) {
    if (!cartao) return;
    cartao.querySelectorAll('.carimbo-perfeito').forEach((el) => el.remove());
    cartao.querySelector('.medalha-resultado')?.classList.remove('medalha-caindo');
    cartao.classList.remove('comemorando');
  }

  function travarBotoes(cartao) {
    const botoes = [...cartao.querySelectorAll('.acoes-resultado button')].filter((b) => !b.disabled);
    botoes.forEach((b) => { b.disabled = true; b.dataset.travadoPelaFesta = '1'; });
    const soltar = () => botoes.forEach((b) => {
      if (b.dataset.travadoPelaFesta) { b.disabled = false; delete b.dataset.travadoPelaFesta; }
    });
    return { soltar, temporizador: setTimeout(soltar, TRAVA_MAXIMA_MS) };
  }

  function pular() {
    if (!atual) return;
    const { temporizadores, finalizar } = atual;
    temporizadores.forEach(clearTimeout);
    if (app.sons) app.sons.silenciar();
    finalizar();
  }

  /**
   * nivel: 'aprovado' | 'otimo' | 'perfeito' | 'sequencia' | 'jornada'
   * pontos: pontos ganhos na fase (só exibição: as regras de pontuação ficam no servidor)
   */
  function celebrar({ nivel = 'aprovado', pontos = 0, perfeito = false, cartao = $('resultado-quiz'), anuncio = '' } = {}) {
    if (atual) pular();
    limparCartao(cartao);
    if (!cartao) return;
    const temporizadores = [];
    const depois = (ms, funcao) => temporizadores.push(setTimeout(funcao, ms));
    const reduzido = menosMovimento();
    const comEstrelas = nivel !== 'aprovado' && nivel !== 'otimo';
    const trava = travarBotoes(cartao);
    const medalha = cartao.querySelector('.medalha-resultado');
    const totalPontos = $('pontos-resultado');

    let terminado = false;
    const finalizar = () => {
      if (terminado) return;
      terminado = true;
      clearTimeout(trava.temporizador);
      trava.soltar();
      cartao.classList.remove('comemorando');
      document.removeEventListener('keydown', aoTeclar, true);
      cartao.removeEventListener('click', aoClicar);
      atual = null;
    };
    const aoTeclar = (evento) => {
      if (evento.key !== 'Escape' && evento.key !== 'Enter') return;
      // A tecla só pula a festa: não fecha a tela nem aperta botão por engano.
      evento.preventDefault();
      evento.stopImmediatePropagation();
      pular();
    };
    const aoClicar = (evento) => {
      if (evento.target.closest('button, a, input')) return;
      pular();
    };
    atual = { temporizadores, finalizar };

    const semErros = perfeito || nivel === 'perfeito';
    if (semErros) carimbo(cartao);
    anunciar(anuncio || (semErros ? 'Perfeito! Você acertou todas as questões.' : 'Missão concluída!'));
    tocar(SOM_DO_NIVEL[nivel] || 'fanfarra_curta');
    if (app.vibrar) app.vibrar(nivel === 'aprovado' ? [40] : [40, 60, 80]);

    if (reduzido) { finalizar(); return; }

    cartao.classList.add('comemorando');
    document.addEventListener('keydown', aoTeclar, true);
    cartao.addEventListener('click', aoClicar);
    if (medalha) { void medalha.offsetWidth; medalha.classList.add('medalha-caindo'); }

    if (nivel !== 'aprovado') {
      depois(250, () => confete({ quantidade: comEstrelas ? 110 : 90, origem: cartao, estrelas: comEstrelas }));
      if (comEstrelas) depois(1100, () => confete({ quantidade: 80, origem: cartao, estrelas: true }));
      depois(700, () => voarPontos(pontos, totalPontos, $('total-xp-quiz')));
    }
    if (nivel === 'jornada') depois(400, foguete);
    depois(2600, finalizar);
  }

  // Contagem dos pontos: um tique por linha e um "plim" no fim (chamado por quem conta as linhas).
  // Nova questão aberta (ou fase reprovada depois): o carimbo da fase anterior sai.
  if (app.ouvir) app.ouvir('questao-aberta', () => { pular(); limparCartao($('resultado-quiz')); });

  app.comemoracao = { celebrar, pular, confete, tique: () => tocar('tic'), plim: () => tocar('plim') };
})();
