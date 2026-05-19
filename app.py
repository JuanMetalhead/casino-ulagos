import os
from flask import Flask, render_template, request, redirect, url_for, flash, session, send_from_directory, jsonify
from datetime import datetime, date
from functools import wraps
from werkzeug.security import generate_password_hash, check_password_hash
from flask_sqlalchemy import SQLAlchemy
import secrets
import string

app = Flask(__name__)
app.secret_key = 'your_secret_key'

# Configuración de la base de datos
basedir = os.path.abspath(os.path.dirname(__file__))
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///' + os.path.join(basedir, 'menu.db')
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

# Inicialización de la base de datos
db = SQLAlchemy(app)

# Configuración de rutas para archivos estáticos
UPLOAD_FOLDER = os.path.join(os.path.dirname(__file__), 'static', 'images')
app.config['UPLOAD_FOLDER'] = UPLOAD_FOLDER

# Asegurarse de que el directorio de imágenes existe
if not os.path.exists(UPLOAD_FOLDER):
    os.makedirs(UPLOAD_FOLDER)

# Modelos de la base de datos
class User(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False)
    password = db.Column(db.String(120), nullable=False)
    role = db.Column(db.String(20), nullable=False, default='user')

class Menu(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    day = db.Column(db.String(20), nullable=False)
    time = db.Column(db.String(20), nullable=False)
    menu = db.Column(db.Text, nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    foods = db.relationship('Food', backref='menu', lazy=True, cascade='all, delete-orphan')

class Food(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    description = db.Column(db.Text)
    menu_id = db.Column(db.Integer, db.ForeignKey('menu.id'), nullable=False)
    order = db.Column(db.Integer, nullable=False)  # Para mantener el orden de los alimentos

class Inventory(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    day = db.Column(db.String(20), nullable=False)
    menu_id = db.Column(db.Integer, db.ForeignKey('menu.id'), nullable=False)
    total_plates = db.Column(db.Integer, default=100)
    available_plates = db.Column(db.Integer, default=100)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

class Reservation(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    menu_id = db.Column(db.Integer, db.ForeignKey('menu.id'), nullable=False)
    day = db.Column(db.String(20), nullable=False)
    plate_number = db.Column(db.Integer, nullable=False)  # 1, 2, o 3
    reservation_date = db.Column(db.Date, nullable=False)
    reservation_time = db.Column(db.DateTime, default=datetime.utcnow)
    status = db.Column(db.String(20), default='active')  # active, cancelled
    reservation_code = db.Column(db.String(25), unique=True, nullable=False)

class PlateInventory(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    day = db.Column(db.String(20), nullable=False)
    menu_id = db.Column(db.Integer, db.ForeignKey('menu.id'), nullable=False)
    plate_number = db.Column(db.Integer, nullable=False)  # 1, 2, 3
    available_plates = db.Column(db.Integer, default=100)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

# Decorador para verificar si el usuario está autenticado
def login_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if 'username' not in session:
            flash('Por favor inicia sesión para acceder a esta página.', 'warning')
            return redirect(url_for('login'))
        return f(*args, **kwargs)
    return decorated_function

# Decorador para verificar si el usuario es admin
def admin_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if 'username' not in session or session.get('role') != 'admin':
            flash('No tienes permisos para acceder a esta página.', 'danger')
            return redirect(url_for('index'))
        return f(*args, **kwargs)
    return decorated_function

def get_day_name(date_str):
    days = {
        0: 'lunes',
        1: 'martes',
        2: 'miercoles',
        3: 'jueves',
        4: 'viernes',
        5: 'sabado',
        6: 'domingo'
    }
    date_obj = datetime.strptime(date_str, '%Y-%m-%d')
    return days[date_obj.weekday()]

@app.route('/', methods=['GET', 'POST'])
def index():
    if request.method == 'POST':
        if 'username' in request.form:
            # Proceso de login
            username = request.form.get('username')
            password = request.form.get('password')
            
            user = User.query.filter_by(username=username).first()
            if user and check_password_hash(user.password, password):
                session['username'] = username
                session['role'] = user.role
                session['user_id'] = user.id
                flash(f'Bienvenido {username}!', 'success')
                return redirect(url_for('index'))
            else:
                flash('Usuario o contraseña incorrectos.', 'danger')
                return redirect(url_for('index'))
        else:
            # Proceso de consulta de menú
            selected_date = request.form.get('date')
            if not selected_date:
                flash('Por favor seleccione una fecha.', 'warning')
                return redirect(url_for('index'))

            day_name = get_day_name(selected_date)
            if day_name in ['sabado', 'domingo']:
                flash('No hay servicio de almuerzo los fines de semana.', 'warning')
                return redirect(url_for('index'))

            menu = Menu.query.filter_by(day=day_name).first()
            if menu:
                # Obtener el número del día
                date_obj = datetime.strptime(selected_date, '%Y-%m-%d')
                day_number = date_obj.day
                return render_template('index.html', 
                                    menu=menu,
                                    selected_day=f"{day_name.capitalize()} {day_number}")
            else:
                flash('No hay menú disponible para esta fecha.', 'warning')
                return redirect(url_for('index'))
    
    return render_template('index.html')

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = request.form.get('username')
        password = request.form.get('password')
        
        user = User.query.filter_by(username=username).first()
        if user and check_password_hash(user.password, password):
            session['username'] = username
            session['role'] = user.role
            session['user_id'] = user.id
            flash(f'Bienvenido {username}!', 'success')
            return redirect(url_for('index'))
        else:
            flash('Usuario o contraseña incorrectos.', 'danger')
    return render_template('login.html')

@app.route('/logout')
def logout():
    session.clear()
    flash('Sesión cerrada exitosamente.', 'info')
    return redirect(url_for('index'))

@app.route('/admin')
@admin_required
def admin():
    menus = Menu.query.all()
    
    # Obtener información de inventario para cada menú
    for menu in menus:
        menu.inventory_info = []
        foods = menu.menu.split('\n')
        
        for plate_number in [1, 2, 3]:
            plate_inventory = PlateInventory.query.filter_by(
                day=menu.day,
                menu_id=menu.id,
                plate_number=plate_number
            ).first()
            
            # Obtener el nombre del plato
            plate_name = foods[plate_number - 1].strip() if plate_number <= len(foods) else f'Almuerzo {plate_number}'
            
            # Obtener la cantidad disponible
            available = plate_inventory.available_plates if plate_inventory else 100
            
            menu.inventory_info.append({
                'number': plate_number,
                'name': plate_name,
                'available': available
            })
    
    return render_template('admin.html', menus=menus)

@app.route('/admin/menu', methods=['GET', 'POST'])
@admin_required
def admin_menu():
    if request.method == 'POST':
        day = request.form.get('day')
        hour = request.form.get('hour')
        minute = request.form.get('minute')
        
        # Validar y formatear la hora
        try:
            hour = int(hour)
            minute = int(minute)
            if not (0 <= hour <= 23 and 0 <= minute <= 59):
                flash('Hora inválida. Use formato 24 horas.', 'danger')
                return redirect(url_for('admin_menu'))
            time = f"{hour:02d}:{minute:02d}"
        except ValueError:
            flash('Por favor ingrese valores numéricos válidos para la hora.', 'danger')
            return redirect(url_for('admin_menu'))
        
        # Obtener los tres menús
        menu1 = request.form.get('menu1', '').strip()
        menu2 = request.form.get('menu2', '').strip()
        menu3 = request.form.get('menu3', '').strip()
        
        # Combinar los menús con saltos de línea
        menu_text = f"{menu1}\n{menu2}\n{menu3}"

        existing_menu = Menu.query.filter_by(day=day).first()
        if existing_menu:
            existing_menu.menu = menu_text
            existing_menu.time = time
        else:
            new_menu = Menu(day=day, menu=menu_text, time=time)
            db.session.add(new_menu)
        
        db.session.commit()
        flash(f'Menú actualizado para {day}.', 'success')
        return redirect(url_for('admin_menu'))

    menus = Menu.query.all()
    return render_template('admin_menu.html', menus=menus)

@app.route('/admin/menu/edit/<int:id>', methods=['GET', 'POST'])
@admin_required
def edit_menu(id):
    menu = Menu.query.get_or_404(id)
    if request.method == 'POST':
        menu.time = request.form.get('time', '12:00 - 13:00')
        menu.menu = request.form.get('menu')
        db.session.commit()
        flash('Menú actualizado exitosamente.', 'success')
        return redirect(url_for('admin_menu'))
    return render_template('edit_menu.html', menu=menu)

@app.route('/admin/menu/update_food/<int:id>', methods=['POST'])
@admin_required
def update_food(id):
    menu = Menu.query.get_or_404(id)
    try:
        data = request.get_json()
        menu.menu = data.get('menu')
        db.session.commit()
        return jsonify({'success': True, 'message': 'Menú actualizado exitosamente'})
    except Exception as e:
        return jsonify({'success': False, 'message': str(e)}), 400

@app.route('/admin/menu/get_food/<int:id>')
@admin_required
def get_food(id):
    menu = Menu.query.get_or_404(id)
    return jsonify({
        'id': menu.id,
        'day': menu.day,
        'time': menu.time,
        'menu': menu.menu
    })

@app.route('/admin/menu/delete/<int:id>')
@admin_required
def delete_menu(id):
    menu = Menu.query.get_or_404(id)
    db.session.delete(menu)
    db.session.commit()
    flash('Menú eliminado exitosamente.', 'success')
    return redirect(url_for('admin_menu'))

@app.route('/update', methods=['GET', 'POST'])
@admin_required
def update_schedule():
    if request.method == 'POST':
        day = request.form.get('day')
        time = request.form.get('time')
        
        # Obtener los tres menús
        menu1 = request.form.get('menu1', '').strip()
        menu2 = request.form.get('menu2', '').strip()
        menu3 = request.form.get('menu3', '').strip()
        
        # Combinar los menús con saltos de línea
        menu_text = f"{menu1}\n{menu2}\n{menu3}"

        existing_menu = Menu.query.filter_by(day=day).first()
        if existing_menu:
            existing_menu.menu = menu_text
            existing_menu.time = time
        else:
            new_menu = Menu(day=day, menu=menu_text, time=time)
            db.session.add(new_menu)
        
        db.session.commit()
        flash(f'Horario actualizado para {day}.', 'success')
        return redirect(url_for('update_schedule'))

    menus = Menu.query.all()
    return render_template('update.html', menus=menus)

@app.route('/reserve', methods=['GET', 'POST'])
@login_required
def reserve_meal():
    if request.method == 'POST':
        selected_date = request.form.get('date')
        plate_number = int(request.form.get('plate_number'))
        
        if not selected_date:
            flash('Por favor seleccione una fecha.', 'warning')
            return redirect(url_for('reserve_meal'))

        day_name = get_day_name(selected_date)
        if day_name in ['sabado', 'domingo']:
            flash('No hay servicio de almuerzo los fines de semana.', 'warning')
            return redirect(url_for('reserve_meal'))

        menu = Menu.query.filter_by(day=day_name).first()
        if not menu:
            flash('No hay menú disponible para esta fecha.', 'warning')
            return redirect(url_for('reserve_meal'))

        # Obtener el nombre del plato seleccionado
        foods = menu.menu.split('\n')
        plate_name = foods[plate_number - 1].strip() if plate_number <= len(foods) else f'Almuerzo {plate_number}'

        # Verificar inventario específico del plato
        plate_inventory = PlateInventory.query.filter_by(day=day_name, menu_id=menu.id, plate_number=plate_number).first()
        if not plate_inventory:
            # Crear inventario inicial si no existe
            plate_inventory = PlateInventory(day=day_name, menu_id=menu.id, plate_number=plate_number, available_plates=100)
            db.session.add(plate_inventory)
            db.session.commit()

        if plate_inventory.available_plates <= 0:
            flash('Lo sentimos, no hay platos disponibles para este almuerzo en la fecha seleccionada.', 'warning')
            return redirect(url_for('reserve_meal'))

        # Verificar si el usuario ya tiene una reserva para esta fecha
        existing_reservation = Reservation.query.filter_by(
            user_id=session.get('user_id'),
            reservation_date=datetime.strptime(selected_date, '%Y-%m-%d').date(),
            status='active'
        ).first()

        if existing_reservation:
            flash('Ya tienes una reserva para esta fecha.', 'warning')
            return redirect(url_for('reserve_meal'))

        # Generar código único de reserva
        reservation_code = generate_reservation_code()
        while Reservation.query.filter_by(reservation_code=reservation_code).first():
            reservation_code = generate_reservation_code()

        # Crear la reserva
        reservation = Reservation(
            user_id=session.get('user_id'),
            menu_id=menu.id,
            day=day_name,
            plate_number=plate_number,
            reservation_date=datetime.strptime(selected_date, '%Y-%m-%d').date(),
            reservation_code=reservation_code
        )

        # Actualizar inventario solo del plato seleccionado
        plate_inventory.available_plates -= 1

        db.session.add(reservation)
        db.session.commit()

        flash(f'Reserva realizada exitosamente para: {plate_name}! Código: {reservation_code}', 'success')
        return redirect(url_for('my_reservations'))

    return render_template('reserve.html')

@app.route('/my-reservations')
@login_required
def my_reservations():
    user_id = session.get('user_id')
    reservations = Reservation.query.filter_by(user_id=user_id, status='active').order_by(Reservation.reservation_date.desc()).all()
    
    # Obtener los nombres de los platos para cada reserva
    for reservation in reservations:
        menu = Menu.query.get(reservation.menu_id)
        if menu:
            foods = menu.menu.split('\n')
            if reservation.plate_number <= len(foods):
                reservation.plate_name = foods[reservation.plate_number - 1].strip()
            else:
                reservation.plate_name = f'Almuerzo {reservation.plate_number}'
        else:
            reservation.plate_name = f'Almuerzo {reservation.plate_number}'
    
    return render_template('my_reservations.html', reservations=reservations)

@app.route('/cancel-reservation/<int:id>')
@login_required
def cancel_reservation(id):
    reservation = Reservation.query.get_or_404(id)
    
    if reservation.user_id != session.get('user_id'):
        flash('No tienes permisos para cancelar esta reserva.', 'danger')
        return redirect(url_for('my_reservations'))

    # Actualizar inventario del plato específico
    plate_inventory = PlateInventory.query.filter_by(
        day=reservation.day,
        menu_id=reservation.menu_id,
        plate_number=reservation.plate_number
    ).first()
    if plate_inventory:
        plate_inventory.available_plates += 1

    reservation.status = 'cancelled'
    db.session.commit()
    
    flash('Reserva cancelada exitosamente.', 'success')
    return redirect(url_for('my_reservations'))

@app.route('/admin/inventory')
@admin_required
def admin_inventory():
    inventories = Inventory.query.all()
    return render_template('admin_inventory.html', inventories=inventories)

@app.route('/admin/create-user', methods=['GET', 'POST'])
@admin_required
def create_user():
    if request.method == 'POST':
        username = request.form.get('username')
        password = request.form.get('password')
        confirm_password = request.form.get('confirm_password')
        role = request.form.get('role', 'user')

        # Validaciones
        if not username or not password:
            flash('Todos los campos son obligatorios.', 'danger')
            return redirect(url_for('create_user'))

        if password != confirm_password:
            flash('Las contraseñas no coinciden.', 'danger')
            return redirect(url_for('create_user'))

        if len(password) < 6:
            flash('La contraseña debe tener al menos 6 caracteres.', 'danger')
            return redirect(url_for('create_user'))

        # Verificar si el usuario ya existe
        if User.query.filter_by(username=username).first():
            flash('El nombre de usuario ya existe.', 'danger')
            return redirect(url_for('create_user'))

        # Crear el nuevo usuario
        hashed_password = generate_password_hash(password)
        new_user = User(username=username, password=hashed_password, role=role)
        
        db.session.add(new_user)
        db.session.commit()
        
        flash(f'Usuario {username} creado exitosamente.', 'success')
        return redirect(url_for('admin'))

    return render_template('create_user.html')

@app.route('/get_availability', methods=['POST'])
@login_required
def get_availability():
    data = request.get_json()
    selected_date = data.get('date')
    if not selected_date:
        return jsonify({'error': 'Fecha no proporcionada'}), 400

    day_name = get_day_name(selected_date)
    if day_name in ['sabado', 'domingo']:
        return jsonify({'error': 'No hay servicio los fines de semana'}), 400

    menu = Menu.query.filter_by(day=day_name).first()
    if not menu:
        return jsonify({'error': 'No hay menú disponible'}), 400

    # Obtener los nombres de los platos del menú
    foods = menu.menu.split('\n')
    plate_names = {}
    for i, food in enumerate(foods, 1):
        if food.strip():
            plate_names[f'almuerzo{i}'] = food.strip()

    # Consultar inventario de cada plato
    availability = {}
    for plate_number in [1, 2, 3]:
        plate_inventory = PlateInventory.query.filter_by(day=day_name, menu_id=menu.id, plate_number=plate_number).first()
        if not plate_inventory:
            available = 100
        else:
            available = plate_inventory.available_plates
        
        plate_key = f'almuerzo{plate_number}'
        availability[plate_key] = {
            'available': available,
            'name': plate_names.get(plate_key, f'Almuerzo {plate_number}')
        }

    return jsonify(availability)

@app.route('/admin/menu/get_menu/<day>')
@admin_required
def get_menu_by_day(day):
    menu = Menu.query.filter_by(day=day).first()
    if menu:
        foods = menu.menu.split('\n')
        return jsonify({
            'time': menu.time,
            'menu1': foods[0].strip() if len(foods) > 0 else '',
            'menu2': foods[1].strip() if len(foods) > 1 else '',
            'menu3': foods[2].strip() if len(foods) > 2 else ''
        })
    else:
        return jsonify({
            'time': '12:00',
            'menu1': '',
            'menu2': '',
            'menu3': ''
        })

@app.route('/admin/fix_inventory')
@admin_required
def fix_inventory():
    """Función para corregir el inventario si hay inconsistencias"""
    try:
        # Obtener todos los menús
        menus = Menu.query.all()
        
        for menu in menus:
            # Para cada plato (1, 2, 3)
            for plate_number in [1, 2, 3]:
                # Verificar si existe inventario para este plato
                plate_inventory = PlateInventory.query.filter_by(
                    day=menu.day,
                    menu_id=menu.id,
                    plate_number=plate_number
                ).first()
                
                if not plate_inventory:
                    # Crear inventario si no existe
                    plate_inventory = PlateInventory(
                        day=menu.day,
                        menu_id=menu.id,
                        plate_number=plate_number,
                        available_plates=100
                    )
                    db.session.add(plate_inventory)
                    print(f"Inventario creado para {menu.day} - Plato {plate_number}")
                else:
                    # Verificar que no tenga más de 100 platos disponibles
                    if plate_inventory.available_plates > 100:
                        plate_inventory.available_plates = 100
                        print(f"Inventario corregido para {menu.day} - Plato {plate_number}: {plate_inventory.available_plates}")
        
        db.session.commit()
        flash('Inventario corregido exitosamente.', 'success')
        
    except Exception as e:
        db.session.rollback()
        flash(f'Error al corregir inventario: {str(e)}', 'danger')
    
    return redirect(url_for('admin'))

def generate_reservation_code():
    """Genera un código aleatorio de 25 caracteres con letras y números"""
    characters = string.ascii_letters + string.digits  # Letras mayúsculas, minúsculas y números
    return ''.join(secrets.choice(characters) for _ in range(25))

def migrate_database():
    """Migra la base de datos para agregar la nueva columna reservation_code"""
    with app.app_context():
        try:
            # Verificar si la columna reservation_code existe
            result = db.session.execute("PRAGMA table_info(reservation)")
            columns = [row[1] for row in result.fetchall()]
            
            if 'reservation_code' not in columns:
                # Agregar la nueva columna
                db.session.execute("ALTER TABLE reservation ADD COLUMN reservation_code VARCHAR(25)")
                
                # Generar códigos para reservas existentes
                existing_reservations = Reservation.query.all()
                for reservation in existing_reservations:
                    reservation_code = generate_reservation_code()
                    while Reservation.query.filter_by(reservation_code=reservation_code).first():
                        reservation_code = generate_reservation_code()
                    reservation.reservation_code = reservation_code
                
                db.session.commit()
                print("Base de datos migrada exitosamente. Columna reservation_code agregada.")
            else:
                print("La columna reservation_code ya existe.")
                
        except Exception as e:
            db.session.rollback()
            print(f"Error durante la migración: {str(e)}")

def init_db():
    with app.app_context():
        # Crear todas las tablas
        db.create_all()
        
        # Migrar la base de datos si es necesario
        migrate_database()
        
        # Crear usuario admin si no existe
        if not User.query.filter_by(username='admin').first():
            admin = User(
                username='admin',
                password=generate_password_hash('admin123'),
                role='admin'
            )
            db.session.add(admin)
            db.session.commit()
            print("Usuario admin creado exitosamente")
        else:
            print("El usuario admin ya existe")

@app.route('/admin/migrate-db')
@admin_required
def admin_migrate_db():
    """Ruta para migrar la base de datos manualmente"""
    try:
        migrate_database()
        flash('Base de datos migrada exitosamente.', 'success')
    except Exception as e:
        flash(f'Error durante la migración: {str(e)}', 'danger')
    
    return redirect(url_for('admin'))

if __name__ == '__main__':
    init_db()  # Inicializar la base de datos
    app.run(debug=True)