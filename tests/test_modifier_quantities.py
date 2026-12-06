"""Modifier option quantities (change add-modifier-option-quantities)."""
import json

import pytest

import app.services.menu_seed as menu_seed

SEED = {
    "categories": [
        {
            "name": "Rijsttafels",
            "sort_order": 1,
            "items": [
                {
                    "name": "Rijsttafel 2 personen",
                    "price_cents": 4800,
                    "modifier_groups": [
                        {
                            "name": "Keuze soep",
                            "required": True,
                            "min_select": 2,
                            "max_select": 2,
                            "allow_quantity": True,
                            "options": [
                                {"name": "kippensoep", "price_cents": 0},
                                {"name": "tomatensoep", "price_cents": 0},
                            ],
                        },
                        {
                            "name": "Formaat",
                            "max_select": 1,
                            "options": [{"name": "normaal", "price_cents": 0}],
                        },
                    ],
                }
            ],
        }
    ]
}


@pytest.fixture
def seeded_menu(client, auth, tmp_path, monkeypatch):
    seed_file = tmp_path / "menu_seed.json"
    seed_file.write_text(json.dumps(SEED))
    monkeypatch.setattr(menu_seed, "SEED_FILE", seed_file)
    assert client.post("/api/restaurant/admin/seed-menu", headers=auth).status_code == 200
    return client.get("/api/menu").json()


def _groups(menu):
    return {g["name"]: g for c in menu for i in c["menu_items"] for g in i["modifier_groups"]}


def test_seeded_group_allows_quantity(seeded_menu):
    assert _groups(seeded_menu)["Keuze soep"]["allow_quantity"] is True


def test_seeded_group_without_flag_defaults_false(seeded_menu):
    assert _groups(seeded_menu)["Formaat"]["allow_quantity"] is False


def _order(client, modifiers, quantity=2, unit_price_cents=1000):
    return client.post("/api/orders", json={
        "customer_name": "Q Customer",
        "customer_email": "q@example.com",
        "customer_phone": "0612345678",
        "items": [{
            "menu_item_id": 1,
            "item_name": "Rijsttafel 2 personen",
            "quantity": quantity,
            "unit_price_cents": unit_price_cents,
            "modifiers": modifiers,
        }],
    })


def _stored(order_id):
    from app.database import SessionLocal
    from app.models import Order

    with SessionLocal() as db:
        order = db.get(Order, order_id)
        return order.subtotal_cents, [(m.modifier_name, m.price_cents, m.quantity) for m in order.items[0].modifiers]


def test_modifier_without_quantity_is_stored_as_one(client):
    r = _order(client, [{"modifier_name": "Nasi", "price_cents": 150}])
    assert r.status_code == 200, r.text
    subtotal, mods = _stored(r.json()["order_id"])
    assert subtotal == 2300
    assert mods == [("Nasi", 150, 1)]


def test_modifier_quantity_multiplies_price(client):
    r = _order(client, [{"modifier_name": "Nasi", "price_cents": 150, "quantity": 3}])
    assert r.status_code == 200, r.text
    subtotal, mods = _stored(r.json()["order_id"])
    assert subtotal == 2900
    assert mods == [("Nasi", 150, 3)]


def test_zero_modifier_quantity_is_rejected(client):
    from app.database import SessionLocal
    from app.models import Order

    with SessionLocal() as db:
        before = db.query(Order).count()
    r = _order(client, [{"modifier_name": "kippensoep", "price_cents": 0, "quantity": 0}])
    assert r.status_code == 422
    with SessionLocal() as db:
        assert db.query(Order).count() == before


def test_restaurant_api_returns_modifier_quantity(client, auth):
    oid = _order(client, [{"modifier_name": "kippensoep", "price_cents": 0, "quantity": 2}]).json()["order_id"]
    detail = client.get(f"/api/restaurant/orders/{oid}", headers=auth).json()
    listed = next(o for o in client.get("/api/restaurant/orders?scope=pending", headers=auth).json() if o["id"] == oid)
    expected = [{"name": "kippensoep", "name_zh": "", "price_cents": 0, "quantity": 2}]
    assert detail["items"][0]["modifiers"] == expected
    assert listed["items"][0]["modifiers"] == expected


def test_restaurant_api_defaults_modifier_quantity_to_one(client, auth):
    oid = _order(client, [{"modifier_name": "Nasi", "price_cents": 150}]).json()["order_id"]
    detail = client.get(f"/api/restaurant/orders/{oid}", headers=auth).json()
    assert detail["items"][0]["modifiers"] == [{"name": "Nasi", "name_zh": "", "price_cents": 150, "quantity": 1}]


def test_kitchen_orders_include_modifier_quantity(client):
    oid = _order(client, [{"modifier_name": "kippensoep", "price_cents": 0, "quantity": 2}]).json()["order_id"]
    orders = client.get("/api/kitchen/orders?token=test-token").json()
    order = next(o for o in orders if o["id"] == oid)
    assert order["items"][0]["modifiers"] == [{"name": "kippensoep", "price_cents": 0, "quantity": 2}]


def test_printed_ticket_shows_modifier_quantity(monkeypatch):
    from types import SimpleNamespace

    import escpos.printer

    from app.config import settings
    from app.services.printer import print_order

    printed = []

    class FakePrinter:
        def __init__(self, *args, **kwargs):
            pass

        def text(self, s):
            printed.append(s)

        def set(self, **kwargs):
            pass

        def cut(self):
            pass

        def close(self):
            pass

    monkeypatch.setattr(settings, "printer_enabled", True)
    monkeypatch.setattr(escpos.printer, "Network", FakePrinter)
    mod = lambda name, qty: SimpleNamespace(modifier_name=name, price_cents=0, quantity=qty)  # noqa: E731
    order = SimpleNamespace(
        id=7, customer_name="Q", customer_phone="06", expected_pickup_time="18:30", subtotal_cents=4800,
        pickup_notes="",
        items=[SimpleNamespace(quantity=1, item_name="Rijsttafel 2 personen", special_notes="",
                               modifiers=[mod("kippensoep", 2), mod("Nasi", 1)])],
    )
    print_order(order)

    assert "   + 2x kippensoep\n" in printed
    assert "   + Nasi\n" in printed
