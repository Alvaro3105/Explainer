from .database import db

ORDEM_PADRAO = 1000


class Materia(db.Model):
    __tablename__ = "Materia"

    id_materia = db.Column(db.Integer, primary_key=True, autoincrement=True)
    nome = db.Column(db.String(80), nullable=False, unique=True)
    # Nome sem acentos e em minúsculas, usado na busca e para evitar matérias repetidas.
    nome_busca = db.Column(db.String(80), nullable=False, unique=True, index=True)
    area = db.Column(db.String(80), nullable=True)
    sinonimos = db.Column(db.Text, nullable=True)
    termos_busca = db.Column(db.Text, nullable=True)
    # Ordem na lista sem busca (menor primeiro) e grupo ("Base comum", "Técnico em Informática"...).
    ordem = db.Column(db.Integer, nullable=True, default=1000, index=True)
    grupo = db.Column(db.String(60), nullable=True)

    def to_dict(self):
        return {
            "id_materia": self.id_materia,
            "nome": self.nome,
            "area": self.area,
            "grupo": self.grupo,
            "ordem": self.ordem if self.ordem is not None else ORDEM_PADRAO,
        }
