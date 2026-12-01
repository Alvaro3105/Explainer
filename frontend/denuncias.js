const lista = document.getElementById('lista-denuncias');
const mensagem = document.getElementById('mensagem-denuncias');
let statusAtual = 'aberta';

async function pedir(caminho, opcoes = {}) {
  const resposta = await fetch(caminho, {
    credentials: 'same-origin',
    headers: opcoes.body ? { 'Content-Type': 'application/json' } : {},
    ...opcoes,
    body: opcoes.body ? JSON.stringify(opcoes.body) : undefined,
  });
  const dados = await resposta.json().catch(() => ({}));
  if (!resposta.ok) throw new Error(dados.erro || `Erro ${resposta.status}`);
  return dados;
}

function preencher(cartao, denuncia) {
  const questao = denuncia.questao || {};
  cartao.querySelector('.motivo').textContent = denuncia.motivo_texto;
  cartao.querySelector('.quando').textContent = denuncia.criada_em ? new Date(denuncia.criada_em).toLocaleString('pt-BR') : '';
  cartao.querySelector('.detalhe').textContent = denuncia.detalhe ? `“${denuncia.detalhe}”` : 'Sem comentário do aluno.';
  cartao.querySelector('.enunciado').textContent = questao.enunciado || 'Questão removida.';
  const alternativas = cartao.querySelector('.alternativas');
  ['A', 'B', 'C', 'D'].forEach((letra) => {
    const item = document.createElement('li');
    item.textContent = (questao.alternativas || {})[letra] || '—';
    if (letra === questao.alternativa_correta) item.className = 'certa';
    alternativas.appendChild(item);
  });
  cartao.querySelector('.gabarito').textContent = `Gabarito atual: ${questao.alternativa_correta || '—'}`;
  cartao.querySelector('.explicacao').textContent = questao.explicacao || '';
  const formulario = cartao.querySelector('form');
  formulario.elements.alternativa_correta.value = questao.alternativa_correta || 'A';
  formulario.elements.explicacao.value = questao.explicacao || '';
  formulario.hidden = denuncia.status !== 'aberta';
  const resolver = async (acao) => {
    const corpo = { acao };
    if (acao === 'corrigir') {
      corpo.alternativa_correta = formulario.elements.alternativa_correta.value;
      corpo.explicacao = formulario.elements.explicacao.value.trim();
      corpo.compensar = formulario.elements.compensar.checked;
    }
    try {
      const resultado = await pedir(`/api/admin/denuncias/${denuncia.id}`, { method: 'POST', body: corpo });
      mensagem.textContent = acao === 'corrigir'
        ? `Gabarito corrigido. Alunos compensados: ${resultado.alunos_compensados}.`
        : 'Denúncia atualizada.';
      carregar();
    } catch (erro) { mensagem.textContent = erro.message; }
  };
  formulario.addEventListener('submit', (evento) => { evento.preventDefault(); resolver('corrigir'); });
  formulario.querySelectorAll('button[type="button"]').forEach((botao) => botao.addEventListener('click', () => resolver(botao.dataset.acao)));
}

async function carregar() {
  lista.replaceChildren();
  try {
    const { denuncias } = await pedir(`/api/admin/denuncias?status=${statusAtual}`);
    if (!denuncias.length) {
      const vazio = document.createElement('p');
      vazio.className = 'texto-ajuda';
      vazio.textContent = 'Nenhuma denúncia nesta situação.';
      lista.appendChild(vazio);
      return;
    }
    const modelo = document.getElementById('modelo-denuncia');
    denuncias.forEach((denuncia) => {
      const cartao = modelo.content.firstElementChild.cloneNode(true);
      preencher(cartao, denuncia);
      lista.appendChild(cartao);
    });
  } catch (erro) { mensagem.textContent = erro.message; }
}

document.querySelectorAll('.filtro-denuncia').forEach((botao) => botao.addEventListener('click', () => {
  document.querySelectorAll('.filtro-denuncia').forEach((b) => b.classList.toggle('ativo', b === botao));
  statusAtual = botao.dataset.status;
  carregar();
}));
carregar();
