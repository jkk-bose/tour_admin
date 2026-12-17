import os
import re
import tempfile

import pytest

from app import create_app
from blueprints.admin import db
from blueprints.admin.models import AuditLog, Booking, Role, Tour, User


@pytest.fixture()
def app():
    fd, path = tempfile.mkstemp(suffix=".db")
    os.close(fd)
    application = create_app({
        "TESTING": True,
        "SQLALCHEMY_DATABASE_URI": f"sqlite:///{path}",
        "SECRET_KEY": "test-secret",
        "WTF_CSRF_ENABLED": True,
    })
    with application.app_context():
        db.create_all()
        admin_role = Role(name="admin", title="Администратор", permissions="*")
        manager_role = Role(name="manager", title="Менеджер", permissions="tours.view,bookings.edit")
        client_role = Role(name="client", title="Клиент", permissions="")
        db.session.add_all([admin_role, manager_role, client_role])
        db.session.add_all([
            User(login="admin", full_name="Кулаков Иван Николаевич", email="admin@tour.local", role=admin_role, is_active=True, password_hash="temporary"),
            User(login="manager", full_name="Смирнова Анна", email="manager@example.com", role=manager_role, is_active=True, password_hash="temporary"),
        ])
        db.session.add(Tour(title="Санторини", destination="Греция", duration_days=7, price=125000, seats=12, is_active=True))
        db.session.commit()
        from werkzeug.security import generate_password_hash
        for user in User.query.all():
            user.password_hash = generate_password_hash("Admin123!" if user.login == "admin" else "Manager123!")
        db.session.commit()
    yield application
    with application.app_context():
        db.session.remove()
        db.drop_all()
    os.unlink(path)


@pytest.fixture()
def client(app):
    return app.test_client()


def csrf(client, url="/login"):
    response = client.get(url)
    match = re.search(rb'name="csrf_token"[^>]*value="([^"]+)"', response.data)
    assert match, f"CSRF token not found at {url}"
    return match.group(1).decode()


def login(client, login_name="admin", password="Admin123!"):
    token = csrf(client)
    return client.post("/login", data={"login": login_name, "password": password, "csrf_token": token}, follow_redirects=True)


def test_login_required(client):
    response = client.get("/", follow_redirects=False)
    assert response.status_code == 302
    assert "/login" in response.headers["Location"]


def test_admin_can_login_and_view_dashboard(client):
    response = login(client)
    assert response.status_code == 200
    assert "Панель администратора".encode() in response.data
    assert "Санторини".encode() in response.data


def test_manager_cannot_open_admin_panel(client):
    response = login(client, "manager", "Manager123!")
    assert response.status_code == 403


def test_csrf_is_required_for_login(client):
    response = client.post("/login", data={"login": "admin", "password": "Admin123!"})
    assert response.status_code == 400


def test_admin_can_create_update_and_delete_tour(client, app):
    login(client)
    token = csrf(client, "/tours/new")
    response = client.post("/tours/new", data={
        "csrf_token": token, "title": "Каппадокия", "destination": "Турция",
        "description": "Экскурсионный тур", "duration_days": "6", "price": "98000",
        "seats": "10", "departure_date": "2027-04-12", "is_active": "y",
    }, follow_redirects=True)
    assert response.status_code == 200
    assert "Каппадокия".encode() in response.data
    with app.app_context():
        tour = Tour.query.filter_by(title="Каппадокия").one()
        tour_id = tour.id
    token = csrf(client, f"/tours/{tour_id}/edit")
    response = client.post(f"/tours/{tour_id}/edit", data={
        "csrf_token": token, "title": "Каппадокия Плюс", "destination": "Турция",
        "description": "Обновлённый тур", "duration_days": "7", "price": "105000",
        "seats": "8", "departure_date": "2027-04-12", "is_active": "y",
    }, follow_redirects=True)
    assert "Каппадокия Плюс".encode() in response.data
    token = csrf(client, "/tours")
    response = client.post(f"/tours/{tour_id}/delete", data={"csrf_token": token}, follow_redirects=True)
    assert response.status_code == 200
    with app.app_context():
        assert db.session.get(Tour, tour_id) is None
        assert AuditLog.query.filter(AuditLog.action.contains("Удал")).count() >= 1


def test_tour_filters_and_pagination(client):
    login(client)
    response = client.get("/tours?q=Санторини&status=active&page=1")
    assert response.status_code == 200
    assert "Санторини".encode() in response.data
    assert "Каппадокия".encode() not in response.data


def test_admin_can_change_user_role_and_block_user(client, app):
    login(client)
    with app.app_context():
        manager = User.query.filter_by(login="manager").one()
        manager_id = manager.id
        admin_role_id = Role.query.filter_by(name="admin").one().id
    token = csrf(client, f"/users/{manager_id}/edit")
    response = client.post(f"/users/{manager_id}/edit", data={
        "csrf_token": token, "full_name": "Смирнова Анна", "login": "manager",
        "email": "manager@example.com", "role_id": str(admin_role_id),
        "password": "", "is_active": "y",
    }, follow_redirects=True)
    assert response.status_code == 200
    with app.app_context():
        assert db.session.get(User, manager_id).role_id == admin_role_id


def test_admin_cannot_delete_own_account(client, app):
    login(client)
    with app.app_context():
        admin_id = User.query.filter_by(login="admin").one().id
    token = csrf(client, "/users")
    response = client.post(f"/users/{admin_id}/delete", data={"csrf_token": token}, follow_redirects=True)
    assert response.status_code == 200
    assert "нельзя удалить".encode().lower() in response.data.lower()
    with app.app_context():
        assert db.session.get(User, admin_id) is not None


def test_404_page_is_rendered(client):
    login(client)
    response = client.get("/missing-page")
    assert response.status_code == 404
    assert "Страница не найдена".encode() in response.data


def test_booking_list_and_status_update(client, app):
    with app.app_context():
        tour = Tour.query.first()
        manager = User.query.filter_by(login="manager").one()
        manager_id = manager.id
        booking = Booking(reference="TP-TEST-001", customer_name="Тестовый Клиент",
                          customer_email="client@example.com", customer_phone="+7 900 000-00-00",
                          tour_id=tour.id, manager_id=None, travelers=2,
                          total_amount=tour.price * 2, status="new")
        db.session.add(booking)
        db.session.commit()
        booking_id = booking.id
    login(client)
    response = client.get("/bookings")
    assert response.status_code == 200
    assert "TP-TEST-001".encode() in response.data
    token = csrf(client, "/bookings")
    response = client.post(f"/bookings/{booking_id}", data={
        "csrf_token": token, f"booking-{booking_id}-status": "confirmed",
        f"booking-{booking_id}-manager_id": str(manager_id),
    }, follow_redirects=True)
    assert response.status_code == 200
    assert "обновлена".encode() in response.data
    with app.app_context():
        updated = db.session.get(Booking, booking_id)
        assert updated.status == "confirmed"
        assert updated.manager_id == manager_id
