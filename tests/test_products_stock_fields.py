"""quantity_available_for_sale: quantidade no estoque Geral nas respostas de produto."""

import pytest

from models.stock import stock_item
from utils.extensions import db

PRODUCTS = "/bratz/products"


@pytest.fixture
def admin(make_user, auth_header):
    return auth_header(make_user(account_type="ADMIN", privileges={"ALL": True}))


@pytest.fixture
def produtos(make_stock, make_product):
    """Um produto com 5 no Geral e 7 em outro estoque; outro só no outro estoque (3)."""
    geral = make_stock("Geral")
    deposito = make_stock("Deposito")
    com_geral = make_product("Com Geral", "10.00", geral_qty=5)
    sem_geral = make_product("Sem Geral", "20.00", geral_qty=None)
    db.session.execute(db.insert(stock_item).values(stock_id=deposito.id, product_id=com_geral.id, quantity=7))
    db.session.execute(db.insert(stock_item).values(stock_id=deposito.id, product_id=sem_geral.id, quantity=3))
    db.session.commit()
    return com_geral, sem_geral, geral


def test_listagem_traz_quantidade_disponivel_para_venda(client, admin, produtos):
    com_geral, sem_geral, _ = produtos
    r = client.get(PRODUCTS, headers=admin)
    assert r.status_code == 200
    por_id = {p["id"]: p for p in r.get_json()["data"]["products"]}
    assert por_id[com_geral.id]["quantity_in_stock"] == 12
    assert por_id[com_geral.id]["quantity_available_for_sale"] == 5
    assert por_id[sem_geral.id]["quantity_in_stock"] == 3
    assert por_id[sem_geral.id]["quantity_available_for_sale"] == 0


def test_detalhe_traz_quantidade_disponivel_para_venda(client, admin, produtos):
    com_geral, sem_geral, _ = produtos
    d = client.get(f"{PRODUCTS}/{com_geral.id}", headers=admin).get_json()["data"]
    assert (d["quantity_in_stock"], d["quantity_available_for_sale"]) == (12, 5)
    d = client.get(f"{PRODUCTS}/{sem_geral.id}", headers=admin).get_json()["data"]
    assert (d["quantity_in_stock"], d["quantity_available_for_sale"]) == (3, 0)


def test_busca_por_nome_traz_quantidade_disponivel_para_venda(client, admin, produtos):
    r = client.get(f"{PRODUCTS}?item=Com Geral", headers=admin)
    (p,) = r.get_json()["data"]["products"]
    assert p["quantity_available_for_sale"] == 5


def test_sem_estoque_geral_a_quantidade_disponivel_e_zero(client, admin, make_stock, make_product):
    outro = make_stock("Deposito")
    produto = make_product("Item", "10.00", geral_qty=None)
    db.session.execute(db.insert(stock_item).values(stock_id=outro.id, product_id=produto.id, quantity=4))
    db.session.commit()
    d = client.get(f"{PRODUCTS}/{produto.id}", headers=admin).get_json()["data"]
    assert (d["quantity_in_stock"], d["quantity_available_for_sale"]) == (4, 0)


def test_relatorios_tambem_trazem_o_campo(client, admin, produtos):
    com_geral, _, _ = produtos
    r = client.get(f"{PRODUCTS}/reports/low-stock?threshold=100", headers=admin)
    prods = {p["id"]: p for p in r.get_json()["data"]["products"]}
    assert prods[com_geral.id]["quantity_available_for_sale"] == 5

    r = client.get(f"{PRODUCTS}/reports/expiring", headers=admin)
    assert r.status_code == 200


def test_paginacao_e_deterministica_sem_repetir_nem_pular(client, admin, make_product):
    from models.product import Product

    ids = [make_product(f"Item {n:02d}", 1).id for n in range(7)]
    # atualizar linhas muda a posicao fisica delas na tabela
    for pid in ids[:3]:
        p = db.session.get(Product, pid)
        p.brand = "Marca"
        db.session.commit()
    vistos = []
    for page in (1, 2, 3, 4):
        r = client.get(f"/bratz/products?page={page}&per_page=2", headers=admin)
        assert r.status_code == 200, r.get_json()
        vistos += [p["id"] for p in r.get_json()["data"]["products"]]
    assert vistos == sorted(ids)
