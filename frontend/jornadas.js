/*
 * "Minhas jornadas": as jornadas em andamento, guardadas no servidor (valem em qualquer aparelho).
 * Sem tema escolhido na montagem, o "Mapa de conquistas" mostra a jornada em foco.
 * Com um tema escolhido, o mapa segue a escolha, como antes.
 */
(function () {
  'use strict';

  const app = window.ExplAIner;
  const $ = (id) => document.getElementById(id);
  let jornadas = [];
  let emFoco = null;
  let tempo = null;

  const ROTULO = { 'Fácil': 'Fácil', Normal: 'Médio', 'Difícil': 'Difícil' };

  function desenharMiniMapa(jornada) {
    const painel = $('painel-caminho');
    const aplicar = () => {
      $('titulo-tema-caminho').textContent = jornada.tema;
      $('rotulo-materia-caminho').textContent = `${jornada.materia} · ${ROTULO[jornada.dificuldade_base] || jornada.dificuldade_base}`;
      $('nivel-caminho').textContent = `NÍVEL ${String(Math.min(jornada.fases_concluidas + 1, jornada.fases_planejadas)).padStart(2, '0')}`;
      // O mapa tem 4 bolinhas: mostra as fases em volta da próxima.
      const nos = [...document.querySelectorAll('#mapa-aprendizado .fase-mapa')];
      const proxima = (jornada.proxima_fase || jornada.fases_planejadas) - 1;
      const inicio = Math.max(0, Math.min(proxima - 1, jornada.fases.length - nos.length));
      nos.forEach((no, indice) => {
        const fase = jornada.fases[inicio + indice];
        no.hidden = !fase;
        if (!fase) return;
        no.classList.remove('fase-mapa-concluida', 'fase-mapa-atual', 'fase-mapa-bloqueada');
        const concluida = fase.status === 'concluida';
        const atual = !concluida && fase.fase === jornada.proxima_fase;
        no.classList.add(concluida ? 'fase-mapa-concluida' : atual ? 'fase-mapa-atual' : 'fase-mapa-bloqueada');
        no.querySelector('span').textContent = concluida ? '✓' : String(fase.fase);
        const rotulo = no.querySelector('small');
        if (rotulo) rotulo.textContent = concluida ? `Fase ${fase.fase}` : atual ? (fase.status === 'reprovada' ? 'Tente de novo' : 'Próxima') : `Fase ${fase.fase}`;
      });
      $('contagem-jornada-caminho').textContent = `${jornada.fases_concluidas} de ${jornada.fases_planejadas} fases concluídas em ${jornada.tema}.`;
    };
    if (app.menosMovimento()) { aplicar(); return; }
    painel.classList.add('trocando-jornada');
    setTimeout(() => { aplicar(); painel.classList.remove('trocando-jornada'); }, 200);
  }

  // O mapa continua seguindo o tema escolhido na montagem; sem escolha, mostra a jornada em foco.
  const atualizarOriginal = window.atualizarMapaSelecionado;
  window.atualizarMapaSelecionado = function () {
    document.querySelectorAll('#mapa-aprendizado .fase-mapa').forEach((no) => { no.hidden = false; });
    atualizarOriginal();
    if (!temaSelecionado() && emFoco) desenharMiniMapa(emFoco);
  };

  async function continuar(jornada) {
    if (jornada.id_desafio_em_andamento) {
      await continuarDesafioSalvo(jornada.id_desafio_em_andamento);
      return;
    }
    estado.configuracaoBase = {
      idTema: Number(jornada.id_tema),
      quantidade: Number(jornada.quantidade_questoes),
      dificuldadeBase: chaveDificuldade(jornada.dificuldade_base),
      fasesPlanejadas: Number(jornada.fases_planejadas),
      faseNaJornada: Number((jornada.proxima_fase || 1) - 1),
      idJornada: jornada.id_jornada,
    };
    await seguirParaProximaFase();
  }

  function desenharLista() {
    const caixa = $('minhas-jornadas');
    const lista = $('lista-minhas-jornadas');
    caixa.hidden = !jornadas.length;
    lista.replaceChildren(...jornadas.slice(0, 6).map((jornada) => {
      const cartao = document.createElement('div');
      cartao.className = `cartao-jornada${emFoco && emFoco.id_jornada === jornada.id_jornada ? ' em-foco' : ''}`;
      cartao.setAttribute('role', 'listitem');
      const focar = document.createElement('button');
      focar.type = 'button';
      focar.className = 'foco-jornada';
      focar.setAttribute('aria-pressed', String(Boolean(emFoco && emFoco.id_jornada === jornada.id_jornada)));
      focar.setAttribute('aria-label', `Ver ${jornada.tema} no mapa`);
      const titulo = document.createElement('strong');
      titulo.textContent = jornada.tema;
      const materia = document.createElement('span');
      materia.textContent = `${jornada.materia} · ${ROTULO[jornada.dificuldade_base] || jornada.dificuldade_base}`;
      const progresso = document.createElement('span');
      progresso.className = 'progresso-jornada';
      progresso.style.setProperty('--progresso', `${Math.round((jornada.fases_concluidas / jornada.fases_planejadas) * 100)}%`);
      progresso.textContent = `${jornada.fases_concluidas}/${jornada.fases_planejadas}`;
      focar.append(titulo, materia, progresso);
      focar.addEventListener('click', () => {
        emFoco = jornada;
        if (!temaSelecionado()) desenharMiniMapa(jornada);
        else mostrarAvisoRapido('Limpe o tema escolhido na montagem para ver esta jornada no mapa.');
        desenharLista();
      });
      const seguir = document.createElement('button');
      seguir.type = 'button';
      seguir.className = 'botao botao-principal botao-pequeno';
      seguir.innerHTML = 'Continuar <span aria-hidden="true">→</span>';
      seguir.setAttribute('aria-label', `Continuar a jornada de ${jornada.tema}`);
      seguir.addEventListener('click', async () => {
        seguir.disabled = true;
        try { await continuar(jornada); } finally { seguir.disabled = false; }
      });
      cartao.append(focar, seguir);
      return cartao;
    }));
  }

  async function carregar() {
    if (typeof estado === 'undefined' || !estado.aluno) return;
    try {
      const dados = await api('/api/learning/journeys?status=ativas');
      jornadas = (dados.jornadas || []).filter((j) => j.proxima_fase);
      app.jornadasAtivas = jornadas;
      emFoco = jornadas.find((j) => emFoco && j.id_jornada === emFoco.id_jornada) || jornadas[0] || null;
      desenharLista();
      if (emFoco && !temaSelecionado()) desenharMiniMapa(emFoco);
    } catch (_) { /* sem jornadas no servidor: o painel continua como antes */ }
  }

  const agendar = () => { clearTimeout(tempo); tempo = setTimeout(carregar, 250); };
  app.ouvir('plataforma', agendar);
  app.ouvir('painel', agendar);
  app.ouvir('sessao-encerrada', () => { jornadas = []; emFoco = null; desenharLista(); });
})();
