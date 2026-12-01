"""Denúncia de questão pelo aluno e triagem no painel. Os pontos nunca mudam sozinhos."""
from datetime import datetime, timedelta, timezone

from sqlalchemy.exc import IntegrityError

from models.database import db
from models.model_desafio import Desafio
from models.model_desafio_questao import DesafioQuestao
from models.model_evolucao import DenunciaQuestao
from repositories.evolucao_repository import DenunciaRepository, RevisaoRepository
from repositories.questao_repository import QuestaoRepository
from repositories.resposta_repository import RespostaRepository
from repositories.transacao import Transacao
from services.aprendizado.erros import ErroDeNegocio

MOTIVOS = {
    "gabarito_errado": "Gabarito errado",
    "enunciado_confuso": "Enunciado confuso",
    "fora_do_tema": "Fora do tema",
    "alternativas_ambiguas": "Alternativas repetidas/ambíguas",
    "outro": "Outro",
}
LIMITE_POR_DIA = 20
TAMANHO_DETALHE = 300
STATUS = {"aberta", "mantida", "corrigida", "arquivada"}


def _agora():
    return datetime.now(timezone.utc).replace(tzinfo=None)


def aluno_viu_a_questao(id_aluno, id_questao):
    """A questão está num desafio do aluno e ele já respondeu (ou está na revisão dele)."""
    no_desafio = (DesafioQuestao.query.join(Desafio, Desafio.id_desafio == DesafioQuestao.id_desafio)
                  .filter(DesafioQuestao.id_questao == id_questao, Desafio.id_aluno == id_aluno).first())
    respondeu = RespostaRepository.questao_respondida_pelo_aluno(id_aluno, id_questao)
    return bool((no_desafio and respondeu) or RevisaoRepository.buscar(id_aluno, id_questao))


class DenunciaService:

    def denunciar(self, aluno, id_questao, dados):
        motivo = str(dados.get("motivo") or "").strip()
        if motivo not in MOTIVOS:
            raise ErroDeNegocio("Escolha um motivo para a denúncia.")
        detalhe = str(dados.get("detalhe") or "").strip()
        if len(detalhe) > TAMANHO_DETALHE:
            raise ErroDeNegocio(f"O detalhe pode ter até {TAMANHO_DETALHE} caracteres.")
        if not QuestaoRepository.buscar_por_id(id_questao) or not aluno_viu_a_questao(aluno.id_aluno, id_questao):
            raise ErroDeNegocio("Questão não encontrada entre as que você respondeu.", 404)
        if DenunciaRepository.do_aluno_na_questao(aluno.id_aluno, id_questao):
            return {"ok": True, "ja_denunciada": True}
        if DenunciaRepository.contar_do_aluno_desde(aluno.id_aluno, _agora() - timedelta(days=1)) >= LIMITE_POR_DIA:
            raise ErroDeNegocio("Você já enviou muitas denúncias hoje. Obrigado pela ajuda! Tente amanhã.", 429)
        try:
            DenunciaRepository.adicionar(DenunciaQuestao(id_questao=id_questao, id_aluno=aluno.id_aluno,
                                                         motivo=motivo, detalhe=detalhe or None))
            Transacao.confirmar()
        except IntegrityError:
            Transacao.desfazer()
            return {"ok": True, "ja_denunciada": True}
        return {"ok": True, "ja_denunciada": False}

    # Painel administrativo

    def listar(self, status="aberta"):
        status = status if status in STATUS else None
        itens = []
        for denuncia in DenunciaRepository.listar(status):
            questao = QuestaoRepository.buscar_por_id(denuncia.id_questao)
            itens.append({
                "id": denuncia.id, "id_questao": denuncia.id_questao, "motivo": denuncia.motivo,
                "motivo_texto": MOTIVOS.get(denuncia.motivo, denuncia.motivo), "detalhe": denuncia.detalhe,
                "status": denuncia.status,
                "criada_em": denuncia.criada_em.replace(tzinfo=timezone.utc).isoformat() if denuncia.criada_em else None,
                "questao": questao.to_dict() if questao else None,
            })
        return {"denuncias": itens}

    def resolver(self, id_denuncia, dados):
        denuncia = DenunciaRepository.buscar(id_denuncia)
        if not denuncia:
            raise ErroDeNegocio("Denúncia não encontrada.", 404)
        acao = str(dados.get("acao") or "").strip()
        if acao == "manter":
            novo_status = "mantida"
        elif acao == "arquivar":
            novo_status = "arquivada"
        elif acao == "corrigir":
            questao = QuestaoRepository.buscar_por_id(denuncia.id_questao)
            letra = str(dados.get("alternativa_correta") or "").strip().upper()
            if not questao or letra not in {"A", "B", "C", "D"}:
                raise ErroDeNegocio("Informe a alternativa correta (A, B, C ou D).")
            explicacao = str(dados.get("explicacao") or "").strip()
            if not explicacao or len(explicacao) > 1200:
                raise ErroDeNegocio("Escreva a explicação corrigida (até 1200 caracteres).")
            questao.alternativa_correta = letra
            questao.explicacao = explicacao
            novo_status = "corrigida"
            compensados = self._compensar(questao.id_questao, letra) if dados.get("compensar") is True else []
        else:
            raise ErroDeNegocio("Ação inválida. Use manter, corrigir ou arquivar.")
        # Uma decisão vale para todas as denúncias abertas da mesma questão.
        for outra in DenunciaRepository.da_questao(denuncia.id_questao):
            if outra.status == "aberta" or outra.id == denuncia.id:
                outra.status = novo_status
        Transacao.confirmar()
        return {"ok": True, "status": novo_status,
                "alunos_compensados": len(compensados) if acao == "corrigir" else 0}

    @staticmethod
    def _compensar(id_questao, letra_certa):
        """Só quando o administrador pede: quem marcou a letra que agora é a certa recebe os pontos
        do acerto mais o que perdeu no erro. A resposta gravada não muda; o ajuste vai para o livro."""
        from models.model_aprendizado import RespostaDesafio
        from repositories.aluno_repositories import AlunoRepository
        from services.aprendizado.evolucao import registrar_pontos
        from services.aprendizado.regras import PONTOS_POR_DIFICULDADE, eh_revisao
        compensados = []
        respostas = (RespostaDesafio.query.filter_by(id_questao=id_questao, correta=False)
                     .filter(RespostaDesafio.alternativa_escolhida == letra_certa).all())
        for resposta in respostas:
            desafio = db.session.get(Desafio, resposta.id_desafio)
            aluno = AlunoRepository.buscar_por_id(resposta.id_aluno)
            if not desafio or not aluno or eh_revisao(desafio):
                continue
            ajuste = PONTOS_POR_DIFICULDADE.get(desafio.dificuldade, 10) + abs(min(0, resposta.pontos_ganhos or 0))
            aluno.pontos = (aluno.pontos or 0) + ajuste
            registrar_pontos(aluno.id_aluno, "ajuste_admin", ajuste, id_desafio=desafio.id_desafio, id_questao=id_questao)
            compensados.append(aluno.id_aluno)
        return compensados
