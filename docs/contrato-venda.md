# Contrato: registro de venda

Este documento define como o BratzCAIXA registra uma venda no BratzCORE. A
regra central: **o servidor é a fonte de verdade dos valores**. O caixa diz
*o que* foi vendido e *como* foi pago; preço, desconto, total, troco, operador
e caixa são decididos pela API.

## Requisição

`POST /bratz/finances/register-sell`

Cabeçalhos: `Authorization: Bearer <token>` e `Content-Type: application/json`.
Requer o privilégio `DOWN_STORAGE` (ou `ALL`).

```json
{
  "id": "7f1c2d3e-0000-4000-8000-000000000000",
  "payment_method": "Dinheiro",
  "received_value": 50.00,
  "client_id": 3,
  "items": [
    { "product_id": 1, "quantity": 2 },
    { "product_id": 7, "quantity": 1 }
  ]
}
```

| Campo | Tipo | Regra |
|---|---|---|
| `id` | string (UUID v4) | Gerado pelo caixa uma vez por venda e reaproveitado em novas tentativas da mesma venda (ver "Venda repetida"). |
| `payment_method` | string | Obrigatório, não vazio. |
| `received_value` | número, `null` ou ausente | Obrigatório quando `payment_method` é `Dinheiro` (sem diferenciar maiúsculas). Deve ser maior ou igual ao total. Nas outras formas, é ignorado. |
| `client_id` | inteiro, `null` ou ausente | Opcional; `null` equivale a ausente. Quando informado, aplica os descontos do cliente. |
| `items` | lista | Pelo menos um item. `product_id` inteiro, `quantity` inteiro maior que zero. Um mesmo `product_id` não pode aparecer duas vezes. |

**Qualquer outro campo é recusado com 400.** Em particular, `total_value`,
`unit_value`, `product_name`, `operator`, `id_caixa` e `change` não são mais
aceitos.

## O que o servidor calcula

1. **Preço unitário:** `sale_value` do produto no banco.
2. **Total da linha:** `preço unitário × quantidade`.
3. **Desconto da linha:** percentual do cliente para a categoria do produto
   (comparando em minúsculas); sem essa categoria, usa a chave `geral`; sem
   cliente ou sem desconto, 0. Desconto da linha = total da linha × percentual
   / 100, arredondado para centavos (meio para cima).
4. **Subtotal** = soma dos totais das linhas. **Desconto** = soma dos descontos
   das linhas. **Total** = subtotal − desconto.
5. **Troco** = `received_value − total` quando o pagamento é em dinheiro; nulo
   nas outras formas.
6. **Operador e caixa:** `profile.operator_name` e `profile.register_number` do
   usuário do token. Se algum dos dois faltar, a venda é recusada (403).
7. **Nome do produto** gravado no item vendido: `item` do produto no banco, no
   momento da venda.

O estoque `Geral` é debitado na mesma transação, como hoje.

## Resposta de sucesso: 201

```json
{
  "status": "success",
  "message": "Venda registrada com sucesso!",
  "data": {
    "sell_id": "7f1c2d3e-0000-4000-8000-000000000000",
    "subtotal_value": 42.00,
    "discount_value": 2.10,
    "total_value": 39.90,
    "received_value": 50.00,
    "change": 10.10
  }
}
```

Fora do dinheiro, `received_value` e `change` vêm `null`.

O caixa deve exibir estes valores (e não os que calculou localmente) depois de
registrar a venda.

## Venda repetida

Se a resposta se perder (queda de rede, timeout), o caixa reenvia a mesma venda
com o **mesmo `id`**. O caixa só gera um `id` novo quando a venda anterior foi
confirmada ou o carrinho mudou.

Quando chega um `id` que já existe e foi registrado pelo mesmo caixa, a API
**não registra de novo nem debita estoque**: responde **200** com o mesmo
formato de `data` acima, montado a partir da venda gravada (subtotal = soma dos
itens vendidos; desconto = subtotal − total). O caixa trata 200 e 201 da mesma
forma.

Se o `id` pertence a outro caixa, a resposta é 409.

## Erros

Todos no formato `{"status": "error", "message": "<texto para o operador>"}`.
A mensagem nunca traz detalhes internos (texto de exceção, SQL).

| Código | Quando |
|---|---|
| 400 | Corpo inválido, campo desconhecido, item repetido, dinheiro sem `received_value` ou com valor menor que o total. |
| 401 | Token ausente, inválido ou expirado. |
| 403 | Sem o privilégio necessário, ou perfil de caixa incompleto. |
| 404 | `product_id` ou `client_id` inexistente. |
| 409 | Estoque insuficiente (a mensagem cita o produto) ou `id` de venda já usado por outro caixa. |
| 500 | Erro inesperado; mensagem genérica. |

## Valores em dinheiro em toda a API

- No banco, colunas de dinheiro usam `Numeric(10, 2)`.
- No JSON, valores em dinheiro continuam sendo **números** com no máximo duas
  casas decimais (`39.9`, `42`, `2.1` são válidos), nunca strings. O caixa lê
  qualquer número (`int` ou `double`).
