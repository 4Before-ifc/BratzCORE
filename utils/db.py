"""Ajudantes de persistência compartilhados pelas rotas."""

from sqlalchemy.exc import IntegrityError

from utils.error_handling import ConflictError
from utils.extensions import db


def commit_or_conflict(message: str) -> None:
    """
    Confirma a transação atual. Se o banco recusar por restrição de integridade
    (unicidade, chave estrangeira), desfaz a transação e levanta `ConflictError`
    (409) com a mensagem informada, sem expor o texto do banco.
    """
    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        raise ConflictError(message) from None
