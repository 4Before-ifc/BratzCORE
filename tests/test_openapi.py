from pathlib import Path

import yaml
from openapi_spec_validator import validate

SPEC = Path(__file__).resolve().parent.parent / "docs" / "openapi.yaml"


def _spec():
    with SPEC.open(encoding="utf-8") as f:
        return yaml.safe_load(f)


def test_openapi_valido():
    validate(_spec())


def test_openapi_cobre_os_endpoints_do_caixa():
    paths = _spec()["paths"]
    esperado = {
        "/auth/login": {"post"},
        "/clients": {"get", "post"},
        "/clients/{id}": {"delete"},
        "/products": {"get", "post"},
        "/products/{id}": {"get", "delete"},
        "/stocks": {"get"},
        "/stocks/{id}/products/{product_id}": {"post"},
        "/finances/register-sell": {"post"},
        "/finances/specific/{cashier_id}/sells": {"get"},
    }
    assert set(paths) == set(esperado)
    for path, metodos in esperado.items():
        assert {m for m in paths[path] if m != "parameters"} == metodos, path


def test_openapi_venda_fiel_ao_contrato():
    schemas = _spec()["components"]["schemas"]
    sell = schemas["SellRequest"]
    assert sell["additionalProperties"] is False
    assert set(sell["properties"]) == {"id", "payment_method", "received_value", "client_id", "items"}
    item = schemas["SellItem"]
    assert item["additionalProperties"] is False
    assert set(item["properties"]) == {"product_id", "quantity"}
    result = schemas["SellResult"]
    assert set(result["properties"]) == {
        "sell_id",
        "subtotal_value",
        "discount_value",
        "total_value",
        "received_value",
        "change",
    }
