from datetime import date, datetime, timedelta
from decimal import Decimal

from werkzeug.security import generate_password_hash

from app import create_app
from blueprints.admin import db
from blueprints.admin.models import Booking, Role, Tour, User


def seed():
    app = create_app()
    with app.app_context():
        db.create_all()
        if User.query.first():
            print("База уже содержит данные. Повторное заполнение не выполнено.")
            return

        admin_role = Role(name="admin", title="Администратор", permissions="*")
        manager_role = Role(name="manager", title="Менеджер", permissions="dashboard.view,tours.view,bookings.view,bookings.edit")
        client_role = Role(name="client", title="Клиент", permissions="")
        db.session.add_all([admin_role, manager_role, client_role])

        users = [
            User(login="admin", full_name="Кулаков Иван Николаевич", email="admin@tourplan.ru", role=admin_role, password_hash=generate_password_hash("Admin123!")),
            User(login="smirnova", full_name="Смирнова Анна Сергеевна", email="smirnova@tourplan.ru", role=manager_role, password_hash=generate_password_hash("Manager123!")),
            User(login="orlov", full_name="Орлов Дмитрий Олегович", email="orlov@tourplan.ru", role=manager_role, password_hash=generate_password_hash("Manager123!")),
            User(login="volkova", full_name="Волкова Мария Игоревна", email="volkova@tourplan.ru", role=manager_role, password_hash=generate_password_hash("Manager123!")),
            User(login="petrov", full_name="Петров Алексей Викторович", email="petrov@example.ru", role=client_role, password_hash=generate_password_hash("Client123!")),
            User(login="sidorova", full_name="Сидорова Елена Павловна", email="sidorova@example.ru", role=client_role, password_hash=generate_password_hash("Client123!")),
            User(login="morozov", full_name="Морозов Илья Андреевич", email="morozov@example.ru", role=client_role, password_hash=generate_password_hash("Client123!")),
            User(login="fedorova", full_name="Фёдорова Ольга Денисовна", email="fedorova@example.ru", role=client_role, password_hash=generate_password_hash("Client123!"), is_active=False),
        ]
        db.session.add_all(users)

        tour_data = [
            ("Санторини: белоснежная мечта", "Греция, о. Санторини", "Перелёт, отель 4* на побережье, завтраки, трансфер и обзорная экскурсия по острову.", 7, 128900, 14, date(2027, 4, 18), "/static/img/santorini.jpg"),
            ("Каппадокия: над облаками", "Турция, Каппадокия", "Незабываемый маршрут с полётом на воздушном шаре, экскурсиями и проживанием в cave-отеле.", 6, 98700, 10, date(2027, 3, 12), "/static/img/cappadocia.jpg"),
            ("Мальдивы: бирюзовый отдых", "Мальдивы, Северный Мале", "Пляжный отдых в водной вилле, полный пансион, трансфер на гидросамолёте и снорклинг.", 9, 289000, 6, date(2027, 2, 8), "/static/img/maldives.jpg"),
            ("Швейцарские Альпы", "Швейцария, Церматт", "Горнолыжный тур с проживанием у подножия Маттерхорна, ски-пассом и железнодорожной экскурсией.", 8, 174500, 12, date(2027, 1, 16), "/static/img/alps.jpg"),
            ("Стамбул: два континента", "Турция, Стамбул", "Экскурсионная программа по историческому центру, прогулка по Босфору и посещение Гранд-базара.", 5, 76500, 20, date(2027, 3, 25), ""),
            ("Бали: остров богов", "Индонезия, Бали", "Пляжный и экскурсионный отдых: рисовые террасы, храмы, водопады и вулкан Батур.", 11, 198000, 8, date(2027, 5, 9), ""),
            ("Дубай: город будущего", "ОАЭ, Дубай", "Отель в центре города, сафари в пустыне, смотровая площадка Бурдж-Халифа и прогулка на дау.", 6, 142800, 15, date(2027, 2, 21), ""),
            ("Золотое кольцо России", "Россия, Владимир и Суздаль", "Автобусный тур с экскурсиями по древним городам, проживанием и дегустацией местной кухни.", 4, 32900, 25, date(2027, 4, 4), ""),
        ]
        tours = [Tour(title=title, destination=destination, description=description, duration_days=duration,
                      price=Decimal(str(price)), seats=seats, departure_date=departure, image_url=image,
                      is_active=(index != 7), created_at=datetime.now() - timedelta(days=70 - index * 5))
                 for index, (title, destination, description, duration, price, seats, departure, image) in enumerate(tour_data)]
        db.session.add_all(tours)
        db.session.flush()

        names = ["Петров Алексей", "Сидорова Елена", "Морозов Илья", "Козлова Дарья", "Никитин Павел", "Егорова Софья", "Громов Артём", "Лебедева Алина", "Титов Максим"]
        statuses = ["paid", "confirmed", "new", "paid", "paid", "cancelled", "confirmed", "paid", "new"]
        now = datetime.now()
        for index in range(24):
            tour = tours[index % len(tours)]
            travelers = 1 + index % 3
            status = statuses[index % len(statuses)]
            created = now - timedelta(days=index * 7 + 2, hours=index % 8)
            db.session.add(Booking(
                reference=f"TP-{created.year}-{10241 + index}", customer_name=names[index % len(names)],
                customer_email=f"client{index + 1}@example.ru", customer_phone=f"+7 (9{10 + index % 80}) 555-20-{10 + index % 80}",
                tour_id=tour.id, manager_id=users[1 + index % 3].id if status != "new" else None,
                travelers=travelers, total_amount=tour.price * travelers, status=status, created_at=created,
            ))
        db.session.commit()
        print(f"Создано: {Role.query.count()} роли, {User.query.count()} пользователей, {Tour.query.count()} туров, {Booking.query.count()} заявок.")
        print("Вход администратора: admin / Admin123!")


if __name__ == "__main__":
    seed()
