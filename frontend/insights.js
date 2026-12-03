/*
 * "Meu progresso": mapa de constância (12 semanas), evolução do XP, domínio por matéria,
 * precisão por dificuldade e o histórico com filtros, busca, "Carregar mais" e correção de cada fase.
 * Gráficos em SVG e CSS feitos aqui mesmo: a política de segurança não permite bibliotecas de fora.
 */
(function () {
  'use strict';

  const app = window.ExplAIner;
  const $ = (id) => document.getElementById(id);
  const NS = 'http://www.w3.org/2000/svg';
  const DIAS = ['Seg', 'Ter', 'Qua', 'Qui', 'Sex', 'Sáb', 'Dom'];
  const filtros = { resultado: '', materia: '', q: '', pagina: 1 };
  let carregandoInsights = false;

  const dataCurta = (iso) => new Date(`${iso}T12:00:00`).toLocaleDateString('pt-BR', { day: '2-digit', month: '2-digit' });

  function vazio(alvo, texto) {
    const caixa = document.createElement('div');
    caixa.className = 'estado-vazio-astronauta';
    const imagem = document.createElement('img');
    imagem.src = 'assets/astronauta.webp';
    imagem.alt = '';
    imagem.setAttribute('aria-hidden', 'true');
    const frase = document.createElement('p');
    frase.textContent = texto;
    caixa.append(imagem, frase);
    alvo.replaceChildren(caixa);
  }
  app.estadoVazio = vazio;

  function nivelDoDia(dia) {
    const q = Number(dia.questoes || 0);
    if (!dia.ativo && !q) return 0;
    if (q >= 20) return 4;
    if (q >= 10) return 3;
    if (q >= 5) return 2;
    return 1;
  }

  function desenharMapaDeCalor(dias) {
    const mapa = $('mapa-calor');
    const tabela = $('tabela-mapa-calor');
    mapa.replaceChildren();
    tabela.replaceChildren();
    if (!dias.length || !dias.some((d) => d.ativo || d.questoes)) {
      vazio(mapa, 'Responda algumas questões para ver sua evolução aqui.');
      return;
    }
    const rotulos = document.createElement('div');
    rotulos.className = 'rotulos-dias-calor';
    rotulos.setAttribute('aria-hidden', 'true');
    DIAS.forEach((nome, i) => { const s = document.createElement('span'); s.textContent = i % 2 === 0 ? nome : ''; rotulos.appendChild(s); });
    const grade = document.createElement('div');
    grade.className = 'grade-calor';
    dias.forEach((dia, indice) => {
      const celula = document.createElement('i');
      celula.dataset.nivel = String(nivelDoDia(dia));
      celula.style.setProperty('--ordem', String(Math.floor(indice / 7)));
      celula.title = `${dataCurta(dia.dia)}: ${dia.questoes} ${dia.questoes === 1 ? 'questão' : 'questões'} · ${dia.minutos} min`;
      grade.appendChild(celula);
      if (dia.ativo || dia.questoes) {
        const linha = tabela.insertRow();
        linha.insertCell().textContent = new Date(`${dia.dia}T12:00:00`).toLocaleDateString('pt-BR');
        linha.insertCell().textContent = String(dia.questoes);
        linha.insertCell().textContent = String(dia.minutos);
      }
    });
    mapa.append(rotulos, grade);
  }

  function desenharGraficoXp(pontos) {
    const area = $('grafico-xp');
    area.replaceChildren();
    if (!pontos.length || !pontos.some((p) => p.pontos)) {
      vazio(area, 'Seus pontos dos últimos 30 dias aparecem aqui.');
      return;
    }
    const largura = 600;
    const altura = 200;
    const margem = { esquerda: 44, direita: 12, topo: 14, base: 28 };
    const valores = pontos.map((p) => p.acumulado);
    const minimo = Math.min(0, ...valores);
    const maximo = Math.max(1, ...valores);
    const x = (i) => margem.esquerda + (i / Math.max(1, pontos.length - 1)) * (largura - margem.esquerda - margem.direita);
    const y = (v) => margem.topo + (1 - (v - minimo) / (maximo - minimo || 1)) * (altura - margem.topo - margem.base);
    const svg = document.createElementNS(NS, 'svg');
    svg.setAttribute('viewBox', `0 0 ${largura} ${altura}`);
    svg.setAttribute('role', 'img');
    const total = valores[valores.length - 1];
    svg.setAttribute('aria-label', `XP acumulado nos últimos 30 dias: ${formatarNumero(total)} pontos.`);
    const criar = (tag, atributos) => {
      const el = document.createElementNS(NS, tag);
      Object.entries(atributos).forEach(([k, v]) => el.setAttribute(k, v));
      svg.appendChild(el);
      return el;
    };
    [0, 0.5, 1].forEach((fracao) => {
      const valor = Math.round(minimo + (maximo - minimo) * fracao);
      criar('line', { x1: margem.esquerda, x2: largura - margem.direita, y1: y(valor), y2: y(valor), class: 'grade-grafico' });
      const texto = criar('text', { x: margem.esquerda - 8, y: y(valor) + 4, class: 'eixo-grafico', 'text-anchor': 'end' });
      texto.textContent = formatarNumero(valor);
    });
    [0, Math.floor((pontos.length - 1) / 2), pontos.length - 1].forEach((i) => {
      const texto = criar('text', { x: x(i), y: altura - 8, class: 'eixo-grafico', 'text-anchor': i === 0 ? 'start' : i === pontos.length - 1 ? 'end' : 'middle' });
      texto.textContent = dataCurta(pontos[i].dia);
    });
    const caminho = pontos.map((p, i) => `${i ? 'L' : 'M'}${x(i).toFixed(1)} ${y(p.acumulado).toFixed(1)}`).join(' ');
    criar('path', { d: `${caminho} L${x(pontos.length - 1)} ${y(minimo)} L${x(0)} ${y(minimo)} Z`, class: 'area-grafico' });
    const linha = criar('path', { d: caminho, class: 'linha-grafico', pathLength: '1' });
    const ultimo = criar('circle', { cx: x(pontos.length - 1), cy: y(total), r: 5, class: 'ponto-grafico' });
    ultimo.appendChild(document.createElementNS(NS, 'title')).textContent = `${formatarNumero(total)} pontos`;
    area.appendChild(svg);
    animarAoAparecer(area, () => linha.classList.add('desenhar'));
  }

  function desenharDominio(materias) {
    const lista = $('lista-dominio');
    lista.replaceChildren();
    const select = $('filtro-materia-historico');
    const escolhida = select.value;
    select.replaceChildren(new Option('Todas as matérias', ''));
    if (!materias.length) {
      const item = document.createElement('li');
      lista.appendChild(item);
      vazio(item, 'Seu domínio por matéria aparece depois das primeiras respostas.');
      return;
    }
    materias.forEach((m) => {
      select.appendChild(new Option(m.materia, m.materia));
      const item = document.createElement('li');
      const botao = document.createElement('button');
      botao.type = 'button';
      botao.className = 'barra-dominio';
      botao.style.setProperty('--precisao', `${m.precisao}%`);
      botao.setAttribute('aria-label', `${m.materia}: ${m.precisao}% de acertos em ${m.respondidas} questões. Filtrar o histórico.`);
      const nome = document.createElement('span');
      nome.className = 'nome-dominio';
      nome.textContent = m.materia;
      const numeros = document.createElement('span');
      numeros.className = 'numeros-dominio';
      numeros.textContent = `${m.precisao}% · ${formatarNumero(m.respondidas)} ${m.respondidas === 1 ? 'questão' : 'questões'}`;
      const trilho = document.createElement('span');
      trilho.className = 'trilho-dominio';
      trilho.setAttribute('aria-hidden', 'true');
      trilho.appendChild(document.createElement('i'));
      botao.append(nome, numeros, trilho);
      botao.addEventListener('click', () => {
        select.value = m.materia;
        filtros.materia = m.materia;
        recarregarHistorico();
        $('filtros-historico').scrollIntoView({ behavior: app.menosMovimento() ? 'auto' : 'smooth', block: 'start' });
      });
      item.appendChild(botao);
      lista.appendChild(item);
    });
    select.value = escolhida;
    animarAoAparecer(lista, () => lista.classList.add('visivel'));
  }

  function desenharDificuldades(dificuldades, tempoMedio) {
    const area = $('cartoes-dificuldade');
    const rotulos = { 'Fácil': 'Fácil', Normal: 'Médio', 'Difícil': 'Difícil' };
    area.replaceChildren(...dificuldades.slice(0, 3).map((d) => {
      const cartao = document.createElement('div');
      cartao.className = `cartao-dificuldade dificuldade-${(d.dificuldade || '').normalize('NFD').replace(/[̀-ͯ]/g, '').toLowerCase()}`;
      const nome = document.createElement('span');
      nome.textContent = rotulos[d.dificuldade] || d.dificuldade;
      const valor = document.createElement('strong');
      valor.textContent = d.respondidas ? `${d.precisao}%` : '—';
      const detalhe = document.createElement('small');
      detalhe.textContent = d.respondidas ? `${formatarNumero(d.respondidas)} questões · ${d.segundos_medios} s cada` : 'Ainda sem respostas';
      cartao.append(nome, valor, detalhe);
      return cartao;
    }));
    $('tempo-medio-insights').textContent = tempoMedio ? `Você leva em média ${tempoMedio} s por questão.` : '';
  }

  function animarAoAparecer(alvo, acao) {
    if (app.menosMovimento() || !('IntersectionObserver' in window)) { acao(); return; }
    const observador = new IntersectionObserver((entradas) => {
      if (entradas.some((e) => e.isIntersecting)) { acao(); observador.disconnect(); }
    }, { threshold: 0.2 });
    observador.observe(alvo);
  }

  async function carregarInsights() {
    if (carregandoInsights || typeof estado === 'undefined' || !estado.aluno) return;
    carregandoInsights = true;
    $('grade-insights').classList.add('carregando');
    try {
      const dados = await api('/api/learning/insights');
      desenharMapaDeCalor(dados.atividade_12_semanas || []);
      desenharGraficoXp(dados.evolucao_xp_30_dias || []);
      desenharDominio(dados.por_materia || []);
      desenharDificuldades(dados.por_dificuldade || [], dados.tempo_medio_por_questao);
    } catch (erro) {
      if (erro.status !== 401) mostrarAvisoRapido('Não foi possível carregar sua evolução agora.');
    } finally {
      carregandoInsights = false;
      $('grade-insights').classList.remove('carregando');
    }
  }

  /* ---------- Histórico com filtros ---------- */
  const comFiltro = () => Boolean(filtros.resultado || filtros.materia || filtros.q);

  function adicionarBotaoCorrecao(linha) {
    const acao = linha.cells[linha.cells.length - 1];
    if (!acao || acao.querySelector('.botao-ver-respostas')) return;
    const botao = document.createElement('button');
    botao.type = 'button';
    botao.className = 'botao-ver-respostas';
    botao.innerHTML = 'Ver respostas <i class="fa-solid fa-chevron-down" aria-hidden="true"></i>';
    botao.setAttribute('aria-expanded', 'false');
    botao.addEventListener('click', () => alternarCorrecao(linha, botao));
    acao.appendChild(botao);
  }

  async function alternarCorrecao(linha, botao) {
    const proxima = linha.nextElementSibling;
    if (proxima && proxima.classList.contains('linha-correcao')) {
      const aberta = proxima.classList.toggle('aberta');
      botao.setAttribute('aria-expanded', String(aberta));
      return;
    }
    botao.disabled = true;
    try {
      const dados = await api(`/api/learning/challenges/${linha.dataset.idDesafio}`);
      const detalhe = document.createElement('tr');
      detalhe.className = 'linha-correcao';
      const celula = detalhe.insertCell();
      celula.colSpan = 6;
      const interior = document.createElement('div');
      interior.className = 'interior-correcao';
      const lista = document.createElement('ol');
      lista.className = 'lista-correcao';
      (dados.correcao || []).forEach((q) => lista.appendChild(app.criarItemCorrecao(q)));
      if (!lista.children.length) interior.textContent = 'A correção aparece depois que a fase é concluída.';
      else interior.appendChild(lista);
      celula.appendChild(interior);
      linha.after(detalhe);
      requestAnimationFrame(() => detalhe.classList.add('aberta'));
      botao.setAttribute('aria-expanded', 'true');
    } catch (erro) {
      mostrarAvisoRapido(erro.message, { tipo: 'erro' });
    } finally {
      botao.disabled = false;
    }
  }

  function enfeitarTabela() {
    document.querySelectorAll('#corpo-tabela-historico tr[data-id-desafio]').forEach(adicionarBotaoCorrecao);
  }

  async function recarregarHistorico({ acrescentar = false } = {}) {
    const corpo = $('corpo-tabela-historico');
    const mais = $('carregar-mais-historico');
    if (!acrescentar) filtros.pagina = 1;
    if (!comFiltro() && filtros.pagina === 1) {
      // Sem filtro: a tabela de sempre (últimas 30), desenhada pelo estudar.js, com "Carregar mais" depois.
      const dados = await api('/api/learning/history?pagina=1&limite=30');
      renderizarTabela(dados, false);
      return;
    }
    if (!acrescentar) {
      corpo.replaceChildren();
      const linha = corpo.insertRow();
      linha.className = 'linha-esqueleto';
      const celula = linha.insertCell();
      celula.colSpan = 6;
      celula.textContent = 'Carregando…';
    }
    const parametros = new URLSearchParams({ pagina: String(filtros.pagina), limite: '30' });
    ['resultado', 'materia', 'q'].forEach((chave) => { if (filtros[chave]) parametros.set(chave, filtros[chave]); });
    try {
      const dados = await api(`/api/learning/history?${parametros}`);
      renderizarTabela(dados, acrescentar);
    } catch (erro) {
      mostrarAvisoRapido(erro.message, { tipo: 'erro' });
    }
    mais.disabled = false;
  }

  function renderizarTabela(dados, acrescentar) {
    const corpo = $('corpo-tabela-historico');
    if (!acrescentar) corpo.replaceChildren();
    if (!dados.historico.length && !acrescentar) {
      const linha = corpo.insertRow();
      const celula = linha.insertCell();
      celula.colSpan = 6;
      vazio(celula, comFiltro() ? 'Nada encontrado com esses filtros.' : 'Seu histórico aparecerá aqui depois do primeiro desafio.');
    }
    dados.historico.forEach((item) => adicionarBotaoCorrecao(criarLinhaHistorico(corpo, item)));
    $('carregar-mais-historico').hidden = !dados.tem_mais;
  }

  document.querySelectorAll('.chip-filtro').forEach((chip) => chip.addEventListener('click', () => {
    document.querySelectorAll('.chip-filtro').forEach((c) => {
      const ativo = c === chip;
      c.classList.toggle('ativo', ativo);
      c.setAttribute('aria-pressed', String(ativo));
    });
    filtros.resultado = chip.dataset.resultado;
    recarregarHistorico();
  }));
  $('filtro-materia-historico').addEventListener('change', (evento) => { filtros.materia = evento.target.value; recarregarHistorico(); });
  let tempoBusca = null;
  $('busca-historico').addEventListener('input', (evento) => {
    clearTimeout(tempoBusca);
    tempoBusca = setTimeout(() => { filtros.q = evento.target.value.trim(); recarregarHistorico(); }, 300);
  });
  $('carregar-mais-historico').addEventListener('click', (evento) => {
    evento.currentTarget.disabled = true;
    filtros.pagina += 1;
    recarregarHistorico({ acrescentar: true });
  });

  // A tabela padrão (desenhada pelo estudar.js) ganha "Ver respostas" e, se houver mais, "Carregar mais".
  app.ouvir('historico', ({ itens }) => {
    if (comFiltro() || filtros.pagina > 1) {
      recarregarHistorico({ acrescentar: false }).catch(() => {});
      return;
    }
    enfeitarTabela();
    $('carregar-mais-historico').hidden = itens.length < 30;
  });
  app.ouvir('visao', ({ visao }) => { if (visao === 'progresso') carregarInsights(); });
  app.ouvir('sessao-encerrada', () => {
    Object.assign(filtros, { resultado: '', materia: '', q: '', pagina: 1 });
    $('busca-historico').value = '';
    document.querySelectorAll('.chip-filtro').forEach((c) => c.classList.toggle('ativo', !c.dataset.resultado));
  });
  app.carregarInsights = carregarInsights;
})();
