"""Exclusão de clientes."""

import uuid

from models.client import Client
from models.finances import Sell
from utils.extensions import db


def test_excluir_cliente_com_venda_da_409_e_nao_apaga_nada(
    client, make_user, auth_header, make_client, make_stock, make_product
):
    make_stock("Geral")
    produto = make_product("Item", "10.00")
    cliente = make_client()
    caixa = auth_header(make_user())
    venda_id = str(uuid.uuid4())
    r = client.post(
        "/bratz/finances/register-sell",
        json={
            "id": venda_id,
            "payment_method": "Cartão de Débito",
            "client_id": cliente.id,
            "items": [{"product_id": produto.id, "quantity": 1}],
        },
        headers=caixa,
    )
    assert r.status_code == 201, r.get_json()

    admin = auth_header(make_user(account_type="ADMIN", privileges={"ALL": True}))
    r = client.delete(f"/bratz/clients/{cliente.id}", headers=admin)
    assert r.status_code == 409
    assert r.get_json()["status"] == "error"

    db.session.expire_all()
    assert db.session.get(Client, cliente.id) is not None
    assert db.session.get(Sell, venda_id).client_id == cliente.id


def test_excluir_cliente_sem_venda_funciona(client, make_user, auth_header, make_client):
    cliente = make_client()
    admin = auth_header(make_user(account_type="ADMIN", privileges={"ALL": True}))
    r = client.delete(f"/bratz/clients/{cliente.id}", headers=admin)
    assert r.status_code == 200
    assert db.session.get(Client, cliente.id) is None
