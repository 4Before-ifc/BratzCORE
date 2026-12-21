"""
Regra do registro de venda
--------------------------
Implementa `docs/contrato-venda.md`: o caixa informa o que foi vendido e como
foi pago; preço, desconto, total, troco, operador e caixa são decididos aqui.
"""

from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from typing import Annotated, Any
from uuid import UUID

from pydantic import (
    UUID4,
    BaseModel,
    ConfigDict,
    Field,
    StrictFloat,
    StrictInt,
    StringConstraints,
    TypeAdapter,
    ValidationError,
    model_validator,
)
from sqlalchemy.exc import IntegrityError

from models.client import Client
from models.finances import ItemSold, Sell
from models.product import Product
from models.stock import Stock, stock_item
from models.user import User
from utils.error_handling import ConflictError, ForbiddenError, InvalidInputError, ResourceNotFoundError
from utils.extensions import db
from utils.money import MAX_MONEY, quantize
from utils.time import utcnow

CASH_METHOD = "dinheiro"
GENERAL_DISCOUNT_KEY = "geral"
ZERO = Decimal("0")
HUNDRED = Decimal("100")
# Tamanho da coluna sold_items.product_name (products.item aceita até 255).
PRODUCT_NAME_MAX = 150


# --- Payloads (Pydantic) ---

# Valor recebido no Dinheiro: número JSON (sem strings nem booleanos), de 0 até o limite da coluna.
_RECEIVED_VALUE = TypeAdapter(Annotated[StrictInt | StrictFloat, Field(ge=0, le=MAX_MONEY)])


class ItemPayload(BaseModel):
    """Um item da venda: só o produto e a quantidade."""

    model_config = ConfigDict(extra="forbid")

    product_id: StrictInt
    quantity: StrictInt = Field(gt=0)


class SellPayload(BaseModel):
    """Corpo de `POST /finances/register-sell`, exatamente como no contrato."""

    model_config = ConfigDict(extra="forbid")

    id: UUID4
    payment_method: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=50)]
    # Só é validado no pagamento em Dinheiro; nas outras formas é ignorado (ver check_received_value).
    received_value: Any = None
    client_id: StrictInt | None = None
    items: list[ItemPayload] = Field(min_length=1)

    @model_validator(mode="after")
    def check_unique_products(self) -> "SellPayload":
        seen: set[int] = set()
        for item in self.items:
            if item.product_id in seen:
                raise ValueError(f"o produto {item.product_id} aparece mais de uma vez na venda")
            seen.add(item.product_id)
        return self

    @model_validator(mode="after")
    def check_received_value(self) -> "SellPayload":
        if not self.is_cash:
            self.received_value = None
        elif self.received_value is not None:
            try:
                self.received_value = _RECEIVED_VALUE.validate_python(self.received_value)
            except ValidationError:
                raise ValueError(f"received_value deve ser um número entre 0 e {MAX_MONEY}") from None
        return self

    @property
    def is_cash(self) -> bool:
        return self.payment_method.casefold() == CASH_METHOD


# --- Resultado ---


@dataclass
class SaleResult:
    sell_id: str
    subtotal: Decimal
    discount: Decimal
    total: Decimal
    received: Decimal | None
    change: Decimal | None
    created: bool


# --- Regras ---


def discount_pct(discounts: dict | None, category: str | None) -> Decimal:
    """
    Percentual de desconto do cliente para a categoria do produto.

    Compara em minúsculas (chaves e categoria); sem a categoria, usa a chave
    `geral`; sem desconto, 0. O resultado fica entre 0 e 100.
    """
    if not discounts:
        return ZERO
    normalized = {str(key).strip().lower(): value for key, value in discounts.items()}
    key = (category or "").strip().lower()
    value = normalized[key] if key and key in normalized else normalized.get(GENERAL_DISCOUNT_KEY)
    if value is None or isinstance(value, bool):
        return ZERO
    try:
        pct = Decimal(str(value))
    except (InvalidOperation, ValueError):
        return ZERO
    if not pct.is_finite():
        return ZERO
    return min(max(pct, ZERO), HUNDRED)


def _cashier_identity(user: User) -> tuple[str, str]:
    profile = user.profile if isinstance(user.profile, dict) else {}
    register_number = profile.get("register_number")
    operator_name = profile.get("operator_name")
    if register_number in (None, "") or not isinstance(operator_name, str) or not operator_name.strip():
        raise ForbiddenError("Perfil de caixa incompleto: é preciso número do caixa e nome do operador para vender.")
    return str(register_number), operator_name.strip()


def _replay(sell: Sell) -> SaleResult:
    subtotal = sum((item.total_value for item in sell.items_sold), ZERO)
    return SaleResult(
        sell_id=sell.id,
        subtotal=subtotal,
        discount=subtotal - sell.total_value,
        total=sell.total_value,
        received=sell.received_value,
        change=sell.change,
        created=False,
    )


def _existing_sale(sell_id: str, register_number: str) -> SaleResult | None:
    sell = db.session.get(Sell, sell_id)
    if sell is None:
        return None
    if sell.id_caixa != register_number:
        raise ConflictError("Este id de venda já foi usado por outro caixa.")
    return _replay(sell)


def register_sale(payload: SellPayload, user: User) -> SaleResult:
    """
    Registra a venda e debita o estoque `Geral` na mesma transação.

    Raises:
        ForbiddenError: perfil de caixa incompleto.
        ResourceNotFoundError: produto ou cliente inexistente.
        InvalidInputError: dinheiro sem `received_value` ou com valor menor que o total.
        ConflictError: estoque insuficiente ou id de venda de outro caixa.
    """
    register_number, operator_name = _cashier_identity(user)
    sell_id = str(UUID(str(payload.id)))

    existing = _existing_sale(sell_id, register_number)
    if existing is not None:
        return existing

    discounts = None
    if payload.client_id is not None:
        client = db.session.get(Client, payload.client_id)
        if client is None:
            raise ResourceNotFoundError(f"Cliente {payload.client_id} não encontrado.")
        discounts = client.discounts

    lines = []
    for item in payload.items:
        product = db.session.get(Product, item.product_id)
        if product is None:
            raise ResourceNotFoundError(f"Produto {item.product_id} não encontrado.")
        unit_value = quantize(product.sale_value)
        line_total = quantize(unit_value * item.quantity)
        line_discount = quantize(line_total * discount_pct(discounts, product.category) / HUNDRED)
        lines.append((product, item.quantity, unit_value, line_total, line_discount))

    subtotal = sum((line[3] for line in lines), ZERO)
    discount = sum((line[4] for line in lines), ZERO)
    total = subtotal - discount
    if subtotal > Decimal(str(MAX_MONEY)):
        raise InvalidInputError(f"O total da venda não pode passar de {MAX_MONEY}.")

    received = change = None
    if payload.is_cash:
        if payload.received_value is None:
            raise InvalidInputError("Informe o valor recebido (received_value) para pagamento em Dinheiro.")
        received = quantize(payload.received_value)
        if received < total:
            raise InvalidInputError("O valor recebido é menor que o total da venda.")
        change = received - total

    try:
        geral = db.session.query(Stock).filter_by(name="Geral").with_for_update().one_or_none()
        if geral is None:
            raise ConflictError("Estoque 'Geral' não foi encontrado. A operação de venda está bloqueada.")

        for product, quantity, _, _, _ in lines:
            result = db.session.execute(
                db.update(stock_item)
                .where(
                    stock_item.c.stock_id == geral.id,
                    stock_item.c.product_id == product.id,
                    stock_item.c.quantity >= quantity,
                )
                .values(quantity=stock_item.c.quantity - quantity)
            )
            if result.rowcount == 0:
                raise ConflictError(f"Estoque insuficiente para o produto '{product.item}'.")

        sell = Sell(
            id=sell_id,
            id_caixa=register_number,
            operator=operator_name,
            sell_time=utcnow(),
            total_value=total,
            payment_method=payload.payment_method,
            received_value=received,
            change=change,
            client_id=payload.client_id,
        )
        db.session.add(sell)
        for product, quantity, unit_value, line_total, _ in lines:
            db.session.add(
                ItemSold(
                    sell_id=sell_id,
                    product_id=product.id,
                    product_name=product.item[:PRODUCT_NAME_MAX],
                    quantity=quantity,
                    unit_value=unit_value,
                    total_value=line_total,
                )
            )
        db.session.commit()
    except IntegrityError:
        # Corrida entre dois envios com o mesmo id: o outro gravou primeiro.
        db.session.rollback()
        existing = _existing_sale(sell_id, register_number)
        if existing is None:
            raise
        return existing
    except Exception:
        db.session.rollback()
        raise

    return SaleResult(
        sell_id=sell_id,
        subtotal=subtotal,
        discount=discount,
        total=total,
        received=received,
        change=change,
        created=True,
    )
