from flask import Flask, render_template, request, jsonify, url_for, redirect, session, g
from functools import wraps
import sqlite3
import os

app = Flask(__name__, template_folder='Templates')
app.config['SECRET_KEY'] = 'simpleng_susi_lamang_walang_oras'
DATABASE = 'petcare.db'

def get_db():
    db = getattr(g, '_database', None)
    if db is None:
        db = g._database = sqlite3.connect(DATABASE)
        db.row_factory = sqlite3.Row
    return db

def init_db():
    db = sqlite3.connect(DATABASE)
    db.row_factory = sqlite3.Row
    db.executescript('''
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE NOT NULL,
            password TEXT NOT NULL,
            role TEXT DEFAULT 'staff',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );
        
        CREATE TABLE IF NOT EXISTS owners (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            contact TEXT,
            address TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );
        
        CREATE TABLE IF NOT EXISTS animals (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            species TEXT NOT NULL,
            breed TEXT,
            age INTEGER,
            owner_id INTEGER,
            status TEXT DEFAULT 'Active',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (owner_id) REFERENCES owners(id)
        );
        
        CREATE TABLE IF NOT EXISTS vaccinations (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            animal_id INTEGER NOT NULL,
            vaccine_type TEXT NOT NULL,
            date_given TEXT,
            next_due TEXT,
            status TEXT DEFAULT 'Completed',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (animal_id) REFERENCES animals(id)
        );
        
        CREATE TABLE IF NOT EXISTS lost_found (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            animal_id INTEGER,
            report_type TEXT NOT NULL,
            location TEXT,
            date_reported TEXT,
            status TEXT DEFAULT 'Open',
            description TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (animal_id) REFERENCES animals(id)
        );
        
        CREATE TABLE IF NOT EXISTS adoptions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            animal_id INTEGER NOT NULL,
            adopter_name TEXT NOT NULL,
            contact TEXT,
            address TEXT,
            date_adopted TEXT,
            status TEXT DEFAULT 'Pending',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (animal_id) REFERENCES animals(id)
        );
        
        CREATE TABLE IF NOT EXISTS activity_logs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            action TEXT NOT NULL,
            module TEXT NOT NULL,
            details TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );
    ''')
    db.execute("INSERT OR IGNORE INTO users (username, password, role) VALUES (?, ?, ?)",
               ('admin', '123456', 'admin'))
    db.commit()
    db.close()

@app.teardown_appcontext
def close_connection(exception):
    db = getattr(g, '_database', None)
    if db is not None:
        db.close()

def log_activity(action, module, details=''):
    try:
        db = get_db()
        db.execute('INSERT INTO activity_logs (action, module, details) VALUES (?, ?, ?)',
                   (action, module, details))
        db.commit()
    except:
        pass

def login_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        if not session.get('logged_in'):
            return redirect(url_for('login_page'))
        return f(*args, **kwargs)
    return decorated

@app.route('/')
def login_page():
    if session.get('logged_in'):
        return redirect(url_for('dashboard_page'))
    return render_template('login.html')

@app.route('/dashboard')
@login_required
def dashboard_page():
    return render_template('dashboard.html')

@app.route('/animal-registry')
@login_required
def animal_registry_page():
    return render_template('animal_registry.html')

@app.route('/owners')
@login_required
def owners_page():
    return render_template('owners.html')

@app.route('/vaccinations')
@login_required
def vaccinations_page():
    return render_template('vaccinations.html')

@app.route('/lost-found')
@login_required
def lost_found_page():
    return render_template('lost_found.html')

@app.route('/adoptions')
@login_required
def adoptions_page():
    return render_template('adoptions.html')

@app.route('/users')
@login_required
def users_page():
    return render_template('users.html')

@app.route('/api/login', methods=['POST'])
def login_api():
    data = request.get_json()
    if not data:
        return jsonify({"status": "error", "message": "Missing request data"}), 400

    username = data.get('username')
    password = data.get('password')
    
    db = get_db()
    user = db.execute('SELECT * FROM users WHERE username = ? AND password = ?', 
                      (username, password)).fetchone()
    
    if user or (username == 'admin' and password == '123456'):
        if not user and username == 'admin':
            db.execute('INSERT INTO users (username, password, role) VALUES (?, ?, ?)',
                      ('admin', '123456', 'admin'))
            db.commit()
        session['logged_in'] = True
        session.permanent = True
        log_activity('Login', 'System', f'User {username} logged in')
        return jsonify({"status": "success", "redirect": url_for('dashboard_page')}), 200
    else:
        return jsonify({"status": "error", "message": "Invalid Username or Password"}), 401

@app.route('/api/logout', methods=['POST'])
def logout_api():
    session.pop('logged_in', None)
    return jsonify({
        "status": "success",
        "redirect": url_for('login_page')
    }), 200

@app.route('/api/dashboard/stats')
@login_required
def dashboard_stats():
    db = get_db()
    stats = {
        'registered': db.execute('SELECT COUNT(*) FROM animals').fetchone()[0] or 0,
        'owners': db.execute('SELECT COUNT(*) FROM owners').fetchone()[0] or 0,
        'vaccinated': db.execute('SELECT COUNT(*) FROM vaccinations').fetchone()[0] or 0,
        'lost_found': db.execute('SELECT COUNT(*) FROM lost_found').fetchone()[0] or 0,
        'adoptions': db.execute('SELECT COUNT(*) FROM adoptions').fetchone()[0] or 0,
        'users': db.execute('SELECT COUNT(*) FROM users').fetchone()[0] or 0
    }
    return jsonify(stats)

@app.route('/api/dashboard/activity')
@login_required
def dashboard_activity():
    db = get_db()
    logs = db.execute(
        'SELECT * FROM activity_logs ORDER BY created_at DESC LIMIT 20'
    ).fetchall()
    return jsonify([dict(row) for row in logs])

@app.route('/api/owners', methods=['GET'])
@login_required
def get_owners():
    db = get_db()
    owners = db.execute('SELECT * FROM owners ORDER BY id DESC').fetchall()
    return jsonify([dict(row) for row in owners])

@app.route('/api/owners', methods=['POST'])
@login_required
def create_owner():
    data = request.get_json()
    db = get_db()
    cursor = db.execute(
        'INSERT INTO owners (name, contact, address) VALUES (?, ?, ?)',
        (data['name'], data.get('contact', ''), data.get('address', ''))
    )
    db.commit()
    log_activity('Create', 'Owners', f"Added owner {data['name']}")
    return jsonify({"id": cursor.lastrowid, "status": "success"})

@app.route('/api/owners/<int:id>', methods=['PUT'])
@login_required
def update_owner(id):
    data = request.get_json()
    db = get_db()
    db.execute(
        'UPDATE owners SET name = ?, contact = ?, address = ? WHERE id = ?',
        (data['name'], data.get('contact', ''), data.get('address', ''), id)
    )
    db.commit()
    log_activity('Update', 'Owners', f"Updated owner ID {id}")
    return jsonify({"status": "success"})

@app.route('/api/owners/<int:id>', methods=['DELETE'])
@login_required
def delete_owner(id):
    db = get_db()
    db.execute('DELETE FROM owners WHERE id = ?', (id,))
    db.commit()
    log_activity('Delete', 'Owners', f"Deleted owner ID {id}")
    return jsonify({"status": "success"})

@app.route('/api/owners/list')
@login_required
def owners_list():
    db = get_db()
    owners = db.execute('SELECT id, name FROM owners ORDER BY name').fetchall()
    return jsonify([dict(row) for row in owners])

@app.route('/api/animals', methods=['GET'])
@login_required
def get_animals():
    db = get_db()
    animals = db.execute('''
        SELECT a.*, o.name as owner_name 
        FROM animals a 
        LEFT JOIN owners o ON a.owner_id = o.id 
        ORDER BY a.id DESC
    ''').fetchall()
    return jsonify([dict(row) for row in animals])

@app.route('/api/animals', methods=['POST'])
@login_required
def create_animal():
    data = request.get_json()
    db = get_db()
    cursor = db.execute(
        'INSERT INTO animals (name, species, breed, age, owner_id, status) VALUES (?, ?, ?, ?, ?, ?)',
        (data['name'], data['species'], data.get('breed', ''), data.get('age', 0), 
         data.get('owner_id'), data.get('status', 'Active'))
    )
    db.commit()
    log_activity('Create', 'Animal Registry', f"Added animal {data['name']}")
    return jsonify({"id": cursor.lastrowid, "status": "success"})

@app.route('/api/animals/<int:id>', methods=['PUT'])
@login_required
def update_animal(id):
    data = request.get_json()
    db = get_db()
    db.execute(
        'UPDATE animals SET name = ?, species = ?, breed = ?, age = ?, owner_id = ?, status = ? WHERE id = ?',
        (data['name'], data['species'], data.get('breed', ''), data.get('age', 0),
         data.get('owner_id'), data.get('status', 'Active'), id)
    )
    db.commit()
    log_activity('Update', 'Animal Registry', f"Updated animal ID {id}")
    return jsonify({"status": "success"})

@app.route('/api/animals/<int:id>', methods=['DELETE'])
@login_required
def delete_animal(id):
    db = get_db()
    db.execute('DELETE FROM animals WHERE id = ?', (id,))
    db.commit()
    log_activity('Delete', 'Animal Registry', f"Deleted animal ID {id}")
    return jsonify({"status": "success"})

@app.route('/api/animals/list')
@login_required
def animals_list():
    db = get_db()
    animals = db.execute('SELECT id, name FROM animals ORDER BY name').fetchall()
    return jsonify([dict(row) for row in animals])

@app.route('/api/vaccinations', methods=['GET'])
@login_required
def get_vaccinations():
    db = get_db()
    rows = db.execute('''
        SELECT v.*, a.name as animal_name 
        FROM vaccinations v 
        LEFT JOIN animals a ON v.animal_id = a.id 
        ORDER BY v.id DESC
    ''').fetchall()
    return jsonify([dict(row) for row in rows])

@app.route('/api/vaccinations', methods=['POST'])
@login_required
def create_vaccination():
    data = request.get_json()
    db = get_db()
    cursor = db.execute(
        'INSERT INTO vaccinations (animal_id, vaccine_type, date_given, next_due, status) VALUES (?, ?, ?, ?, ?)',
        (data['animal_id'], data['vaccine_type'], data.get('date_given', ''), 
         data.get('next_due', ''), data.get('status', 'Completed'))
    )
    db.commit()
    log_activity('Create', 'Vaccinations', f"Added vaccination for animal ID {data['animal_id']}")
    return jsonify({"id": cursor.lastrowid, "status": "success"})

@app.route('/api/vaccinations/<int:id>', methods=['PUT'])
@login_required
def update_vaccination(id):
    data = request.get_json()
    db = get_db()
    db.execute(
        'UPDATE vaccinations SET animal_id = ?, vaccine_type = ?, date_given = ?, next_due = ?, status = ? WHERE id = ?',
        (data['animal_id'], data['vaccine_type'], data.get('date_given', ''),
         data.get('next_due', ''), data.get('status', 'Completed'), id)
    )
    db.commit()
    log_activity('Update', 'Vaccinations', f"Updated vaccination ID {id}")
    return jsonify({"status": "success"})

@app.route('/api/vaccinations/<int:id>', methods=['DELETE'])
@login_required
def delete_vaccination(id):
    db = get_db()
    db.execute('DELETE FROM vaccinations WHERE id = ?', (id,))
    db.commit()
    log_activity('Delete', 'Vaccinations', f"Deleted vaccination ID {id}")
    return jsonify({"status": "success"})

@app.route('/api/lost-found', methods=['GET'])
@login_required
def get_lost_found():
    db = get_db()
    rows = db.execute('''
        SELECT l.*, a.name as animal_name 
        FROM lost_found l 
        LEFT JOIN animals a ON l.animal_id = a.id 
        ORDER BY l.id DESC
    ''').fetchall()
    return jsonify([dict(row) for row in rows])

@app.route('/api/lost-found', methods=['POST'])
@login_required
def create_lost_found():
    data = request.get_json()
    db = get_db()
    cursor = db.execute(
        'INSERT INTO lost_found (animal_id, report_type, location, date_reported, status, description) VALUES (?, ?, ?, ?, ?, ?)',
        (data.get('animal_id'), data['report_type'], data.get('location', ''), 
         data.get('date_reported', ''), data.get('status', 'Open'), data.get('description', ''))
    )
    db.commit()
    log_activity('Create', 'Lost & Found', f"Added {data['report_type']} report")
    return jsonify({"id": cursor.lastrowid, "status": "success"})

@app.route('/api/lost-found/<int:id>', methods=['PUT'])
@login_required
def update_lost_found(id):
    data = request.get_json()
    db = get_db()
    db.execute(
        'UPDATE lost_found SET animal_id = ?, report_type = ?, location = ?, date_reported = ?, status = ?, description = ? WHERE id = ?',
        (data.get('animal_id'), data['report_type'], data.get('location', ''),
         data.get('date_reported', ''), data.get('status', 'Open'), data.get('description', ''), id)
    )
    db.commit()
    log_activity('Update', 'Lost & Found', f"Updated report ID {id}")
    return jsonify({"status": "success"})

@app.route('/api/lost-found/<int:id>', methods=['DELETE'])
@login_required
def delete_lost_found(id):
    db = get_db()
    db.execute('DELETE FROM lost_found WHERE id = ?', (id,))
    db.commit()
    log_activity('Delete', 'Lost & Found', f"Deleted report ID {id}")
    return jsonify({"status": "success"})

@app.route('/api/adoptions', methods=['GET'])
@login_required
def get_adoptions():
    db = get_db()
    rows = db.execute('''
        SELECT ad.*, a.name as animal_name 
        FROM adoptions ad 
        LEFT JOIN animals a ON ad.animal_id = a.id 
        ORDER BY ad.id DESC
    ''').fetchall()
    return jsonify([dict(row) for row in rows])

@app.route('/api/adoptions', methods=['POST'])
@login_required
def create_adoption():
    data = request.get_json()
    db = get_db()
    cursor = db.execute(
        'INSERT INTO adoptions (animal_id, adopter_name, contact, address, date_adopted, status) VALUES (?, ?, ?, ?, ?, ?)',
        (data['animal_id'], data['adopter_name'], data.get('contact', ''), 
         data.get('address', ''), data.get('date_adopted', ''), data.get('status', 'Pending'))
    )
    db.commit()
    log_activity('Create', 'Adoption', f"Added adoption for animal ID {data['animal_id']}")
    return jsonify({"id": cursor.lastrowid, "status": "success"})

@app.route('/api/adoptions/<int:id>', methods=['PUT'])
@login_required
def update_adoption(id):
    data = request.get_json()
    db = get_db()
    db.execute(
        'UPDATE adoptions SET animal_id = ?, adopter_name = ?, contact = ?, address = ?, date_adopted = ?, status = ? WHERE id = ?',
        (data['animal_id'], data['adopter_name'], data.get('contact', ''),
         data.get('address', ''), data.get('date_adopted', ''), data.get('status', 'Pending'), id)
    )
    db.commit()
    log_activity('Update', 'Adoption', f"Updated adoption ID {id}")
    return jsonify({"status": "success"})

@app.route('/api/adoptions/<int:id>', methods=['DELETE'])
@login_required
def delete_adoption(id):
    db = get_db()
    db.execute('DELETE FROM adoptions WHERE id = ?', (id,))
    db.commit()
    log_activity('Delete', 'Adoption', f"Deleted adoption ID {id}")
    return jsonify({"status": "success"})

@app.route('/api/users', methods=['GET'])
@login_required
def get_users():
    db = get_db()
    users = db.execute('SELECT id, username, role, created_at FROM users ORDER BY id DESC').fetchall()
    return jsonify([dict(row) for row in users])

@app.route('/api/users', methods=['POST'])
@login_required
def create_user():
    data = request.get_json()
    db = get_db()
    try:
        cursor = db.execute(
            'INSERT INTO users (username, password, role) VALUES (?, ?, ?)',
            (data['username'], data['password'], data.get('role', 'staff'))
        )
        db.commit()
        log_activity('Create', 'User Management', f"Added user {data['username']}")
        return jsonify({"id": cursor.lastrowid, "status": "success"})
    except sqlite3.IntegrityError:
        return jsonify({"status": "error", "message": "Username already exists"}), 400

@app.route('/api/users/<int:id>', methods=['PUT'])
@login_required
def update_user(id):
    data = request.get_json()
    db = get_db()
    if data.get('password'):
        db.execute(
            'UPDATE users SET username = ?, password = ?, role = ? WHERE id = ?',
            (data['username'], data['password'], data.get('role', 'staff'), id)
        )
    else:
        db.execute(
            'UPDATE users SET username = ?, role = ? WHERE id = ?',
            (data['username'], data.get('role', 'staff'), id)
        )
    db.commit()
    log_activity('Update', 'User Management', f"Updated user ID {id}")
    return jsonify({"status": "success"})

@app.route('/api/users/<int:id>', methods=['DELETE'])
@login_required
def delete_user(id):
    db = get_db()
    db.execute('DELETE FROM users WHERE id = ?', (id,))
    db.commit()
    log_activity('Delete', 'User Management', f"Deleted user ID {id}")
    return jsonify({"status": "success"})

if __name__ == '__main__':
    init_db()
    app.run(debug=True)