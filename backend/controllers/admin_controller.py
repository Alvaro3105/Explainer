"""Rotas novas do painel administrativo. O app.py só deixa chegar aqui quem está em ADMIN_EMAILS."""
from flask import Blueprint, jsonify, request

from services.aprendizado.denuncia_service import DenunciaService
from services.aprendizado.erros import ErroDeNegocio
from services.aprendizado.manutencao import conferir_registro_pontos

admin_controller = Blueprint("admin_controller", __name__)


def _responder_erro(erro):
    return jsonify({"erro": erro.mensagem, **erro.extra}), erro.status


@admin_controller.get("/api/admin/denuncias")
def listar_denuncias():
    return jsonify(DenunciaService().listar(request.args.get("status", "aberta")))


@admin_controller.post("/api/admin/denuncias/<int:id_denuncia>")
def resolver_denuncia(id_denuncia):
    try:
        return jsonify(DenunciaService().resolver(id_denuncia, request.get_json(silent=True) or {}))
    except ErroDeNegocio as erro:
        return _responder_erro(erro)


@admin_controller.get("/api/admin/registro-pontos")
def conferencia_do_registro():
    """Alunos cujo livro de pontos não bate com Aluno.pontos (esperado só para ajustes antigos)."""
    return jsonify({"diferencas": conferir_registro_pontos()})
