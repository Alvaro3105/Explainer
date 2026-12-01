/*
 * Peças usadas por vários arquivos da área do estudante:
 * - preferências do aluno (lidas do navegador na hora, para a primeira pintura, e depois da conta);
 * - fila única de avisos (um visível por vez, erros na frente);
 * - contagem animada de números, vibração e preso de foco em janelas.
 * Fica em window.ExplAIner, como o minijogo.
 */
(function () {
  'use strict';

  const app = (window.ExplAIner = window.ExplAIner || {});
  const CHAVE_PREFERENCIAS = 'explainer-preferencias-v1';
  const PADROES = {
    tema: 'escuro', sons: true, voz_comemoracao: true, movimento: 'sistema', avanco_automatico: true,
    tempo_explicacao: 'padrao', tamanho_texto: 'normal', vibracao: false, meta_diaria_questoes: 0,
    volume: 'medio',
  };

  function lerLocal() {
    try {
      const salvas = JSON.parse(localStorage.getItem(CHAVE_PREFERENCIAS) || '{}') || {};
      // O tema antigo continua valendo para quem ainda não tem preferências salvas.
      if (!salvas.tema && localStorage.getItem('explainer-theme-v4') === 'light') salvas.tema = 'claro';
      return { ...PADROES, ...salvas };
    } catch (_) { return { ...PADROES }; }
  }

  const ouvintes = new Set();
  const preferencias = {
    valores: lerLocal(),
    PADROES,
    ler(chave) { return chave in this.valores ? this.valores[chave] : PADROES[chave]; },
    aplicar(novos, { salvarLocal = true } = {}) {
      this.valores = { ...this.valores, ...novos };
      if (salvarLocal) {
        try {
          localStorage.setItem(CHAVE_PREFERENCIAS, JSON.stringify(this.valores));
          localStorage.setItem('explainer-theme-v4', this.valores.tema === 'claro' ? 'light' : 'dark');
        } catch (_) { /* sem armazenamento local */ }
      }
      aplicarNoDocumento(this.valores);
      ouvintes.forEach((funcao) => { try { funcao(this.valores); } catch (erro) { console.warn(erro); } });
    },
    aoMudar(funcao) { ouvintes.add(funcao); },
  };
  app.preferencias = preferencias;

  function aplicarNoDocumento(valores) {
    const corpo = document.body;
    if (!corpo) return;
    corpo.classList.toggle('tema-claro', valores.tema === 'claro');
    corpo.classList.toggle('movimento-reduzido', valores.movimento === 'reduzido');
    corpo.classList.toggle('movimento-completo', valores.movimento === 'completo');
    corpo.classList.toggle('texto-grande', valores.tamanho_texto === 'grande');
  }

  // Movimento reduzido vale pelo sistema OU pela escolha no app ("completo" ignora o sistema).
  function menosMovimento() {
    const escolha = preferencias.ler('movimento');
    if (escolha === 'reduzido') return true;
    if (escolha === 'completo') return false;
    return window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  }
  app.menosMovimento = menosMovimento;

  if (document.body) aplicarNoDocumento(preferencias.valores);
  else document.addEventListener('DOMContentLoaded', () => aplicarNoDocumento(preferencias.valores));

  /* ---------- Vibração (opcional) ---------- */
  app.vibrar = (padrao) => {
    if (!preferencias.ler('vibracao') || !('vibrate' in navigator)) return;
    try { navigator.vibrate(padrao); } catch (_) { /* aparelho sem vibração */ }
  };

  /* ---------- Contagem animada de números ---------- */
  const formatador = new Intl.NumberFormat('pt-BR');
  const animando = new WeakMap();
  app.contarAte = (alvo, valorFinal, { prefixo = '', sufixo = '' } = {}) => {
    if (!alvo) return;
    const fim = Number(valorFinal) || 0;
    const inicio = Number(String(alvo.dataset.valor ?? alvo.textContent).replace(/[^\d-]/g, '')) || 0;
    alvo.dataset.valor = String(fim);
    if (animando.has(alvo)) cancelAnimationFrame(animando.get(alvo));
    if (inicio === fim || menosMovimento() || document.hidden) {
      alvo.textContent = `${prefixo}${formatador.format(fim)}${sufixo}`;
      return;
    }
    const duracao = Math.min(900, 600 + Math.abs(fim - inicio) * 3);
    const comeco = performance.now();
    const passo = (agora) => {
      const t = Math.min(1, (agora - comeco) / duracao);
      const k = 1 - Math.pow(1 - t, 3);
      alvo.textContent = `${prefixo}${formatador.format(Math.round(inicio + (fim - inicio) * k))}${sufixo}`;
      if (t < 1) animando.set(alvo, requestAnimationFrame(passo));
      else animando.delete(alvo);
    };
    animando.set(alvo, requestAnimationFrame(passo));
  };

  // "+15" que sobe e some perto do contador.
  app.mostrarGanho = (alvo, pontos) => {
    if (!alvo || !pontos || menosMovimento()) return;
    const chip = document.createElement('span');
    chip.className = `ganho-flutuante${pontos < 0 ? ' negativo' : ''}`;
    chip.textContent = `${pontos > 0 ? '+' : '−'}${formatador.format(Math.abs(pontos))}`;
    chip.setAttribute('aria-hidden', 'true');
    alvo.style.position = alvo.style.position || 'relative';
    alvo.appendChild(chip);
    chip.addEventListener('animationend', () => chip.remove());
  };

  /* ---------- Fila de avisos ---------- */
  // Um aviso por vez. Erro passa na frente. Com mais avisos na fila, o atual fica no mínimo 1,4 s.
  const fila = [];
  let atual = null;
  let tempo = null;

  function caixa() { return document.getElementById('aviso-rapido'); }

  function mostrarProximo() {
    clearTimeout(tempo);
    const alvo = caixa();
    if (!alvo) return;
    atual = fila.shift() || null;
    if (!atual) { alvo.hidden = true; alvo.classList.remove('com-acao', 'erro'); return; }
    alvo.replaceChildren();
    const texto = document.createElement('span');
    texto.textContent = atual.mensagem;
    alvo.appendChild(texto);
    alvo.classList.toggle('erro', atual.tipo === 'erro');
    alvo.classList.toggle('com-acao', Boolean(atual.acao));
    if (atual.acao) {
      const botao = document.createElement('button');
      botao.type = 'button';
      botao.className = 'acao-aviso';
      botao.textContent = atual.acao.rotulo;
      botao.addEventListener('click', () => { const funcao = atual?.acao?.executar; esconder(); funcao && funcao(); });
      alvo.appendChild(botao);
    }
    alvo.hidden = false;
    atual.desde = performance.now();
    tempo = setTimeout(mostrarProximo, atual.duracao);
  }

  function esconder() {
    fila.length = 0;
    atual = null;
    clearTimeout(tempo);
    const alvo = caixa();
    if (alvo) { alvo.hidden = true; alvo.classList.remove('com-acao', 'erro'); }
  }

  app.avisos = {
    mostrar(mensagem, { tipo = 'info', duracao = 4400, acao = null, substituir = false } = {}) {
      const item = { mensagem: String(mensagem || ''), tipo, duracao, acao };
      if (substituir) fila.length = 0;
      if (tipo === 'erro') fila.unshift(item); else fila.push(item);
      if (fila.length > 4) fila.splice(1, fila.length - 4);
      if (!atual || substituir) { mostrarProximo(); return; }
      // Já tem aviso na tela: ele sai mais cedo para a fila andar.
      const passou = performance.now() - atual.desde;
      clearTimeout(tempo);
      tempo = setTimeout(mostrarProximo, Math.max(0, Math.min(atual.duracao, 1400) - passou));
    },
    esconder,
    atual: () => atual,
  };

  /* ---------- Foco preso em janelas ---------- */
  const SELETOR_FOCAVEL = 'button:not([disabled]), [href], input:not([disabled]), select:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex="-1"])';
  app.prenderFoco = (janela, evento) => {
    if (evento.key !== 'Tab' || !janela || janela.hidden) return;
    const focaveis = [...janela.querySelectorAll(SELETOR_FOCAVEL)].filter((el) => !el.closest('[hidden]') && el.offsetParent !== null);
    if (!focaveis.length) { evento.preventDefault(); return; }
    const primeiro = focaveis[0];
    const ultimo = focaveis[focaveis.length - 1];
    if (!janela.contains(document.activeElement)) { evento.preventDefault(); primeiro.focus(); return; }
    if (evento.shiftKey && document.activeElement === primeiro) { evento.preventDefault(); ultimo.focus(); }
    else if (!evento.shiftKey && document.activeElement === ultimo) { evento.preventDefault(); primeiro.focus(); }
  };

  // Janelas da página que prendem o foco (a do quiz, da explicação, de confirmação, termos e as novas).
  const JANELAS_COM_FOCO = ['janela-explicacao', 'janela-confirmar', 'janela-termos', 'janela-revisao', 'janela-denuncia',
    'janela-conquista', 'camada-gerando', 'janela-quiz', 'painel-config'];
  document.addEventListener('keydown', (evento) => {
    if (evento.key !== 'Tab') return;
    const aberta = JANELAS_COM_FOCO.map((id) => document.getElementById(id)).find((el) => el && !el.hidden && !el.inert);
    if (aberta) app.prenderFoco(aberta, evento);
  });

  /* ---------- Texto com trechos de código ---------- */
  // Enunciados das matérias técnicas trazem código entre crases triplas (```) e `código curto`.
  // Tudo vira nó de texto: nada vindo da IA passa por innerHTML.
  app.textoComCodigo = (alvo, texto) => {
    if (!alvo) return;
    const conteudo = String(texto || '');
    alvo.replaceChildren();
    if (!conteudo.includes('`')) { alvo.textContent = conteudo; return; }
    conteudo.split(/```/).forEach((parte, indice) => {
      if (indice % 2 === 1) {
        const linhas = parte.replace(/^[\w#+.-]*\n/, '').replace(/\n$/, '');
        const bloco = document.createElement('code');
        bloco.className = 'bloco-codigo';
        bloco.textContent = linhas;
        alvo.appendChild(bloco);
        return;
      }
      parte.split(/`([^`\n]+)`/).forEach((pedaco, posicao) => {
        if (!pedaco) return;
        if (posicao % 2 === 1) {
          const curto = document.createElement('code');
          curto.className = 'codigo-curto';
          curto.textContent = pedaco;
          alvo.appendChild(curto);
        } else {
          alvo.appendChild(document.createTextNode(pedaco));
        }
      });
    });
  };

  /* ---------- Eventos entre os arquivos ---------- */
  app.emitir = (nome, detalhe) => document.dispatchEvent(new CustomEvent(`explainer:${nome}`, { detail: detalhe }));
  app.ouvir = (nome, funcao) => document.addEventListener(`explainer:${nome}`, (evento) => funcao(evento.detail));
})();
