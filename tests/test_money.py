from decimal import Decimal

from utils.extensions import db
from utils.money import quantize, to_json


def test_quantize_meio_para_cima():
    assert quantize("0.025") == Decimal("0.03")
    assert quantize(3.897) == Decimal("3.90")


def test_to_json_devolve_float_ou_none():
    assert to_json(Decimal("12.90")) == 12.9
    assert isinstance(to_json(Decimal("12.90")), float)
    assert to_json(None) is None


def test_produto_serializa_dinheiro_como_numero(client, make_user, auth_header, make_product):
    p = make_product("Shampoo", Decimal("12.99"), category="Higiene")
    r = client.get(f"/bratz/products/{p.id}", headers=auth_header(make_user()))
    v = r.get_json()["data"]["sale_value"]
    assert isinstance(v, float) and v == 12.99


def test_coluna_sale_value_e_numeric(app):
    from sqlalchemy import inspect

    cols = {c["name"]: c for c in inspect(db.engine).get_columns("products")}
    assert str(cols["sale_value"]["type"]).startswith("NUMERIC(10, 2)")


def test_todas_as_colunas_de_dinheiro_sao_numeric(app):
    from sqlalchemy import inspect

    esperadas = {
        "products": ("purchase_value", "sale_value"),
        "sells": ("total_value", "received_value", "change"),
        "sold_items": ("unit_value", "total_value"),
    }
    insp = inspect(db.engine)
    for tabela, colunas in esperadas.items():
        tipos = {c["name"]: str(c["type"]) for c in insp.get_columns(tabela)}
        for coluna in colunas:
            assert tipos[coluna] == "NUMERIC(10, 2)", (tabela, coluna, tipos[coluna])


def test_criar_produto_grava_valor_quantizado(client, make_user, auth_header):
    owner = make_user(account_type="OWNER", privileges={"ALL": True})
    body = {"item": "Sabonete", "sale_value": 3.897, "purchase_value": 1.005}
    r = client.post("/bratz/products", json=body, headers=auth_header(owner))
    assert r.status_code == 201
    d = r.get_json()["data"]
    assert d["sale_value"] == 3.9 and isinstance(d["sale_value"], float)
    assert d["purchase_value"] == 1.01


def test_resumo_diario_devolve_numero(client, make_user, auth_header):
    owner = make_user(account_type="OWNER", privileges={"ALL": True})
    r = client.get("/bratz/finances/summary/daily", headers=auth_header(owner))
    assert r.status_code == 200
    # sem vendas: os totais em dinheiro são números (0 ou 0.0), nunca string
    assert all(
        not isinstance(v, str)
        for k, v in r.get_json()["data"].items()
        if k != "date" and v is not None and not isinstance(v, (dict, list))
    )


def _grava_venda(product):
    from models.finances import ItemSold, Sell

    sell = Sell(
        id="00000000-0000-4000-8000-0000000000aa",
        id_caixa="CX001",
        operator="Caixa Padrão",
        total_value=Decimal("25.98"),
        payment_method="Dinheiro",
        received_value=Decimal("30.00"),
        change=Decimal("4.02"),
    )
    db.session.add(sell)
    db.session.add(
        ItemSold(
            sell_id=sell.id,
            product_id=product.id,
            product_name=product.item,
            quantity=2,
            unit_value=Decimal("12.99"),
            total_value=Decimal("25.98"),
        )
    )
    db.session.commit()


def test_relatorios_com_venda_devolvem_numeros(client, make_user, auth_header, make_product):
    owner = make_user(account_type="OWNER", privileges={"ALL": True})
    produto = make_product("Shampoo", "12.99")
    produto.purchase_value = Decimal("5.50")
    db.session.commit()
    _grava_venda(produto)
    h = auth_header(owner)

    daily = client.get("/bratz/finances/summary/daily", headers=h).get_json()["data"]
    assert daily["total_revenue"] == 25.98 and isinstance(daily["total_revenue"], float)
    assert isinstance(daily["average_ticket"], float)

    monthly = client.get("/bratz/finances/summary/monthly", headers=h).get_json()["data"]
    assert monthly["total_revenue"] == 25.98

    flow = client.get("/bratz/finances/reports/sales-flow", headers=h).get_json()["data"]["sales_flow"]
    assert flow[0]["revenue"] == 25.98

    pm = client.get("/bratz/finances/reports/payment-methods", headers=h).get_json()["data"]["payment_summary"]
    assert pm[0]["total_revenue"] == 25.98

    margin = client.get("/bratz/finances/reports/profit-margin", headers=h).get_json()["data"]
    assert (margin["total_revenue"], margin["total_cost_of_goods"], margin["gross_profit"]) == (25.98, 11.0, 14.98)
    assert all(isinstance(margin[k], float) for k in ("total_revenue", "total_cost_of_goods", "gross_profit"))


def test_historico_do_caixa_devolve_numeros(client, make_user, auth_header, make_product):
    caixa = make_user()
    _grava_venda(make_product("Shampoo", "12.99"))
    r = client.get("/bratz/finances/specific/CX001/sells", headers=auth_header(caixa))
    assert r.status_code == 200
    venda = r.get_json()["data"]["sells"][0]
    assert (venda["total_value"], venda["received_value"], venda["change"]) == (25.98, 30.0, 4.02)
    assert all(isinstance(venda[k], float) for k in ("total_value", "received_value", "change"))
    item = venda["items_sold"][0]
    assert (item["unit_value"], item["total_value"]) == (12.99, 25.98)
    assert isinstance(item["unit_value"], float)


def test_editar_produto_grava_valor_quantizado(client, make_user, auth_header, make_product):
    owner = make_user(account_type="OWNER", privileges={"ALL": True})
    p = make_product("Shampoo", "12.99")
    r = client.put(f"/bratz/products/{p.id}", json={"sale_value": 2.345}, headers=auth_header(owner))
    assert r.status_code == 200
    assert r.get_json()["data"]["sale_value"] == 2.35


def test_valor_acima_do_limite_da_coluna_responde_400(client, make_user, auth_header):
    owner = make_user(account_type="OWNER", privileges={"ALL": True})
    h = auth_header(owner)
    assert client.post("/bratz/products", json={"item": "Caro", "sale_value": 1e9}, headers=h).status_code == 400
    body = {"item": "Caro", "sale_value": 10, "purchase_value": 1e9}
    assert client.post("/bratz/products", json=body, headers=h).status_code == 400
