from collections import Counter
from datetime import datetime, timedelta

from sqlalchemy import func

from blueprints.admin import db
from blueprints.admin.models import Booking, Tour, User


def dashboard_statistics():
    bookings = Booking.query.all()
    status_counts = Counter(booking.status for booking in bookings)
    revenue = sum((booking.total_amount for booking in bookings if booking.status in {"confirmed", "paid"}), start=0)

    months = []
    today = datetime.today()
    for offset in range(5, -1, -1):
        month_date = (today.replace(day=1) - timedelta(days=offset * 30)).replace(day=1)
        months.append((month_date.year, month_date.month, month_date.strftime("%b")))
    sales = []
    for year, month, label in months:
        amount = sum(
            (booking.total_amount for booking in bookings
             if booking.created_at.year == year and booking.created_at.month == month
             and booking.status in {"confirmed", "paid"}),
            start=0,
        )
        sales.append({"label": label, "amount": float(amount)})
    max_sale = max((item["amount"] for item in sales), default=1) or 1
    for item in sales:
        item["height"] = max(4, round(item["amount"] / max_sale * 100))

    top_tours = (
        db.session.query(Tour, func.count(Booking.id).label("booking_count"))
        .outerjoin(Booking).group_by(Tour.id).order_by(func.count(Booking.id).desc()).limit(5).all()
    )
    return {
        "tours_count": Tour.query.count(),
        "active_tours": Tour.query.filter_by(is_active=True).count(),
        "users_count": User.query.count(),
        "bookings_count": len(bookings),
        "new_bookings": status_counts.get("new", 0),
        "revenue": revenue,
        "status_counts": status_counts,
        "sales": sales,
        "top_tours": top_tours,
        "recent_bookings": Booking.query.order_by(Booking.created_at.desc()).limit(6).all(),
    }
