"""Resumos diário/mensal e relatório de margem de lucro."""

import uuid
from datetime import datetime, timezone
from decimal import Decimal

import pytest

from models.finances import Sell
from utils.extensions import db

REGISTER = "/bratz/finances/register-sell"
DAILY = "/bratz/finances/summary/daily"
MONTHLY = "/bratz/finances/summary/monthly"
MARGIN = "/bratz/finances/reports/profit-margin"


@pytest.fixture
def ctx(client, make_stock, make_product, make_client, make_user, auth_header):
    class Ctx:
        pass

    c = Ctx()
    c.http = client
    c.make_client = make_client
    make_stock("Geral")
    c.a = make_product("Item A", "10.00", category="Higiene", geral_qty=100)
    c.b = make_product("Item B", "20.00", category="Bebidas", geral_qty=100)
    c.c = make_product("Item C", "5.50", category="Bebidas", geral_qty=100)
    c.caixa = auth_header(make_user())
    c.admin = auth_header(make_user(account_type="ADMIN", privileges={"ALL": True}))
    return c


def vender(c, items, **extra):
    body = {
        "id": str(uuid.uuid4()),
        "payment_method": "Cartão de Débito",
        "items": [{"product_id": p.id, "quantity": q} for p, q in items],
    }
    body.update(extra)
    r = c.http.post(REGISTER, json=body, headers=c.caixa)
    assert r.status_code == 201, r.get_json()
    return r.get_json()["data"]


def duas_vendas(c):
    v1 = vender(c, [(c.a, 2), (c.b, 1), (c.c, 3)])
    v2 = vender(c, [(c.a, 1)])
    return v1, v2


def confere_resumo(d, v1, v2):
    assert d["total_sales_count"] == 2
    assert d["total_revenue"] == pytest.approx(v1["total_value"] + v2["total_value"])
    assert d["total_items_sold"] == 2 + 1 + 3 + 1
    assert d["average_ticket"] == pytest.approx((v1["total_value"] + v2["total_value"]) / 2)


def test_resumo_diario_conta_cada_venda_uma_vez(ctx):
    v1, v2 = duas_vendas(ctx)
    r = ctx.http.get(f"{DAILY}?date={datetime.now(timezone.utc).date().isoformat()}", headers=ctx.admin)
    assert r.status_code == 200
    confere_resumo(r.get_json()["data"], v1, v2)


def test_resumo_mensal_conta_cada_venda_uma_vez(ctx):
    v1, v2 = duas_vendas(ctx)
    hoje = datetime.now(timezone.utc).date()
    r = ctx.http.get(f"{MONTHLY}?year={hoje.year}&month={hoje.month}", headers=ctx.admin)
    assert r.status_code == 200
    confere_resumo(r.get_json()["data"], v1, v2)


def test_resumo_vazio(ctx):
    r = ctx.http.get(f"{DAILY}?date=2000-01-01", headers=ctx.admin)
    d = r.get_json()["data"]
    assert (d["total_sales_count"], d["total_revenue"], d["total_items_sold"], d["average_ticket"]) == (0, 0, 0, 0)


def test_margem_usa_receita_liquida_do_desconto(ctx):
    ctx.a.purchase_value = Decimal("4.00")
    ctx.b.purchase_value = Decimal("8.00")

    db.session.commit()
    cliente = ctx.make_client(discounts={"higiene": 10.0})
    v = vender(ctx, [(ctx.a, 2), (ctx.b, 1)], client_id=cliente.id)
    assert v["discount_value"] > 0

    r = ctx.http.get(MARGIN, headers=ctx.admin)
    assert r.status_code == 200
    d = r.get_json()["data"]
    assert Sell.query.one().total_value == Decimal(str(v["total_value"]))
    assert d["total_revenue"] == pytest.approx(v["total_value"])
    custo = 2 * 4.00 + 8.00
    assert d["total_cost_of_goods"] == pytest.approx(custo)
    lucro = v["total_value"] - custo
    assert d["gross_profit"] == pytest.approx(lucro)
    assert d["profit_margin_percent"] == pytest.approx(lucro / v["total_value"] * 100)


@pytest.mark.parametrize(
    "profile", [{"operator_name": "Sem numero"}, {"register_number": None}, {"register_number": ""}]
)
def test_caixa_sem_register_number_nao_acessa_historico_none(client, make_user, auth_header, profile):
    user = make_user(profile=profile)
    for alvo in ("None", ""):
        if alvo:
            r = client.get(f"/bratz/finances/specific/{alvo}/sells", headers=auth_header(user))
            assert r.status_code == 403
