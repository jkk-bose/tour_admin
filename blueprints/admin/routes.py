from functools import wraps

from flask import abort, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required, login_user, logout_user
from sqlalchemy import or_
from werkzeug.security import check_password_hash, generate_password_hash

from services.statistics import dashboard_statistics
from . import admin_bp, db, login_manager
from .forms import BookingForm, LoginForm, RoleForm, TourForm, UserForm
from .models import AuditLog, Booking, Role, Tour, User

STATUS_LABELS = {"new": "Новая", "confirmed": "Подтверждена", "paid": "Оплачена", "cancelled": "Отменена"}


@login_manager.user_loader
def load_user(user_id):
    try:
        return db.session.get(User, int(user_id))
    except (TypeError, ValueError):
        return None


def admin_required(view):
    @wraps(view)
    @login_required
    def wrapped(*args, **kwargs):
        if not current_user.is_active or not current_user.role or current_user.role.name != "admin":
            abort(403)
        return view(*args, **kwargs)
    return wrapped


def audit(action, entity, entity_id=None, details=""):
    db.session.add(AuditLog(
        user_id=current_user.id if current_user.is_authenticated else None,
        action=action, entity=entity, entity_id=entity_id, details=details,
        ip_address=request.remote_addr or "",
    ))


@admin_bp.app_context_processor
def template_helpers():
    return {"status_labels": STATUS_LABELS}


@admin_bp.app_template_filter("money")
def money(value):
    return f"{float(value or 0):,.0f} ₽".replace(",", " ")


@admin_bp.route("/login", methods=["GET", "POST"])
def login():
    if current_user.is_authenticated:
        logout_user()
    form = LoginForm()
    if form.validate_on_submit():
        user = User.query.filter_by(login=form.login.data.strip()).first()
        if user and user.is_active and check_password_hash(user.password_hash, form.password.data):
            login_user(user)
            audit("Вход в систему", "session", user.id, f"Пользователь {user.login}")
            db.session.commit()
            if user.role.name != "admin":
                logout_user()
                abort(403)
            flash("Добро пожаловать в панель администратора!", "success")
            return redirect(url_for("admin.dashboard"))
        flash("Неверный логин или пароль, либо учётная запись заблокирована.", "error")
    return render_template("login.html", form=form)


@admin_bp.post("/logout")
@login_required
def logout():
    audit("Выход из системы", "session", current_user.id)
    db.session.commit()
    logout_user()
    flash("Вы безопасно вышли из системы.", "info")
    return redirect(url_for("admin.login"))


@admin_bp.get("/")
@admin_required
def dashboard():
    return render_template("admin/dashboard.html", stats=dashboard_statistics(), active_page="dashboard")


@admin_bp.get("/tours")
@admin_required
def tours_list():
    query = Tour.query
    search = request.args.get("q", "").strip()
    status = request.args.get("status", "")
    if search:
        like = f"%{search}%"
        query = query.filter(or_(Tour.title.ilike(like), Tour.destination.ilike(like)))
    if status in {"active", "inactive"}:
        query = query.filter(Tour.is_active == (status == "active"))
    pagination = query.order_by(Tour.created_at.desc()).paginate(page=request.args.get("page", 1, type=int), per_page=8, error_out=False)
    return render_template("admin/tours_list.html", pagination=pagination, tours=pagination.items, active_page="tours")


@admin_bp.route("/tours/new", methods=["GET", "POST"])
@admin_required
def tour_create():
    form = TourForm()
    if form.validate_on_submit():
        tour = Tour()
        form.populate_obj(tour)
        db.session.add(tour)
        db.session.flush()
        audit("Создание", "tour", tour.id, tour.title)
        db.session.commit()
        flash(f"Тур «{tour.title}» успешно добавлен.", "success")
        return redirect(url_for("admin.tours_list"))
    return render_template("admin/tour_form.html", form=form, tour=None, active_page="tours")


@admin_bp.route("/tours/<int:tour_id>/edit", methods=["GET", "POST"])
@admin_required
def tour_edit(tour_id):
    tour = db.get_or_404(Tour, tour_id)
    form = TourForm(obj=tour)
    if form.validate_on_submit():
        form.populate_obj(tour)
        audit("Редактирование", "tour", tour.id, tour.title)
        db.session.commit()
        flash("Изменения тура сохранены.", "success")
        return redirect(url_for("admin.tours_list"))
    return render_template("admin/tour_form.html", form=form, tour=tour, active_page="tours")


@admin_bp.post("/tours/<int:tour_id>/delete")
@admin_required
def tour_delete(tour_id):
    tour = db.get_or_404(Tour, tour_id)
    if tour.bookings:
        flash("Тур связан с заявками: снимите его с публикации вместо удаления.", "error")
        return redirect(url_for("admin.tours_list"))
    title = tour.title
    audit("Удаление", "tour", tour.id, title)
    db.session.delete(tour)
    db.session.commit()
    flash(f"Тур «{title}» удалён.", "info")
    return redirect(url_for("admin.tours_list"))


@admin_bp.get("/users")
@admin_required
def users_list():
    return _users_page(manager_mode=False)


@admin_bp.get("/managers")
@admin_required
def managers_list():
    return _users_page(manager_mode=True)


def _users_page(manager_mode):
    query = User.query.join(Role)
    if manager_mode:
        query = query.filter(Role.name == "manager")
    search = request.args.get("q", "").strip()
    status = request.args.get("status", "")
    role_id = request.args.get("role_id", type=int)
    if search:
        like = f"%{search}%"
        query = query.filter(or_(User.full_name.ilike(like), User.login.ilike(like), User.email.ilike(like)))
    if status in {"active", "inactive"}:
        query = query.filter(User.is_active == (status == "active"))
    if role_id and not manager_mode:
        query = query.filter(User.role_id == role_id)
    pagination = query.order_by(User.created_at.desc()).paginate(page=request.args.get("page", 1, type=int), per_page=8, error_out=False)
    return render_template("admin/users_list.html", pagination=pagination, users=pagination.items,
                           roles=Role.query.order_by(Role.id).all(), manager_mode=manager_mode,
                           active_page="managers" if manager_mode else "users")


@admin_bp.route("/users/new", methods=["GET", "POST"])
@admin_required
def user_create():
    form = UserForm()
    form.role_id.choices = [(role.id, role.title) for role in Role.query.order_by(Role.id)]
    if form.validate_on_submit():
        if not form.password.data:
            form.password.errors.append("Для нового пользователя задайте пароль не короче 8 символов.")
        elif User.query.filter(or_(User.login == form.login.data.strip(), User.email == form.email.data.strip())).first():
            form.login.errors.append("Пользователь с таким логином или email уже существует.")
        else:
            user = User()
            form.populate_obj(user)
            user.login = user.login.strip()
            user.email = user.email.strip()
            user.password_hash = generate_password_hash(form.password.data)
            db.session.add(user)
            db.session.flush()
            audit("Создание", "user", user.id, user.full_name)
            db.session.commit()
            flash("Пользователь создан.", "success")
            return redirect(url_for("admin.users_list"))
    return render_template("admin/user_form.html", form=form, edited_user=None, active_page="users")


@admin_bp.route("/users/<int:user_id>/edit", methods=["GET", "POST"])
@admin_required
def user_edit(user_id):
    user = db.get_or_404(User, user_id)
    form = UserForm(obj=user)
    form.role_id.choices = [(role.id, role.title) for role in Role.query.order_by(Role.id)]
    if form.validate_on_submit():
        duplicate = User.query.filter(User.id != user.id, or_(User.login == form.login.data.strip(), User.email == form.email.data.strip())).first()
        if duplicate:
            form.login.errors.append("Логин или email занят другим пользователем.")
        elif user.id == current_user.id and not form.is_active.data:
            form.is_active.errors.append("Нельзя заблокировать собственную учётную запись.")
        else:
            form.populate_obj(user)
            user.login = user.login.strip()
            user.email = user.email.strip()
            if form.password.data:
                user.password_hash = generate_password_hash(form.password.data)
            audit("Редактирование", "user", user.id, f"{user.full_name}; роль {user.role_id}")
            db.session.commit()
            flash("Данные пользователя обновлены.", "success")
            return redirect(url_for("admin.users_list"))
    return render_template("admin/user_form.html", form=form, edited_user=user, active_page="users")


@admin_bp.post("/users/<int:user_id>/delete")
@admin_required
def user_delete(user_id):
    user = db.get_or_404(User, user_id)
    if user.id == current_user.id:
        flash("Собственную учётную запись нельзя удалить.", "error")
    elif user.managed_bookings.count():
        flash("Менеджер назначен на заявки: заблокируйте учётную запись вместо удаления.", "error")
    else:
        name = user.full_name
        audit("Удаление", "user", user.id, name)
        db.session.delete(user)
        db.session.commit()
        flash(f"Пользователь «{name}» удалён.", "info")
    return redirect(request.referrer or url_for("admin.users_list"))


@admin_bp.get("/roles")
@admin_required
def roles_list():
    return render_template("admin/roles_list.html", roles=Role.query.order_by(Role.id).all(), active_page="roles")


@admin_bp.route("/roles/<int:role_id>/edit", methods=["GET", "POST"])
@admin_required
def role_edit(role_id):
    role = db.get_or_404(Role, role_id)
    form = RoleForm(obj=role, permissions=role.permission_list)
    if form.validate_on_submit():
        role.title = form.title.data
        if role.name != "admin":
            role.permissions = ",".join(form.permissions.data)
        audit("Настройка прав", "role", role.id, f"{role.title}: {role.permissions}")
        db.session.commit()
        flash("Права роли сохранены.", "success")
        return redirect(url_for("admin.roles_list"))
    return render_template("admin/role_form.html", form=form, role=role, active_page="roles")


@admin_bp.get("/bookings")
@admin_required
def bookings_list():
    query = Booking.query
    search = request.args.get("q", "").strip()
    status = request.args.get("status", "")
    if search:
        like = f"%{search}%"
        query = query.filter(or_(Booking.reference.ilike(like), Booking.customer_name.ilike(like), Booking.customer_email.ilike(like)))
    if status in STATUS_LABELS:
        query = query.filter(Booking.status == status)
    pagination = query.order_by(Booking.created_at.desc()).paginate(page=request.args.get("page", 1, type=int), per_page=8, error_out=False)
    managers = User.query.join(Role).filter(Role.name == "manager", User.is_active.is_(True)).all()
    forms = {}
    for booking in pagination.items:
        form = BookingForm(prefix=f"booking-{booking.id}-", obj=booking)
        form.manager_id.choices = [(0, "Не назначен")] + [(m.id, m.full_name) for m in managers]
        form.manager_id.data = booking.manager_id or 0
        forms[booking.id] = form
    return render_template("admin/bookings_list.html", pagination=pagination, bookings=pagination.items,
                           forms=forms, active_page="bookings")


@admin_bp.post("/bookings/<int:booking_id>")
@admin_required
def booking_update(booking_id):
    booking = db.get_or_404(Booking, booking_id)
    form = BookingForm(prefix=f"booking-{booking.id}-")
    managers = User.query.join(Role).filter(Role.name == "manager", User.is_active.is_(True)).all()
    form.manager_id.choices = [(0, "Не назначен")] + [(m.id, m.full_name) for m in managers]
    if form.validate_on_submit():
        booking.status = form.status.data
        booking.manager_id = form.manager_id.data or None
        audit("Изменение заявки", "booking", booking.id, f"{booking.reference}: {STATUS_LABELS[booking.status]}")
        db.session.commit()
        flash(f"Заявка {booking.reference} обновлена.", "success")
    else:
        flash("Проверьте параметры заявки.", "error")
    return redirect(url_for("admin.bookings_list", page=request.args.get("page", 1)))


@admin_bp.get("/logs")
@admin_required
def logs_list():
    query = AuditLog.query
    entity = request.args.get("entity", "")
    if entity:
        query = query.filter(AuditLog.entity == entity)
    pagination = query.order_by(AuditLog.created_at.desc()).paginate(page=request.args.get("page", 1, type=int), per_page=12, error_out=False)
    return render_template("admin/logs_list.html", pagination=pagination, logs=pagination.items, active_page="logs")
