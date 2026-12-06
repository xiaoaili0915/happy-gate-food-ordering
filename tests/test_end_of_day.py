"""Accepted orders from an earlier restaurant-local day are completed automatically."""
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from app.config import settings


def _local_midnight_utc():
    tz = ZoneInfo(settings.restaurant_timezone)
    midnight = datetime.now(tz).replace(hour=0, minute=0, second=0, microsecond=0)
    return midnight.astimezone(timezone.utc).replace(tzinfo=None)


def _set_created_at(order_id, created_at):
    from app.database import SessionLocal
    from app.models import Order

    with SessionLocal() as db:
        db.get(Order, order_id).created_at = created_at
        db.commit()


def _accepted(client, auth, new_order):
    oid = new_order()
    r = client.post(f"/api/restaurant/orders/{oid}/accept", json={"preparation_minutes": 20}, headers=auth)
    assert r.status_code == 200, r.text
    return oid


def _ids(client, auth, scope):
    return {o["id"]: o for o in client.get(f"/api/restaurant/orders?scope={scope}", headers=auth).json()}


def test_accepted_order_from_yesterday_is_completed(client, auth, new_order):
    oid = _accepted(client, auth, new_order)
    _set_created_at(oid, _local_midnight_utc() - timedelta(hours=1))
    assert oid not in _ids(client, auth, "active")
    order = _ids(client, auth, "history")[oid]
    assert order["status"] == "completed"
    assert order["completed_at"] is not None


def test_ready_order_from_yesterday_is_completed(client, auth, new_order):
    oid = _accepted(client, auth, new_order)
    assert client.post(f"/api/restaurant/orders/{oid}/ready", headers=auth).status_code == 200
    _set_created_at(oid, _local_midnight_utc() - timedelta(hours=1))
    assert client.get(f"/api/restaurant/orders/{oid}", headers=auth).json()["status"] == "completed"


def test_accepted_order_from_today_stays_active(client, auth, new_order):
    oid = _accepted(client, auth, new_order)
    order = _ids(client, auth, "active")[oid]
    assert order["status"] == "approved"


def test_day_boundary_uses_restaurant_time(client, auth, new_order):
    # 00:30 restaurant time is still "today" even though it is the previous day in UTC.
    oid = _accepted(client, auth, new_order)
    _set_created_at(oid, _local_midnight_utc() + timedelta(minutes=30))
    assert _ids(client, auth, "active")[oid]["status"] == "approved"


def test_staff_cannot_complete_approved_order_by_hand(client, auth, new_order):
    oid = _accepted(client, auth, new_order)
    assert client.post(f"/api/restaurant/orders/{oid}/complete", headers=auth).status_code == 409
    assert client.get(f"/api/restaurant/orders/{oid}", headers=auth).json()["status"] == "approved"
