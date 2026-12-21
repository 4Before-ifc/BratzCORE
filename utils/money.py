"""
Valores em dinheiro
-------------------
No banco, dinheiro é `Numeric(10, 2)` (lido como `Decimal`). No JSON, continua
sendo número (nunca string), com no máximo duas casas decimais.
"""

from decimal import ROUND_HALF_UP, Decimal

CENT = Decimal("0.01")

# Maior valor que cabe em Numeric(10, 2).
MAX_MONEY = 99_999_999.99


def quantize(value: Decimal | float | int | str) -> Decimal:
    """Arredonda para centavos, meio para cima. Floats passam por `str` para não herdar o erro binário."""
    if isinstance(value, float):
        value = repr(value)
    return Decimal(value).quantize(CENT, rounding=ROUND_HALF_UP)


def to_json(value: Decimal | None) -> float | None:
    """Converte um valor em dinheiro para número no JSON (ou `None`)."""
    if value is None:
        return None
    return float(quantize(value))
