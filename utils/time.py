"""Data e hora UTC sem fuso (as colunas DateTime do projeto são naive, em UTC)."""

from datetime import datetime, timezone


def utcnow() -> datetime:
    """Agora em UTC, sem tzinfo: substitui `datetime.utcnow()` (obsoleto) sem mudar o formato gravado."""
    return datetime.now(timezone.utc).replace(tzinfo=None)
