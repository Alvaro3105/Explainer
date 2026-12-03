/*
 * Conquistas: galeria em "Meu progresso" e a comemoração de cada uma nova.
 * As comemorações entram numa fila e só aparecem depois do elogio da fase (nunca uma em cima da outra).
 */
(function () {
  'use strict';

  const app = window.ExplAIner;
  const $ = (id) => document.getElementById(id);
  const fila = [];
  let mostrando = false;
  const TEMPO_NA_TELA = 4000;

  function ocupado() {
    return !$('janela-elogio').hidden || !$('janela-explicacao').hidden || !$('janela-confirmar').hidden
      || !$('janela-denuncia').hidden || (window.FluxoAtividade && FluxoAtividade.carregamento.ativo())
      || (typeof fluxoOcupado === 'function' && fluxoOcupado());
  }

  function enfileirar(conquistas) {
    (conquistas || []).forEach((c) => { if (!fila.some((f) => f.id === c.id)) fila.push(c); });
    if (fila.length) proxima();
  }
  app.comemorarConquistas = enfileirar;

  async function proxima() {
    if (mostrando || !fila.length) return;
    mostrando = true;
    while (ocupado()) await new Promise((r) => setTimeout(r, 400));
    // A sessão pode ter terminado durante a espera (a fila é esvaziada ao sair).
    if (!fila.length) { mostrando = false; return; }
    const conquista = fila.shift();
    const janela = $('janela-conquista');
    const medalhao = $('medalhao-conquista');
    medalhao.className = `medalhao-conquista nivel-${conquista.nivel}`;
    medalhao.innerHTML = `<i class="fa-solid ${conquista.icone}" aria-hidden="true"></i>`;
    $('titulo-conquista').textContent = conquista.nome;
    $('texto-conquista').textContent = conquista.descricao;
    const quemAbriu = document.activeElement;
    janela.hidden = false;
    janela.classList.remove('saindo');
    app.vibrar([20, 40, 20]);
    if (typeof tocarSom === 'function') tocarSom('ok');
    $('fechar-conquista').focus({ preventScroll: true });

    await new Promise((resolver) => {
      let restante = TEMPO_NA_TELA;
      let marco = performance.now();
      let pausado = false;
      const barra = $('barra-conquista');
      let quadro = null;
      const passo = (agora) => {
        if (!pausado) restante -= agora - marco;
        marco = agora;
        barra.style.transform = `scaleX(${Math.max(0, restante / TEMPO_NA_TELA).toFixed(3)})`;
        if (restante <= 0) { terminar(); return; }
        quadro = requestAnimationFrame(passo);
      };
      const cartao = janela.querySelector('.cartao-conquista');
      const pausar = () => { pausado = true; };
      const seguir = () => { pausado = false; };
      const teclar = (evento) => { if (evento.key === 'Escape') { evento.preventDefault(); terminar(); } };
      const clicarFora = (evento) => { if (evento.target === janela) terminar(); };
      function terminar() {
        cancelAnimationFrame(quadro);
        cartao.removeEventListener('mouseenter', pausar);
        cartao.removeEventListener('mouseleave', seguir);
        janela.removeEventListener('keydown', teclar);
        janela.removeEventListener('click', clicarFora);
        $('fechar-conquista').removeEventListener('click', terminar);
        resolver();
      }
      cartao.addEventListener('mouseenter', pausar);
      cartao.addEventListener('mouseleave', seguir);
      janela.addEventListener('keydown', teclar);
      janela.addEventListener('click', clicarFora);
      $('fechar-conquista').addEventListener('click', terminar);
      quadro = requestAnimationFrame(passo);
    });

    if (!app.menosMovimento()) {
      janela.classList.add('saindo');
      await new Promise((r) => setTimeout(r, 160));
    }
    janela.hidden = true;
    janela.classList.remove('saindo');
    if (quemAbriu && document.contains(quemAbriu)) quemAbriu.focus({ preventScroll: true });
    mostrando = false;
    carregarGaleria();
    proxima();
  }

  async function carregarGaleria() {
    const galeria = $('galeria-conquistas');
    if (!galeria || typeof estado === 'undefined' || !estado.aluno) return;
    try {
      const dados = await api('/api/learning/achievements');
      $('contagem-conquistas').textContent = `${dados.desbloqueadas} de ${dados.total} desbloqueadas`;
      galeria.replaceChildren(...dados.conquistas.map((c) => {
        const item = document.createElement('li');
        item.className = `item-conquista nivel-${c.nivel}${c.desbloqueada ? ' desbloqueada' : ' bloqueada'}`;
        const icone = document.createElement('span');
        icone.className = 'icone-conquista';
        icone.setAttribute('aria-hidden', 'true');
        icone.innerHTML = `<i class="fa-solid ${c.icone}"></i>`;
        const nome = document.createElement('strong');
        nome.textContent = c.nome;
        const descricao = document.createElement('span');
        descricao.textContent = c.descricao;
        const situacao = document.createElement('small');
        if (c.desbloqueada) {
          situacao.textContent = c.desbloqueada_em ? `Desbloqueada em ${new Date(c.desbloqueada_em).toLocaleDateString('pt-BR')}` : 'Desbloqueada';
        } else {
          situacao.textContent = c.meta > 1 ? `${formatarNumero(c.progresso || 0)}/${formatarNumero(c.meta)}` : 'Bloqueada';
          if (c.meta > 1) {
            const barra = document.createElement('span');
            barra.className = 'progresso-conquista';
            barra.style.setProperty('--progresso', `${Math.round(((c.progresso || 0) / c.meta) * 100)}%`);
            item.appendChild(barra);
          }
        }
        item.setAttribute('aria-label', `${c.nome}: ${c.descricao} ${situacao.textContent}`);
        item.prepend(icone, nome, descricao, situacao);
        return item;
      }));
    } catch (erro) {
      $('contagem-conquistas').textContent = 'Não foi possível carregar suas conquistas agora.';
    }
  }

  app.ouvir('resposta', ({ resultado }) => enfileirar(resultado.conquistas_novas));
  app.ouvir('revisao-resposta', ({ resultado }) => enfileirar(resultado.conquistas_novas));
  app.ouvir('conclusao', ({ resultado }) => enfileirar(resultado.conquistas_novas));
  app.ouvir('plataforma', ({ conquistasNovas }) => { enfileirar(conquistasNovas); carregarGaleria(); });
  app.ouvir('visao', ({ visao }) => { if (visao === 'progresso') carregarGaleria(); });
  app.ouvir('sessao-encerrada', () => { fila.length = 0; $('galeria-conquistas').replaceChildren(); });
})();
