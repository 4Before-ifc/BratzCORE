"""
Blueprint para Gerenciamento Financeiro
---------------------------------------
Este módulo contém todas as rotas da API relacionadas a operações financeiras,
incluindo o registro de vendas e a geração de relatórios e resumos analíticos
para o BratzADM.
"""

from datetime import date, datetime, timedelta
from decimal import Decimal

from flask import Blueprint, g, request
from pydantic import ValidationError
from sqlalchemy import and_, case, extract, func

import utils.auth as auth_utils
from models.finances import ItemSold, Sell
from models.product import Product
from services.sales import SellPayload, register_sale
from utils.error_handling import InvalidInputError
from utils.extensions import db
from utils.money import to_json
from utils.responses import error_response, success_response
from utils.time import utcnow

finances_bp = Blueprint("finances", __name__)


# --- Funções Auxiliares ---


def _describe_validation_errors(error: ValidationError) -> str:
    """Resume os erros do Pydantic em uma linha legível (campo: problema), sem repetir a entrada."""
    parts = []
    for err in error.errors():
        location = ".".join(str(part) for part in err["loc"]) or "corpo"
        parts.append(f"{location}: {err['msg']}")
    return "; ".join(parts)


def _parse_date_or_default(date_str: str | None, default_date: date) -> date:
    """Converte uma string YYYY-MM-DD para um objeto date, com um fallback seguro."""
    if not date_str:
        return default_date
    try:
        return datetime.strptime(date_str, "%Y-%m-%d").date()
    except (ValueError, TypeError):
        return default_date


def _sales_summary(period_filter) -> dict:
    """Receita, nº de vendas e itens vendidos do período, contando cada venda uma única vez."""
    sales = db.session.query(func.sum(Sell.total_value), func.count(Sell.id)).filter(period_filter).one()
    items_sold = (
        db.session.query(func.sum(ItemSold.quantity))
        .join(Sell, ItemSold.sell_id == Sell.id)
        .filter(period_filter)
        .scalar()
    )
    total_revenue = sales[0] or Decimal("0")
    total_sales_count = sales[1] or 0
    return {
        "total_revenue": to_json(total_revenue),
        "total_sales_count": total_sales_count,
        "total_items_sold": int(items_sold or 0),
        "average_ticket": to_json(total_revenue / total_sales_count) if total_sales_count > 0 else 0.0,
    }


# ==================================
# ==== OPERAÇÕES BÁSICAS DE VENDA ====
# ==================================


@finances_bp.route("/finances/register-sell", methods=["POST"])
@auth_utils.token_required
@auth_utils.privilege_required("DOWN_STORAGE")  # Apenas caixas podem registrar vendas
def register_sell():
    """
    Registra uma venda conforme `docs/contrato-venda.md`: os valores são calculados
    no servidor e o estoque 'Geral' é debitado na mesma transação.

    Responde 201 para venda nova e 200 para reenvio do mesmo `id` pelo mesmo caixa.
    """
    data = request.get_json(silent=True)
    try:
        payload = SellPayload.model_validate(data if data is not None else {})
    except ValidationError as e:
        raise InvalidInputError(f"Dados da venda inválidos: {_describe_validation_errors(e)}") from None

    result = register_sale(payload, g.current_user)
    return success_response(
        "Venda registrada com sucesso!",
        {
            "sell_id": result.sell_id,
            "subtotal_value": to_json(result.subtotal),
            "discount_value": to_json(result.discount),
            "total_value": to_json(result.total),
            "received_value": to_json(result.received),
            "change": to_json(result.change),
        },
        201 if result.created else 200,
    )


@finances_bp.route("/finances/sells", methods=["GET"])
@auth_utils.token_required
@auth_utils.admin_required
def get_all_sells():
    """Retorna todas as vendas. Requer privilégio de Administrador."""
    sells = Sell.query.order_by(Sell.sell_time.desc()).all()
    sells_data = [s.to_dict() for s in sells]
    return success_response("Vendas recuperadas com sucesso.", {"sells": sells_data})


@finances_bp.route("/finances/specific/<string:cashier_id>/sells", methods=["GET"])
@auth_utils.token_required
def get_specific_sells(cashier_id: str):
    """Retorna as vendas de um caixa específico."""
    user = g.current_user
    is_admin = user.privileges.get("ALL", False) or user.privileges.get("ADMIN", False)

    if not is_admin:
        profile = user.profile if isinstance(user.profile, dict) else {}
        register_number = profile.get("register_number")
        if user.account_type != "CAIXA" or register_number in (None, "") or str(register_number) != cashier_id:
            return error_response("Acesso negado.", 403)

    query = Sell.query.filter_by(id_caixa=cashier_id)
    if not is_admin:
        query = query.filter(Sell.sell_time >= utcnow() - timedelta(days=7))

    sells = query.order_by(Sell.sell_time.desc()).all()
    sells_data = [s.to_dict() for s in sells]
    return success_response(f"Vendas para o caixa {cashier_id} recuperadas.", {"sells": sells_data})


# ==================================
# ==== RESUMOS E RELATÓRIOS ====
# ==================================


@finances_bp.route("/finances/summary/daily", methods=["GET"])
@auth_utils.token_required
@auth_utils.privilege_required("FINANCE")
def get_daily_summary():
    """Retorna um resumo financeiro para um dia específico."""
    target_date = _parse_date_or_default(request.args.get("date"), date.today())

    response_data = {
        "date": target_date.isoformat(),
        **_sales_summary(func.date(Sell.sell_time) == target_date),
    }
    return success_response(f"Resumo para a data {target_date.strftime('%d/%m/%Y')}.", response_data)


@finances_bp.route("/finances/summary/monthly", methods=["GET"])
@auth_utils.token_required
@auth_utils.privilege_required("FINANCE")
def get_monthly_summary():
    """Retorna um resumo financeiro para um mês e ano específicos."""
    today = date.today()
    year = request.args.get("year", today.year, type=int)
    month = request.args.get("month", today.month, type=int)

    response_data = {
        "month": f"{str(month).zfill(2)}/{year}",
        **_sales_summary(and_(extract("year", Sell.sell_time) == year, extract("month", Sell.sell_time) == month)),
    }
    return success_response(f"Resumo para o mês {month}/{year}.", response_data)


@finances_bp.route("/finances/reports/sales-flow", methods=["GET"])
@auth_utils.token_required
@auth_utils.privilege_required("FINANCE")
def get_sales_flow_report():
    """Retorna o faturamento diário em um período, ideal para gráficos."""
    start_date = _parse_date_or_default(request.args.get("start_date"), date.today() - timedelta(days=30))
    end_date = _parse_date_or_default(request.args.get("end_date"), date.today())

    results = (
        db.session.query(
            func.date(Sell.sell_time).label("sale_date"), func.sum(Sell.total_value).label("daily_revenue")
        )
        .filter(Sell.sell_time.between(start_date, end_date + timedelta(days=1)))
        .group_by("sale_date")
        .order_by("sale_date")
        .all()
    )

    sales_flow = [{"date": r.sale_date.isoformat(), "revenue": to_json(r.daily_revenue)} for r in results]

    response_data = {"start_date": start_date.isoformat(), "end_date": end_date.isoformat(), "sales_flow": sales_flow}
    return success_response("Fluxo de vendas recuperado.", response_data)


@finances_bp.route("/finances/reports/payment-methods", methods=["GET"])
@auth_utils.token_required
@auth_utils.privilege_required("FINANCE")
def get_payment_methods_report():
    """Agrupa o faturamento por método de pagamento em um período."""
    start_date = _parse_date_or_default(request.args.get("start_date"), date.today() - timedelta(days=30))
    end_date = _parse_date_or_default(request.args.get("end_date"), date.today())

    results = (
        db.session.query(
            Sell.payment_method,
            func.sum(Sell.total_value).label("total_revenue"),
            func.count(Sell.id).label("sales_count"),
        )
        .filter(Sell.sell_time.between(start_date, end_date + timedelta(days=1)))
        .group_by(Sell.payment_method)
        .order_by(func.sum(Sell.total_value).desc())
        .all()
    )

    payment_summary = [
        {"method": r.payment_method, "total_revenue": to_json(r.total_revenue), "sales_count": r.sales_count}
        for r in results
    ]

    response_data = {
        "start_date": start_date.isoformat(),
        "end_date": end_date.isoformat(),
        "payment_summary": payment_summary,
    }
    return success_response("Relatório por método de pagamento gerado.", response_data)


@finances_bp.route("/finances/reports/profit-margin", methods=["GET"])
@auth_utils.token_required
@auth_utils.privilege_required("FINANCE")
def get_profit_margin_report():
    """Calcula o lucro bruto e a margem de lucro para um período."""
    start_date = _parse_date_or_default(request.args.get("start_date"), date.today() - timedelta(days=30))
    end_date = _parse_date_or_default(request.args.get("end_date"), date.today())

    # Soma dos itens de cada venda, para ratear o desconto da venda entre os itens.
    items_total = (
        db.session.query(ItemSold.sell_id, func.sum(ItemSold.total_value).label("items_total"))
        .group_by(ItemSold.sell_id)
        .subquery()
    )
    net_item_revenue = case(
        (items_total.c.items_total > 0, ItemSold.total_value * Sell.total_value / items_total.c.items_total),
        else_=0,
    )
    report = (
        db.session.query(
            func.sum(net_item_revenue).label("total_revenue"),
            func.sum(ItemSold.quantity * Product.purchase_value).label("total_cost_of_goods"),
        )
        .join(Sell, ItemSold.sell_id == Sell.id)
        .join(items_total, items_total.c.sell_id == Sell.id)
        .join(Product, ItemSold.product_id == Product.id)
        .filter(Product.purchase_value.isnot(None))
        .filter(Sell.sell_time.between(start_date, end_date + timedelta(days=1)))
        .one()
    )

    total_revenue = report.total_revenue or Decimal("0")
    total_cost = report.total_cost_of_goods or Decimal("0")
    gross_profit = total_revenue - total_cost

    response_data = {
        "start_date": start_date.isoformat(),
        "end_date": end_date.isoformat(),
        "total_revenue": to_json(total_revenue),
        "total_cost_of_goods": to_json(total_cost),
        "gross_profit": to_json(gross_profit),
        "profit_margin_percent": float(gross_profit / total_revenue * 100) if total_revenue > 0 else 0.0,
    }
    return success_response("Relatório de margem de lucro gerado.", response_data)
