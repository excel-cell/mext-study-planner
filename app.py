# force redeploy
from asyncio import tasks

from flask import Flask, render_template, request, redirect, session, url_for
from flask_login import LoginManager, UserMixin, login_user, login_required, logout_user, current_user
from werkzeug.security import check_password_hash, generate_password_hash
from datetime import datetime
import sqlite3
from flask_login import login_user
from abc import ABC, abstractmethod

app = Flask(__name__)
app.secret_key = 'mext-super-secret-key'
app.config['SESSION_COOKIE_SAMESITE'] = 'Lax'
app.config['SESSION_COOKIE_SECURE'] = False

from datetime import datetime, date, timedelta

def get_deadline_status(due_date_str, done=False):
    if not due_date_str:
        return None, None

    due = datetime.strptime(due_date_str, '%Y-%m-%d').date()
    today = date.today()

    if done:
        return 'Selesai', 'completed'

    if due < today:
        return 'Terlambat', 'overdue'

    if due == today:
        return 'Hari ini', 'today'

    if due == today + timedelta(days=1):
        return 'Besok', 'tomorrow'

    days = (due - today).days
    return f'H-{days}', 'future'

# ================= DATABASE =================

def get_db():
    conn = sqlite3.connect('todo.db')
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    conn = get_db()

    conn.execute('''
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE NOT NULL,
            password TEXT NOT NULL
        )
    ''')

    conn.execute('''
        CREATE TABLE IF NOT EXISTS tasks (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            text TEXT NOT NULL,
            done INTEGER DEFAULT 0,
            completed_at TEXT,
            due_date TEXT,
            FOREIGN KEY(user_id) REFERENCES users(id)
        )
    ''')

    conn.execute('''
        CREATE TABLE IF NOT EXISTS events (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            title TEXT NOT NULL,
            event_date TEXT NOT NULL,
            FOREIGN KEY(user_id) REFERENCES users(id)
        )
    ''')

    conn.commit()
    conn.close()

init_db()


# ================= LOGIN MANAGER =================

login_manager = LoginManager()
login_manager.init_app(app)
login_manager.login_view = 'login'


class User(UserMixin):
    def __init__(self, id, username):
        self.id = id
        self.username = username


@login_manager.user_loader
def load_user(user_id):
    conn = get_db()
    user = conn.execute(
        'SELECT * FROM users WHERE id = ?',
        (user_id,)
    ).fetchone()
    conn.close()

    if user:
        return User(user['id'], user['username'])
    return None


# ================= AUTH =================

@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        username = request.form['username']
        password = request.form['password']

        hashed = generate_password_hash(password)

        conn = get_db()

        try:
            conn.execute(
                'INSERT INTO users (username, password) VALUES (?, ?)',
                (username, hashed)
            )
            conn.commit()
            conn.close()
            return redirect(url_for('login'))

        except:
            conn.close()
            return 'Username sudah dipakai'

    return render_template('register.html')


@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = request.form['username']
        password = request.form['password']

        conn = get_db()
        user = conn.execute(
            'SELECT * FROM users WHERE username=?',
            (username,)
        ).fetchone()
        conn.close()

        if user and check_password_hash(user['password'], password):
            login_user(User(user['id'], user['username']))
            return redirect('/')

    return render_template('login.html')


@app.route('/logout')
@login_required
def logout():
    logout_user()
    return redirect(url_for('login'))


# ================= MAIN APP =================

@app.route('/')
@login_required
def home():
    conn = get_db()

    tasks = conn.execute(
        'SELECT * FROM tasks WHERE user_id=? ORDER BY id DESC',
        (current_user.id,)
    ).fetchall()

    # ubah Row -> dict agar bisa ditambah field baru
    tasks = [dict(task) for task in tasks]

    for task in tasks:
        text, status = get_deadline_status(task['due_date'], task['done'])
        task['deadline_text'] = text
        task['deadline_status'] = status

    conn.close()

    total = len(tasks)
    completed = sum(1 for t in tasks if t['done'])
    progress = int((completed / total) * 100) if total > 0 else 0

    today = datetime.now().date()

    task_list = []

    for t in tasks:
        due = None
        if t['due_date']:
            due = datetime.strptime(t['due_date'], '%Y-%m-%d').date()

        task_list.append({
            'id': t['id'],
            'text': t['text'],
            'done': t['done'],
            'due_date': t['due_date'],
            'is_today': due == today if due else False,
            'is_overdue': due < today if due and not t['done'] else False,
            'is_tomorrow': due == today + timedelta(days=1) if due else False,
            'deadline_text': t['deadline_text'],
            'deadline_status': t['deadline_status']
        })

    return render_template(
        'index.html',
        tasks=task_list,
        total=total,
        completed=completed,
        progress=progress
    )

    # ===== STREAK =====
    dates = conn.execute(
        '''
        SELECT DISTINCT completed_at
        FROM tasks
        WHERE user_id = ?
          AND done = 1
          AND completed_at IS NOT NULL
        ORDER BY completed_at DESC
        ''',
        (current_user.id,)
    ).fetchall()

    streak = 0

    if dates:
        today = datetime.now().date()

        completed_dates = [
            datetime.strptime(d['completed_at'], '%Y-%m-%d').date()
            for d in dates
        ]

        current = today

        if current not in completed_dates:
            current = current.fromordinal(current.toordinal() - 1)

        while current in completed_dates:
            streak += 1
            current = current.fromordinal(current.toordinal() - 1)

    conn.close()   # ✅ taruh di sini

    return render_template(
        'index.html',
        tasks=python_tasks,
        completed=completed,
        total=total,
        progress=progress,
        streak=streak,
        username=current_user.username
    )

@app.route('/add', methods=['POST'])
@login_required
def add_task():
    task = request.form.get('task')
    due_date = request.form.get('due_date')

    if task:
        conn = get_db()

        conn.execute(
            'INSERT INTO tasks (user_id, text, due_date) VALUES (?, ?, ?)',
            (current_user.id, task, due_date)
        )

        conn.commit()
        conn.close()

    return redirect('/')


@app.route('/toggle/<int:task_id>')
@login_required
def toggle_task(task_id):
    conn = get_db()

    task = conn.execute(
        'SELECT * FROM tasks WHERE id = ? AND user_id = ?',
        (task_id, current_user.id)
    ).fetchone()

    if task['done']:
        conn.execute(
            'UPDATE tasks SET done = 0, completed_at = NULL WHERE id = ?',
            (task_id,)
        )
    else:
        conn.execute(
            'UPDATE tasks SET done = 1, completed_at = ? WHERE id = ?',
            (datetime.now().strftime('%Y-%m-%d'), task_id)
        )

    conn.commit()

    conn.close()
    return redirect('/')


@app.route('/delete/<int:task_id>')
@login_required
def delete_task(task_id):
    conn = get_db()

    conn.execute(
        'DELETE FROM tasks WHERE id = ? AND user_id = ?',
        (task_id, current_user.id)
    )

    conn.commit()
    conn.close()

    return redirect('/')

@app.route('/clear_completed')
@login_required
def clear_completed():
    conn = get_db()

    conn.execute(
        'DELETE FROM tasks WHERE user_id = ? AND done = 1',
        (current_user.id,)
    )

    conn.commit()
    conn.close()

    return redirect('/')

@app.route('/stats')
@login_required
def stats():
    conn = get_db()

    tasks = conn.execute(
        'SELECT * FROM tasks WHERE user_id = ?',
        (current_user.id,)
    ).fetchall()

    conn.close()

    total = len(tasks)
    completed = sum(1 for t in tasks if t['done'])
    progress = int((completed / total) * 100) if total > 0 else 0

    labels = ['Selesai', 'Belum']
    values = [completed, total - completed]

    return render_template(
        'stats.html',
        total=total,
        completed=completed,
        progress=progress,
        labels=labels,
        values=values
    )
    
@app.route('/calendar')
@login_required
def calendar_view():
    from datetime import date
    import calendar

    today = date.today()
    year = today.year
    month = today.month

    conn = get_db()

    rows = conn.execute(
        'SELECT due_date, COUNT(*) as total FROM tasks WHERE user_id=? AND due_date IS NOT NULL GROUP BY due_date',
        (current_user.id,)
    ).fetchall()

    conn.close()

    task_map = {row['due_date']: row['total'] for row in rows}

    cal = calendar.monthcalendar(year, month)

    return render_template(
        'calendar.html',
        cal=cal,
        year=year,
        month=month,
        task_map=task_map,
        today=today.day
    )

@app.route('/calendar/day/<date_str>')
@login_required
def calendar_day(date_str):
    conn = get_db()

    tasks = conn.execute(
        'SELECT * FROM tasks WHERE user_id=? AND due_date=? ORDER BY done, id DESC',
        (current_user.id, date_str)
    ).fetchall()

    conn.close()

    return render_template(
        'day_tasks.html',
        date_str=date_str,
        tasks=tasks
    )

if __name__ == '__main__':
    app.run(host='0.0.0.0', port=5000, debug=True)