"""An orders.db created before the restaurant app gains the new columns on startup."""
import sqlite3

from sqlalchemy import create_engine, inspect, text


def test_ensure_schema_adds_missing_columns(tmp_path, monkeypatch):
    path = tmp_path / "old.db"
    con = sqlite3.connect(path)
    con.execute(
        "CREATE TABLE orders (id INTEGER PRIMARY KEY, status VARCHAR(30), customer_name VARCHAR(200),"
        " customer_email VARCHAR(200), customer_phone VARCHAR(50), pickup_notes TEXT, subtotal_cents INTEGER,"
        " created_at DATETIME, expires_at DATETIME, approved_at DATETIME, rejected_at DATETIME,"
        " expected_pickup_time VARCHAR(50))"
    )
    con.commit()
    con.close()

    import app.database as database

    old_engine = create_engine(f"sqlite:///{path}", connect_args={"check_same_thread": False})
    monkeypatch.setattr(database, "engine", old_engine)
    database.ensure_schema()

    cols = {c["name"] for c in inspect(old_engine).get_columns("orders")}
    assert {"preparation_minutes", "estimated_ready_at", "ready_at", "completed_at", "rejection_reason"} <= cols
    assert "print_events" in inspect(old_engine).get_table_names()
    assert "device_tokens" in inspect(old_engine).get_table_names()


def test_ensure_schema_adds_modifier_quantity_columns(tmp_path, monkeypatch):
    path = tmp_path / "old_mods.db"
    con = sqlite3.connect(path)
    con.execute(
        "CREATE TABLE modifier_groups (id INTEGER PRIMARY KEY, menu_item_id INTEGER, name VARCHAR(100),"
        " name_en VARCHAR(100), name_zh VARCHAR(100), required BOOLEAN, min_select INTEGER, max_select INTEGER)"
    )
    con.execute(
        "CREATE TABLE order_item_modifiers (id INTEGER PRIMARY KEY, order_item_id INTEGER,"
        " modifier_name VARCHAR(100), price_cents INTEGER)"
    )
    con.execute("INSERT INTO modifier_groups VALUES (1, 1, 'Keuze', '', '', 1, 1, 1)")
    con.execute("INSERT INTO order_item_modifiers VALUES (1, 1, 'Nasi', 0)")
    con.commit()
    con.close()

    import app.database as database

    old_engine = create_engine(f"sqlite:///{path}", connect_args={"check_same_thread": False})
    monkeypatch.setattr(database, "engine", old_engine)
    database.ensure_schema()

    with old_engine.connect() as conn:
        assert conn.execute(text("SELECT quantity FROM order_item_modifiers WHERE id = 1")).scalar() == 1
        assert not conn.execute(text("SELECT allow_quantity FROM modifier_groups WHERE id = 1")).scalar()


def test_ensure_schema_adds_chinese_name_columns(tmp_path, monkeypatch):
    path = tmp_path / "old_names.db"
    con = sqlite3.connect(path)
    con.execute(
        "CREATE TABLE order_items (id INTEGER PRIMARY KEY, order_id INTEGER, menu_item_id INTEGER,"
        " item_name VARCHAR(200), quantity INTEGER, unit_price_cents INTEGER, special_notes TEXT)"
    )
    con.execute(
        "CREATE TABLE order_item_modifiers (id INTEGER PRIMARY KEY, order_item_id INTEGER,"
        " modifier_name VARCHAR(100), price_cents INTEGER, quantity INTEGER NOT NULL DEFAULT 1)"
    )
    con.execute("INSERT INTO order_items VALUES (1, 1, 1, 'Tomatensoep', 1, 500, '')")
    con.execute("INSERT INTO order_item_modifiers VALUES (1, 1, 'Nasi', 0, 1)")
    con.commit()
    con.close()

    import app.database as database

    old_engine = create_engine(f"sqlite:///{path}", connect_args={"check_same_thread": False})
    monkeypatch.setattr(database, "engine", old_engine)
    database.ensure_schema()

    with old_engine.connect() as conn:
        assert conn.execute(text("SELECT item_name_zh FROM order_items WHERE id = 1")).scalar() == ""
        assert conn.execute(text("SELECT modifier_name_zh FROM order_item_modifiers WHERE id = 1")).scalar() == ""
