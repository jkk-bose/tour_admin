from flask_wtf import FlaskForm
from wtforms import BooleanField, DateField, DecimalField, IntegerField, PasswordField, SelectField, SelectMultipleField, StringField, TextAreaField
from wtforms.validators import DataRequired, Email, Length, NumberRange, Optional


class LoginForm(FlaskForm):
    login = StringField("Логин", validators=[DataRequired(), Length(min=3, max=50)])
    password = PasswordField("Пароль", validators=[DataRequired(), Length(min=8, max=128)])


class TourForm(FlaskForm):
    title = StringField("Название тура", validators=[DataRequired(), Length(max=150)])
    destination = StringField("Направление", validators=[DataRequired(), Length(max=120)])
    description = TextAreaField("Описание", validators=[Optional(), Length(max=2000)])
    duration_days = IntegerField("Длительность, дней", validators=[DataRequired(), NumberRange(min=1, max=90)])
    price = DecimalField("Цена, ₽", validators=[DataRequired(), NumberRange(min=0)])
    seats = IntegerField("Доступно мест", validators=[DataRequired(), NumberRange(min=0, max=10000)])
    departure_date = DateField("Дата отправления", validators=[Optional()])
    image_url = StringField("URL изображения", validators=[Optional(), Length(max=500)])
    is_active = BooleanField("Тур опубликован")


class UserForm(FlaskForm):
    full_name = StringField("ФИО", validators=[DataRequired(), Length(max=150)])
    login = StringField("Логин", validators=[DataRequired(), Length(min=3, max=50)])
    email = StringField("Email", validators=[DataRequired(), Email(), Length(max=150)])
    role_id = SelectField("Роль", coerce=int, validators=[DataRequired()])
    password = PasswordField("Пароль", validators=[Optional(), Length(min=8, max=128)])
    is_active = BooleanField("Учётная запись активна")


class RoleForm(FlaskForm):
    title = StringField("Название роли", validators=[DataRequired(), Length(max=100)])
    permissions = SelectMultipleField("Разрешения", choices=[
        ("dashboard.view", "Просмотр статистики"),
        ("tours.view", "Просмотр туров"),
        ("tours.edit", "Управление турами"),
        ("bookings.view", "Просмотр заявок"),
        ("bookings.edit", "Управление заявками"),
        ("users.view", "Просмотр пользователей"),
        ("users.edit", "Управление пользователями"),
        ("roles.edit", "Настройка прав доступа"),
        ("logs.view", "Просмотр журнала действий"),
    ])


class BookingForm(FlaskForm):
    status = SelectField("Статус", choices=[
        ("new", "Новая"), ("confirmed", "Подтверждена"),
        ("paid", "Оплачена"), ("cancelled", "Отменена"),
    ])
    manager_id = SelectField("Ответственный менеджер", coerce=int, validators=[Optional()], validate_choice=False)
