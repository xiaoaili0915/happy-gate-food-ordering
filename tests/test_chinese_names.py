"""Orders store the menu's Chinese names for the kitchen ticket (change add-chinese-names-to-orders)."""
import json

import app.services.menu_seed as menu_seed


def _seed(client, auth, tmp_path, monkeypatch, soup_zh="番茄汤", nasi_zh="炒饭"):
    seed = {"categories": [{"name": "Soepen", "sort_order": 1, "items": [
        {"name": "Tomatensoep", "name_zh": soup_zh, "price_cents": 500, "modifier_groups": [
            {"name": "Met", "max_select": 1, "options": [{"name": "nasi", "name_zh": nasi_zh, "price_cents": 100}]}]},
        {"name": "Kroepoek", "price_cents": 250},
    ]}]}
    seed_file = tmp_path / f"seed_{soup_zh}.json"
    seed_file.write_text(json.dumps(seed))
    monkeypatch.setattr(menu_seed, "SEED_FILE", seed_file)
    assert client.post("/api/restaurant/admin/seed-menu", headers=auth).status_code == 200
    items = client.get("/api/menu").json()[0]["menu_items"]
    return {i["name"]: i["id"] for i in items}


def _order(client, lines):
    r = client.post("/api/orders", json={
        "customer_name": "Zh", "customer_email": "zh@example.com", "customer_phone": "06",
        "items": lines,
    })
    assert r.status_code == 200, r.text
    return r.json()["order_id"]


def _line(item_id, name, modifiers=()):
    return {"menu_item_id": item_id, "item_name": name, "quantity": 1, "unit_price_cents": 500,
            "modifiers": [{"modifier_name": m, "price_cents": 100} for m in modifiers]}


def test_order_stores_chinese_names(client, auth, tmp_path, monkeypatch):
    ids = _seed(client, auth, tmp_path, monkeypatch)
    oid = _order(client, [_line(ids["Tomatensoep"], "Tomatensoep", ["nasi"])])
    detail = client.get(f"/api/restaurant/orders/{oid}", headers=auth).json()
    listed = next(o for o in client.get("/api/restaurant/orders?scope=pending", headers=auth).json() if o["id"] == oid)
    for order in (detail, listed):
        assert order["items"][0]["name_zh"] == "番茄汤"
        assert order["items"][0]["modifiers"][0]["name_zh"] == "炒饭"


def test_missing_chinese_name_is_empty(client, auth, tmp_path, monkeypatch):
    ids = _seed(client, auth, tmp_path, monkeypatch)
    oid = _order(client, [_line(ids["Kroepoek"], "Kroepoek"), _line(9999, "Onbekend", ["onbekend"])])
    items = client.get(f"/api/restaurant/orders/{oid}", headers=auth).json()["items"]
    assert items[0]["name_zh"] == ""
    assert items[1]["name_zh"] == ""
    assert items[1]["modifiers"][0]["name_zh"] == ""


def test_reseeding_does_not_change_stored_names(client, auth, tmp_path, monkeypatch):
    ids = _seed(client, auth, tmp_path, monkeypatch)
    oid = _order(client, [_line(ids["Tomatensoep"], "Tomatensoep", ["nasi"])])
    _seed(client, auth, tmp_path, monkeypatch, soup_zh="西红柿汤", nasi_zh="饭")
    line = client.get(f"/api/restaurant/orders/{oid}", headers=auth).json()["items"][0]
    assert line["name_zh"] == "番茄汤"
    assert line["modifiers"][0]["name_zh"] == "炒饭"


def test_older_order_has_empty_chinese_names(client, auth, new_order):
    from app.database import SessionLocal
    from app.models import Order

    oid = new_order()
    with SessionLocal() as db:  # what the schema upgrade leaves on rows created before this change
        for item in db.get(Order, oid).items:
            item.item_name_zh = ""
            for m in item.modifiers:
                m.modifier_name_zh = ""
        db.commit()
    line = client.get(f"/api/restaurant/orders/{oid}", headers=auth).json()["items"][0]
    assert line["name_zh"] == ""
    assert line["modifiers"][0]["name_zh"] == ""
