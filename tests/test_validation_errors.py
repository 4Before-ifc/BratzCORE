"""Entradas inválidas que antes terminavam em 500: agora 400/403 e nada gravado."""

import uuid

import pytest

from models.client import Client
from models.finances import Sell
from models.user import User
from utils.extensions import db

REGISTER = "/bratz/finances/register-sell"
ACCOUNTS = "/bratz/accounts"


@pytest.fixture
def admin(make_user, auth_header):
    return auth_header(make_user(account_type="ADMIN", privileges={"ALL": True}))


def raw(http, method, url, headers, body):
    """Envia `body` como JSON bruto (inclusive formatos que não são objeto)."""
    return http.open(url, method=method, data=body, content_type="application/json", headers=headers)


# --- Problema 5: caixa sem perfil no histórico ---


def test_historico_de_usuario_sem_perfil_da_403(client, make_user, auth_header):
    user = make_user(account_type="CAIXA")
    user.profile = None
    db.session.commit()
    r = client.get("/bratz/finances/specific/CX001/sells", headers=auth_header(user))
    assert r.status_code == 403


# --- Problema 6: corpo que não é objeto ---

NOT_OBJECTS = ["[1, 2]", "5", '"texto"', "null", ""]


@pytest.mark.parametrize("body", NOT_OBJECTS)
def test_desconto_do_cliente_com_corpo_invalido_da_400(client, admin, make_client, body):
    cliente = make_client()
    r = raw(client, "POST", f"/bratz/clients/{cliente.id}/discounts", admin, body)
    assert r.status_code == 400, r.get_json()
    db.session.expire_all()
    assert db.session.get(Client, cliente.id).discounts == {}


@pytest.mark.parametrize("body", NOT_OBJECTS)
@pytest.mark.parametrize("method,suffix", [("POST", ""), ("PATCH", "/quantity")])
def test_estoque_com_corpo_invalido_da_400(client, admin, make_stock, make_product, method, suffix, body):
    stock = make_stock("Loja")
    produto = make_product("Item", "10.00", geral_qty=None)
    r = raw(client, method, f"/bratz/stocks/{stock.id}/products/{produto.id}{suffix}", admin, body)
    assert r.status_code == 400, r.get_json()
    linhas = db.session.execute(db.text("SELECT count(*) FROM stock_item")).scalar_one()
    assert linhas == 0


# --- Problema 8: valores acima do tamanho das colunas ---


@pytest.fixture
def loja(client, make_stock, make_product, make_user, auth_header):
    make_stock("Geral")
    produto = make_product("Item caro", "99999999.99", geral_qty=10)

    class L:
        pass

    ctx = L()
    ctx.http = client
    ctx.produto = produto
    ctx.headers = auth_header(make_user())
    return ctx


def test_venda_com_total_acima_do_limite_da_400(loja):
    body = {
        "id": str(uuid.uuid4()),
        "payment_method": "Cartão de Débito",
        "items": [{"product_id": loja.produto.id, "quantity": 2}],
    }
    r = loja.http.post(REGISTER, json=body, headers=loja.headers)
    assert r.status_code == 400, r.get_json()
    assert Sell.query.count() == 0
    assert db.session.execute(db.text("SELECT quantity FROM stock_item")).scalar_one() == 10


def test_venda_com_received_value_acima_do_limite_da_400(loja):
    body = {
        "id": str(uuid.uuid4()),
        "payment_method": "Dinheiro",
        "received_value": 100000000,
        "items": [{"product_id": loja.produto.id, "quantity": 1}],
    }
    r = loja.http.post(REGISTER, json=body, headers=loja.headers)
    assert r.status_code == 400, r.get_json()
    assert Sell.query.count() == 0


def test_operator_name_acima_de_100_caracteres_da_400(client, admin):
    r = client.post(
        ACCOUNTS,
        json={
            "email": "caixa@teste.com",
            "password": "SenhaTeste123!",
            "account_type": "CAIXA",
            "profile": {"register_number": "CX010", "operator_name": "x" * 101},
        },
        headers=admin,
    )
    assert r.status_code == 400, r.get_json()
    assert User.query.filter_by(email="caixa@teste.com").first() is None
