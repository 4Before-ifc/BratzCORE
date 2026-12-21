"""Registro de venda calculado no servidor (docs/contrato-venda.md)."""

import uuid
from decimal import Decimal

import pytest
from sqlalchemy import select

from models.finances import ItemSold, Sell
from models.stock import Stock, stock_item
from utils.extensions import db

URL = "/bratz/finances/register-sell"


class Cenario:
    pass


@pytest.fixture
def cenario(make_stock, make_product, make_client, make_user, auth_header, client):
    c = Cenario()
    c.geral = make_stock("Geral")
    c.shampoo = make_product("Shampoo", "12.99", category="Higiene", geral_qty=100)
    c.coca = make_product("Coca-Cola 2L", "9.99", category="Bebidas", geral_qty=150)
    c.chaveiro = make_product("Chaveiro", "41.99", category="Acessórios", geral_qty=1)
    c.cliente = make_client(discounts={"higiene": 15.0, "geral": 5.0})
    c.caixa = make_user()
    c.headers = auth_header(c.caixa)
    c.http = client
    return c


def venda(c, **extra):
    body = {
        "id": str(uuid.uuid4()),
        "payment_method": "Dinheiro",
        "received_value": 50,
        "items": [
            {"product_id": c.shampoo.id, "quantity": 2},
            {"product_id": c.coca.id, "quantity": 1},
        ],
    }
    body.update(extra)
    return body


def post(c, body, headers=None):
    return c.http.post(URL, json=body, headers=headers or c.headers)


def qtd_geral(product):
    geral = Stock.query.filter_by(name="Geral").one()
    return db.session.execute(
        select(stock_item.c.quantity).where(stock_item.c.stock_id == geral.id, stock_item.c.product_id == product.id)
    ).scalar_one()


def test_calcula_desconto_por_categoria_e_geral(cenario):
    r = post(cenario, venda(cenario, client_id=cenario.cliente.id))
    assert r.status_code == 201
    d = r.get_json()["data"]
    assert (d["subtotal_value"], d["discount_value"], d["total_value"]) == (35.97, 4.40, 31.57)
    assert (d["received_value"], d["change"]) == (50.0, 18.43)


def test_resposta_traz_sell_id_e_formato_do_contrato(cenario):
    body = venda(cenario)
    r = post(cenario, body)
    assert r.status_code == 201
    j = r.get_json()
    assert j["status"] == "success" and j["message"] == "Venda registrada com sucesso!"
    assert set(j["data"]) == {"sell_id", "subtotal_value", "discount_value", "total_value", "received_value", "change"}
    assert j["data"]["sell_id"] == body["id"]


def test_sem_cliente_sem_desconto(cenario):
    r = post(cenario, venda(cenario))
    assert r.status_code == 201
    d = r.get_json()["data"]
    assert d["discount_value"] == 0.0
    assert d["total_value"] == 35.97


def test_client_id_null_aceito(cenario):
    r = post(cenario, venda(cenario, client_id=None))
    assert r.status_code == 201
    assert r.get_json()["data"]["total_value"] == 35.97


def test_campo_extra_recusado(cenario):
    r = post(cenario, venda(cenario, total_value=1.0))
    assert r.status_code == 400
    assert r.get_json()["status"] == "error"
    assert Sell.query.count() == 0


def test_campo_extra_no_item_recusado(cenario):
    body = venda(cenario)
    body["items"][0]["unit_value"] = 0.01
    assert post(cenario, body).status_code == 400


def test_item_repetido_recusado(cenario):
    body = venda(
        cenario,
        items=[{"product_id": cenario.shampoo.id, "quantity": 1}, {"product_id": cenario.shampoo.id, "quantity": 2}],
    )
    r = post(cenario, body)
    assert r.status_code == 400
    assert Sell.query.count() == 0


def test_dinheiro_sem_received_value(cenario):
    r = post(cenario, venda(cenario, received_value=None))
    assert r.status_code == 400
    assert Sell.query.count() == 0


def test_dinheiro_minusculo_tambem_exige_received_value(cenario):
    body = venda(cenario, payment_method="dinheiro")
    del body["received_value"]
    assert post(cenario, body).status_code == 400


def test_dinheiro_com_valor_menor_que_total(cenario):
    r = post(cenario, venda(cenario, received_value=10))
    assert r.status_code == 400
    assert Sell.query.count() == 0
    assert qtd_geral(cenario.shampoo) == 100


def test_pix_devolve_received_e_change_nulos(cenario):
    r = post(cenario, venda(cenario, payment_method="Pix", received_value=50))
    assert r.status_code == 201
    d = r.get_json()["data"]
    assert d["received_value"] is None
    assert d["change"] is None
    sell = db.session.get(Sell, d["sell_id"])
    assert sell.received_value is None and sell.change is None


def test_payment_method_vazio_recusado(cenario):
    assert post(cenario, venda(cenario, payment_method="  ")).status_code == 400


def test_sem_itens_recusado(cenario):
    assert post(cenario, venda(cenario, items=[])).status_code == 400


def test_quantidade_zero_recusada(cenario):
    body = venda(cenario, items=[{"product_id": cenario.shampoo.id, "quantity": 0}])
    assert post(cenario, body).status_code == 400


def test_produto_inexistente_404(cenario):
    body = venda(cenario, items=[{"product_id": 999999, "quantity": 1}])
    r = post(cenario, body)
    assert r.status_code == 404
    assert Sell.query.count() == 0


def test_cliente_inexistente_404(cenario):
    r = post(cenario, venda(cenario, client_id=999999))
    assert r.status_code == 404
    assert Sell.query.count() == 0


def test_estoque_insuficiente_409_sem_efeito(cenario):
    body = venda(
        cenario,
        payment_method="Pix",
        items=[{"product_id": cenario.shampoo.id, "quantity": 2}, {"product_id": cenario.chaveiro.id, "quantity": 2}],
    )
    r = post(cenario, body)
    assert r.status_code == 409
    assert "Chaveiro" in r.get_json()["message"]
    db.session.expire_all()
    assert qtd_geral(cenario.chaveiro) == 1
    assert qtd_geral(cenario.shampoo) == 100
    assert Sell.query.count() == 0
    assert ItemSold.query.count() == 0


def test_produto_sem_linha_no_geral_409(cenario, make_product):
    sem_estoque = make_product("Sabonete", "3.50", category="Higiene", geral_qty=None)
    body = venda(cenario, payment_method="Pix", items=[{"product_id": sem_estoque.id, "quantity": 1}])
    r = post(cenario, body)
    assert r.status_code == 409
    assert "Sabonete" in r.get_json()["message"]
    assert Sell.query.count() == 0


def test_operador_e_caixa_vem_do_token(cenario):
    r = post(cenario, venda(cenario))
    assert r.status_code == 201
    sell = db.session.get(Sell, r.get_json()["data"]["sell_id"])
    assert sell.operator == "Caixa Padrão"
    assert sell.id_caixa == "CX001"


def test_nome_do_produto_vem_do_banco(cenario):
    r = post(cenario, venda(cenario))
    assert r.status_code == 201
    item = ItemSold.query.filter_by(sell_id=r.get_json()["data"]["sell_id"], product_id=cenario.shampoo.id).one()
    assert item.product_name == "Shampoo"
    assert item.unit_value == Decimal("12.99")
    assert item.total_value == Decimal("25.98")


def test_total_gravado_e_o_calculado(cenario):
    r = post(cenario, venda(cenario, client_id=cenario.cliente.id))
    sell = db.session.get(Sell, r.get_json()["data"]["sell_id"])
    assert sell.total_value == Decimal("31.57")
    assert sell.received_value == Decimal("50.00")
    assert sell.change == Decimal("18.43")
    assert sell.client_id == cenario.cliente.id


def test_perfil_incompleto_403(cenario, make_user, auth_header):
    sem_perfil = make_user(profile={})
    r = post(cenario, venda(cenario), headers=auth_header(sem_perfil))
    assert r.status_code == 403
    assert Sell.query.count() == 0


def test_sem_privilegio_403(cenario, make_user, auth_header):
    sem_privilegio = make_user(account_type="CUSTOM", privileges={"DOWN_STORAGE": False})
    assert post(cenario, venda(cenario), headers=auth_header(sem_privilegio)).status_code == 403


def test_sem_token_401(cenario):
    assert cenario.http.post(URL, json=venda(cenario)).status_code == 401


def test_estoque_geral_debitado(cenario):
    assert post(cenario, venda(cenario)).status_code == 201
    db.session.expire_all()
    assert qtd_geral(cenario.shampoo) == 98
    assert qtd_geral(cenario.coca) == 149


def test_reenvio_mesmo_id_200_sem_debitar(cenario):
    body = venda(cenario, client_id=cenario.cliente.id)
    r1 = post(cenario, body)
    r2 = post(cenario, body)
    assert r1.status_code == 201
    assert r2.status_code == 200
    assert r2.get_json()["data"] == r1.get_json()["data"]
    db.session.expire_all()
    assert qtd_geral(cenario.shampoo) == 98
    assert Sell.query.count() == 1


def test_id_de_outro_caixa_409(cenario, make_user, auth_header):
    body = venda(cenario)
    assert post(cenario, body).status_code == 201
    outro = make_user(profile={"register_number": "CX002", "operator_name": "Outro Caixa"})
    r = post(cenario, body, headers=auth_header(outro))
    assert r.status_code == 409
    db.session.expire_all()
    assert qtd_geral(cenario.shampoo) == 98


def test_arredondamento_meio_para_cima(cenario, make_product, make_client):
    bala = make_product("Bala", "0.20", category="Doces", geral_qty=10)
    cliente = make_client(discounts={"geral": 12.5})
    body = venda(cenario, payment_method="Pix", client_id=cliente.id, items=[{"product_id": bala.id, "quantity": 1}])
    r = post(cenario, body)
    assert r.status_code == 201
    d = r.get_json()["data"]
    assert d["discount_value"] == 0.03
    assert d["total_value"] == 0.17


def test_categoria_com_acento_e_maiuscula(cenario, make_client):
    cliente = make_client(discounts={"acessórios": 10.0})
    body = venda(
        cenario,
        payment_method="Pix",
        client_id=cliente.id,
        items=[{"product_id": cenario.chaveiro.id, "quantity": 1}],
    )
    r = post(cenario, body)
    assert r.status_code == 201
    d = r.get_json()["data"]
    assert d["discount_value"] == 4.20
    assert d["total_value"] == 37.79


def test_desconto_acima_de_100_limitado(cenario, make_client):
    cliente = make_client(discounts={"geral": 150.0})
    body = venda(
        cenario, payment_method="Pix", client_id=cliente.id, items=[{"product_id": cenario.coca.id, "quantity": 1}]
    )
    r = post(cenario, body)
    assert r.status_code == 201
    d = r.get_json()["data"]
    assert d["total_value"] == 0.0
    assert d["discount_value"] == 9.99


def test_erro_nao_vaza_detalhes(cenario):
    r = post(cenario, venda(cenario, received_value=None))
    assert set(r.get_json()) == {"status", "message"}


def test_discount_pct_regras():
    from services.sales import discount_pct

    assert discount_pct(None, "Higiene") == Decimal("0")
    assert discount_pct({}, "Higiene") == Decimal("0")
    assert discount_pct({"higiene": 15.0, "geral": 5.0}, "Higiene") == Decimal("15")
    assert discount_pct({"higiene": 15.0, "geral": 5.0}, "Bebidas") == Decimal("5")
    assert discount_pct({"higiene": 15.0, "geral": 5.0}, None) == Decimal("5")
    assert discount_pct({"Acessórios": 10.0}, "ACESSÓRIOS") == Decimal("10")
    assert discount_pct({"geral": 150.0}, "Bebidas") == Decimal("100")
    assert discount_pct({"geral": -5.0}, "Bebidas") == Decimal("0")
    assert discount_pct({"higiene": 0, "geral": 5.0}, "Higiene") == Decimal("0")


def test_nome_longo_do_produto_nao_quebra_a_venda(cenario, make_product):
    nome = "Produto " + "x" * 200
    longo = make_product(nome, "1.00", geral_qty=5)
    r = post(cenario, venda(cenario, payment_method="Pix", items=[{"product_id": longo.id, "quantity": 1}]))
    assert r.status_code == 201
    item = ItemSold.query.filter_by(sell_id=r.get_json()["data"]["sell_id"]).one()
    assert item.product_name == nome[:150]


@pytest.mark.parametrize("valor", [-1, "abc", 1e12, {"x": 1}])
def test_pix_ignora_received_value_invalido(cenario, valor):
    r = post(cenario, venda(cenario, payment_method="Pix", received_value=valor))
    assert r.status_code == 201
    d = r.get_json()["data"]
    assert d["received_value"] is None
    assert d["change"] is None


@pytest.mark.parametrize("valor", [-1, "abc", "50", True, 1e12])
def test_dinheiro_com_received_value_invalido_400(cenario, valor):
    r = post(cenario, venda(cenario, payment_method="DINHEIRO", received_value=valor))
    assert r.status_code == 400
    assert set(r.get_json()) == {"status", "message"}
    assert Sell.query.count() == 0
