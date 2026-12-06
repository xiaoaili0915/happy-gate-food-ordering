import logging
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

from sqlalchemy import select

from app.config import settings
from app.models import Order, OrderStatus

logger = logging.getLogger(__name__)


def expire_pending(db) -> int:
    """Reject pending orders past their expiry. Safe to call on every read.

    Called from the order endpoints (website status page, kitchen page, app
    polling), so the 3-minute timeout works without a background process.
    Also applies end-of-day completion (see complete_past_days).
    """
    now = datetime.now(timezone.utc).replace(tzinfo=None)  # columns are naive UTC
    stmt = select(Order).where(
        Order.status == OrderStatus.pending_restaurant_confirmation,
        Order.expires_at <= now,
    )
    expired_orders = db.execute(stmt).scalars().all()
    for order in expired_orders:
        order.status = OrderStatus.rejected_timeout
        order.rejected_at = now
        logger.info(f"Order {order.id} auto-rejected (timeout)")
    if expired_orders:
        db.commit()
    complete_past_days(db)
    return len(expired_orders)


def complete_past_days(db) -> int:
    """Complete approved/ready orders created before today (restaurant time).

    Staff only accept or reject; accepted orders clear themselves the next day.
    """
    now = datetime.now(timezone.utc)
    midnight = now.astimezone(ZoneInfo(settings.restaurant_timezone)).replace(
        hour=0, minute=0, second=0, microsecond=0
    )
    start_of_today = midnight.astimezone(timezone.utc).replace(tzinfo=None)  # columns are naive UTC
    stmt = select(Order).where(
        Order.status.in_((OrderStatus.approved, OrderStatus.ready)),
        Order.created_at < start_of_today,
    )
    done_orders = db.execute(stmt).scalars().all()
    for order in done_orders:
        order.status = OrderStatus.completed
        order.completed_at = now.replace(tzinfo=None)
        logger.info(f"Order {order.id} auto-completed (end of day)")
    if done_orders:
        db.commit()
    return len(done_orders)
