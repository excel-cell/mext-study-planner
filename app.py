from flask import Flask, render_template, request, redirect
import sqlite3

app = Flask(__name__)

def get_db():
    conn = sqlite3.connect('todo.db')
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    conn = get_db()
    conn.execute('''
        CREATE TABLE IF NOT EXISTS tasks (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            text TEXT NOT NULL,
            done INTEGER DEFAULT 0,
            position INTEGER DEFAULT 0
        )
    ''')
    conn.commit()
    conn.close()

init_db()

tasks = []

@app.route('/')
def home():
    filter_type = request.args.get('filter', 'all')

    conn = get_db()

    if filter_type == 'done':
        tasks = conn.execute('SELECT * FROM tasks ORDER BY position ASC WHERE done = 1').fetchall()
    elif filter_type == 'pending':
        tasks = conn.execute('SELECT * FROM tasks ORDER BY position ASC WHERE done = 0').fetchall()
    else:
        tasks = conn.execute('SELECT * FROM tasks ORDER BY position ASC').fetchall()

    all_tasks = conn.execute('SELECT * FROM tasks ORDER BY position ASC').fetchall()
    conn.close()

    completed = sum(1 for task in all_tasks if task['done'])
    total = len(all_tasks)
    pending = total - completed

    progress = int((completed / total) * 100) if total > 0 else 0

    return render_template(
        'index.html',
        tasks=tasks,
        completed=completed,
        pending=pending,
        total=total,
        progress=progress,
        filter_type=filter_type
    )

@app.route('/add', methods=['POST'])
def add_task():
    task = request.form.get('task')

    if task:
        conn = get_db()

        max_pos = conn.execute(
            'SELECT COALESCE(MAX(position), 0) FROM tasks'
        ).fetchone()[0]

        conn.execute(
            'INSERT INTO tasks (text, position) VALUES (?, ?)',
            (task, max_pos + 1)
        )

        conn.commit()
        conn.close()

    return redirect('/')

@app.route('/toggle/<int:index>')
def toggle_task(index):
    conn = get_db()
    task = conn.execute('SELECT done FROM tasks WHERE id = ?', (index,)).fetchone()

    if task:
        new_done = 0 if task['done'] else 1
        conn.execute('UPDATE tasks SET done = ? WHERE id = ?', (new_done, index))
        conn.commit()

    conn.close()
    return redirect('/')

@app.route('/delete/<int:index>')
def delete_task(index):
    conn = get_db()
    conn.execute('DELETE FROM tasks WHERE id = ?', (index,))
    conn.commit()
    conn.close()

    return redirect('/')

@app.route('/move_up/<int:task_id>')
def move_up(task_id):
    conn = get_db()

    current = conn.execute(
        'SELECT * FROM tasks WHERE id = ?',
        (task_id,)
    ).fetchone()

    above = conn.execute(
        'SELECT * FROM tasks WHERE position < ? ORDER BY position DESC LIMIT 1',
        (current['position'],)
    ).fetchone()

    if above:
        conn.execute(
            'UPDATE tasks SET position = ? WHERE id = ?',
            (above['position'], current['id'])
        )
        conn.execute(
            'UPDATE tasks SET position = ? WHERE id = ?',
            (current['position'], above['id'])
        )
        conn.commit()

    conn.close()
    return redirect('/')


@app.route('/move_down/<int:task_id>')
def move_down(task_id):
    conn = get_db()

    current = conn.execute(
        'SELECT * FROM tasks WHERE id = ?',
        (task_id,)
    ).fetchone()

    below = conn.execute(
        'SELECT * FROM tasks WHERE position > ? ORDER BY position ASC LIMIT 1',
        (current['position'],)
    ).fetchone()

    if below:
        conn.execute(
            'UPDATE tasks SET position = ? WHERE id = ?',
            (below['position'], current['id'])
        )
        conn.execute(
            'UPDATE tasks SET position = ? WHERE id = ?',
            (current['position'], below['id'])
        )
        conn.commit()

    conn.close()
    return redirect('/')

@app.route('/clear_completed')
def clear_completed():
    conn = get_db()
    conn.execute('DELETE FROM tasks WHERE done = 1')
    conn.commit()
    conn.close()

    return redirect('/')

if __name__ == '__main__':
    app.run(host='0.0.0.0', port=10000)