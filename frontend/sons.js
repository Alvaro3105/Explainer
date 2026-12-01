/*
 * Sons do ExplAIner, todos feitos na hora com Web Audio (nenhum arquivo de áudio, nada de fora).
 * Uso: ExplAIner.sons.tocar('fanfarra').
 * - Respeita a preferência "Efeitos sonoros" (desligada = nenhum som e nenhum AudioContext criado).
 * - Respeita o "Volume dos sons" (baixo, médio, alto); o pico fica perto de 0,18 no volume alto.
 * - Não toca com a aba escondida.
 */
(function () {
  'use strict';

  const app = (window.ExplAIner = window.ExplAIner || {});
  const PICO = 0.18;
  const FATOR_VOLUME = { baixo: 0.35, medio: 0.65, alto: 1 };

  let contexto = null;
  let saida = null;

  function ligado() {
    const preferencias = app.preferencias;
    return !preferencias || preferencias.ler('sons') !== false;
  }

  function fator() {
    const escolha = app.preferencias ? app.preferencias.ler('volume') : 'medio';
    return FATOR_VOLUME[escolha] ?? FATOR_VOLUME.medio;
  }

  function obterContexto() {
    if (!ligado() || document.hidden) return null;
    try {
      const Classe = window.AudioContext || window.webkitAudioContext;
      if (!Classe) return null;
      if (!contexto) {
        contexto = new Classe();
        // Compressor na saída: vários sons juntos não estouram.
        saida = contexto.createDynamicsCompressor();
        saida.threshold.value = -14;
        saida.ratio.value = 6;
        saida.connect(contexto.destination);
      }
      if (contexto.state === 'suspended') contexto.resume();
      return contexto;
    } catch (_) { return null; }
  }

  // Uma nota com ataque e queda suaves. "volume" vai de 0 a 1 e é multiplicado pelo pico e pela preferência.
  function nota(ctx, frequencia, inicio, duracao, { tipo = 'triangle', volume = 1, ate = null } = {}) {
    const agora = ctx.currentTime + inicio;
    const osc = ctx.createOscillator();
    const ganho = ctx.createGain();
    const alvo = Math.max(0.0002, PICO * fator() * volume);
    osc.type = tipo;
    osc.frequency.setValueAtTime(frequencia, agora);
    if (ate) osc.frequency.exponentialRampToValueAtTime(ate, agora + duracao * 0.8);
    ganho.gain.setValueAtTime(0.0001, agora);
    ganho.gain.exponentialRampToValueAtTime(alvo, agora + 0.015);
    ganho.gain.exponentialRampToValueAtTime(0.0001, agora + duracao);
    osc.connect(ganho).connect(saida);
    osc.start(agora);
    osc.stop(agora + duracao + 0.05);
  }

  // Acorde: várias notas ao mesmo tempo, mais baixas para somar sem distorcer.
  function acorde(ctx, frequencias, inicio, duracao, opcoes = {}) {
    frequencias.forEach((f) => nota(ctx, f, inicio, duracao, { volume: 0.55, ...opcoes }));
  }

  // Chiado curto de "tarol" para dar corpo às fanfarras.
  function caixa(ctx, inicio, duracao = 0.12, volume = 0.5) {
    const tamanho = Math.floor(ctx.sampleRate * duracao);
    const buffer = ctx.createBuffer(1, tamanho, ctx.sampleRate);
    const dados = buffer.getChannelData(0);
    for (let i = 0; i < tamanho; i += 1) dados[i] = (Math.random() * 2 - 1) * (1 - i / tamanho);
    const fonte = ctx.createBufferSource();
    const filtro = ctx.createBiquadFilter();
    const ganho = ctx.createGain();
    filtro.type = 'highpass';
    filtro.frequency.value = 1800;
    ganho.gain.value = PICO * fator() * volume;
    fonte.buffer = buffer;
    fonte.connect(filtro).connect(ganho).connect(saida);
    fonte.start(ctx.currentTime + inicio);
  }

  const SONS = {
    // Tique de contagem de pontos.
    tic(ctx) { nota(ctx, 1320, 0, 0.05, { tipo: 'square', volume: 0.25 }); },
    // "Plim" do total.
    plim(ctx) { nota(ctx, 1568, 0, 0.35, { volume: 0.7 }); nota(ctx, 2093, 0.06, 0.4, { volume: 0.45 }); },
    // Fase aprovada.
    fanfarra_curta(ctx) { [523, 659, 784].forEach((f, i) => nota(ctx, f, i * 0.1, 0.3, { volume: 0.8 })); },
    // Fase com ótimo desempenho.
    fanfarra(ctx) {
      [523, 659, 784, 1047].forEach((f, i) => nota(ctx, f, i * 0.09, 0.28, { volume: 0.8 }));
      acorde(ctx, [523, 659, 784, 1047], 0.4, 0.6);
      caixa(ctx, 0.4);
    },
    // Fase perfeita ou sequência de 5.
    fanfarra_completa(ctx) {
      [392, 523, 659, 784].forEach((f, i) => nota(ctx, f, i * 0.08, 0.22, { tipo: 'square', volume: 0.35 }));
      caixa(ctx, 0.32, 0.1, 0.4);
      caixa(ctx, 0.42, 0.1, 0.4);
      acorde(ctx, [523, 659, 784, 1047], 0.5, 0.9);
      nota(ctx, 1319, 0.6, 0.7, { volume: 0.6 });
    },
    // Jornada inteira concluída.
    vitoria_jornada(ctx) {
      nota(ctx, 330, 0, 0.9, { tipo: 'sawtooth', volume: 0.25, ate: 880 });
      [523, 659, 784, 1047, 784, 1047, 1319].forEach((f, i) => nota(ctx, f, 0.2 + i * 0.12, 0.35, { volume: 0.8 }));
      [0.2, 0.44, 0.68, 0.92].forEach((t) => caixa(ctx, t, 0.09, 0.35));
      acorde(ctx, [523, 659, 784, 1047, 1319], 1.1, 1.3);
    },
    // Fase não aprovada: som gentil, que convida a tentar de novo.
    encorajar(ctx) { nota(ctx, 392, 0, 0.25, { volume: 0.6 }); nota(ctx, 523, 0.18, 0.4, { volume: 0.6 }); },
  };

  function tocar(nome) {
    const som = SONS[nome];
    if (!som) return false;
    const ctx = obterContexto();
    if (!ctx) return false;
    try { som(ctx); return true; } catch (_) { return false; }
  }

  // Silencia o que está tocando (usado quando o aluno pula a comemoração).
  function silenciar() {
    if (!contexto || !saida) return;
    try {
      saida.disconnect();
      saida = contexto.createDynamicsCompressor();
      saida.threshold.value = -14;
      saida.ratio.value = 6;
      saida.connect(contexto.destination);
    } catch (_) { /* nada a fazer */ }
  }

  app.sons = { tocar, silenciar, ligado, nomes: Object.keys(SONS) };
})();
