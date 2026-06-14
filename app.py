from __future__ import annotations

import os
import sqlite3
import uuid
from datetime import datetime
from pathlib import Path

from flask import Flask, flash, g, redirect, render_template, request, send_from_directory, session, url_for
from werkzeug.utils import secure_filename

BASE_DIR = Path(__file__).resolve().parent
DB_PATH = BASE_DIR / 'shame_board.db'
UPLOAD_FOLDER = BASE_DIR / 'uploads'
UPLOAD_FOLDER.mkdir(exist_ok=True)

ALLOWED_EXTENSIONS = {'png', 'jpg', 'jpeg', 'webp', 'gif'}
MOD_PASSWORD = '141022'

app = Flask(__name__)
app.secret_key = os.environ.get('FLASK_SECRET_KEY', 'dev-secret-change-me')
app.config['MAX_CONTENT_LENGTH'] = 15 * 1024 * 1024
app.config['UPLOAD_FOLDER'] = str(UPLOAD_FOLDER)


def get_db():
    db = getattr(g, '_db', None)
    if db is None:
        db = g._db = sqlite3.connect(DB_PATH)
        db.row_factory = sqlite3.Row
    return db


@app.teardown_appcontext
def close_db(_exc):
    db = getattr(g, '_db', None)
    if db is not None:
        db.close()


def init_db():
    with sqlite3.connect(DB_PATH) as db:
        db.execute(
            '''
            CREATE TABLE IF NOT EXISTS posts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                body TEXT NOT NULL,
                image_path TEXT,
                status TEXT NOT NULL DEFAULT 'pending',
                created_at TEXT NOT NULL
            )
            '''
        )
        db.execute(
            '''
            CREATE TABLE IF NOT EXISTS reactions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                post_id INTEGER NOT NULL,
                session_id TEXT NOT NULL,
                reaction TEXT NOT NULL,
                created_at TEXT NOT NULL,
                UNIQUE(post_id, session_id, reaction),
                FOREIGN KEY(post_id) REFERENCES posts(id) ON DELETE CASCADE
            )
            '''
        )
        db.commit()


@app.before_request
def ensure_session():
    session.setdefault('uid', uuid.uuid4().hex)
    session.setdefault('is_mod', False)


def now_str():
    return datetime.now().strftime('%d.%m.%Y %H:%M')


def allowed_file(filename: str) -> bool:
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS


def save_image(file_storage):
    if not file_storage or not getattr(file_storage, 'filename', ''):
        return None
    if not allowed_file(file_storage.filename):
        return None
    original = secure_filename(file_storage.filename)
    unique_name = f'{uuid.uuid4().hex}_{original}'
    file_storage.save(UPLOAD_FOLDER / unique_name)
    return unique_name


def reaction_counts(post_id: int):
    db = get_db()
    rows = db.execute(
        'SELECT reaction, COUNT(*) AS cnt FROM reactions WHERE post_id = ? GROUP BY reaction',
        (post_id,),
    ).fetchall()
    counts = {'clown': 0, 'poop': 0, 'like': 0, 'dislike': 0}
    for row in rows:
        counts[row['reaction']] = row['cnt']
    return counts


@app.context_processor
def inject_globals():
    return {'is_mod': bool(session.get('is_mod'))}


@app.route('/')
def landing():
    return render_template('landing.html')


@app.route('/app')
def app_home():
    return render_template('home.html')


@app.route('/board')
def board():
    db = get_db()
    posts = db.execute(
        "SELECT * FROM posts WHERE status = 'approved' ORDER BY id DESC"
    ).fetchall()
    counts = {p['id']: reaction_counts(p['id']) for p in posts}
    user_rows = db.execute(
        'SELECT post_id, reaction FROM reactions WHERE session_id = ?',
        (session['uid'],),
    ).fetchall()
    user_reactions = {row['post_id']: row['reaction'] for row in user_rows}
    return render_template('board.html', posts=posts, counts=counts, user_reactions=user_reactions)


@app.route('/submit', methods=['GET', 'POST'])
def submit_announcement():
    if request.method == 'POST':
        title = request.form.get('title', '').strip() or 'без названия'
        body = request.form.get('body', '').strip()
        image = request.files.get('image')

        if not body:
            flash('нужно заполнить текст объявления')
            return redirect(url_for('submit_announcement'))

        image_name = save_image(image)
        if image and image.filename and image_name is None:
            flash('неподдерживаемый формат изображения')
            return redirect(url_for('submit_announcement'))

        db = get_db()
        db.execute(
            "INSERT INTO posts (title, body, image_path, status, created_at) VALUES (?, ?, ?, 'pending', ?)",
            (title, body, image_name, now_str()),
        )
        db.commit()
        flash('объявление отправлено на проверку модераторам')
        return redirect(url_for('submit_announcement'))

    return render_template('submit.html')


@app.route('/support')
def support():
    return render_template('support.html')


@app.route('/complaint')
def complaint():
    return render_template('complaint.html')


@app.route('/mod-login', methods=['POST'])
def mod_login():
    password = request.form.get('password', '')
    if password == MOD_PASSWORD:
        session['is_mod'] = True
        return ('ok', 200)
    return ('bad', 403)


@app.route('/logout-mod')
def logout_mod():
    session['is_mod'] = False
    flash('режим модератора выключен')
    return redirect(url_for('app_home'))


@app.route('/moderator')
def moderator():
    if not session.get('is_mod'):
        flash('сначала введи секретный пароль')
        return redirect(url_for('app_home'))

    db = get_db()
    pending = db.execute(
        "SELECT * FROM posts WHERE status = 'pending' ORDER BY id DESC"
    ).fetchall()
    return render_template('moderator.html', pending=pending)


@app.route('/react/<int:post_id>/<reaction>', methods=['POST'])
def react(post_id: int, reaction: str):
    if reaction not in {'clown', 'poop', 'like', 'dislike'}:
        flash('неизвестная реакция')
        return redirect(url_for('board'))

    db = get_db()
    post = db.execute("SELECT id FROM posts WHERE id = ? AND status = 'approved'", (post_id,)).fetchone()
    if not post:
        flash('пост не найден')
        return redirect(url_for('board'))

    try:
        db.execute(
            'INSERT INTO reactions (post_id, session_id, reaction, created_at) VALUES (?, ?, ?, ?)',
            (post_id, session['uid'], reaction, now_str()),
        )
        db.commit()
        flash('реакция сохранена')
    except sqlite3.IntegrityError:
        flash('эту реакцию уже ставили с этого устройства')
    return redirect(url_for('board'))


@app.route('/moderator/send/<int:post_id>', methods=['POST'])
def moderator_send(post_id: int):
    if not session.get('is_mod'):
        flash('доступ только для модератора')
        return redirect(url_for('app_home'))
    db = get_db()
    db.execute("UPDATE posts SET status = 'approved' WHERE id = ?", (post_id,))
    db.commit()
    flash('объявление отправлено на доску')
    return redirect(url_for('moderator'))


@app.route('/moderator/reject/<int:post_id>', methods=['POST'])
def moderator_reject(post_id: int):
    if not session.get('is_mod'):
        flash('доступ только для модератора')
        return redirect(url_for('app_home'))
    db = get_db()
    row = db.execute('SELECT image_path FROM posts WHERE id = ?', (post_id,)).fetchone()
    if row and row['image_path']:
        try:
            (UPLOAD_FOLDER / row['image_path']).unlink(missing_ok=True)
        except Exception:
            pass
    db.execute('DELETE FROM reactions WHERE post_id = ?', (post_id,))
    db.execute('DELETE FROM posts WHERE id = ?', (post_id,))
    db.commit()
    flash('объявление отклонено')
    return redirect(url_for('moderator'))


@app.route('/moderator/edit/<int:post_id>', methods=['POST'])
def moderator_edit(post_id: int):
    if not session.get('is_mod'):
        flash('доступ только для модератора')
        return redirect(url_for('app_home'))

    title = request.form.get('title', '').strip() or 'без названия'
    body = request.form.get('body', '').strip()
    if not body:
        flash('текст не может быть пустым')
        return redirect(url_for('moderator'))

    image = request.files.get('image')
    image_name = None
    if image and image.filename:
        image_name = save_image(image)
        if image_name is None:
            flash('неверный формат новой картинки')
            return redirect(url_for('moderator'))

    db = get_db()
    old = db.execute('SELECT image_path FROM posts WHERE id = ?', (post_id,)).fetchone()
    if not old:
        flash('объявление не найдено')
        return redirect(url_for('moderator'))

    if image_name and old['image_path']:
        try:
            (UPLOAD_FOLDER / old['image_path']).unlink(missing_ok=True)
        except Exception:
            pass

    if image_name:
        db.execute('UPDATE posts SET title = ?, body = ?, image_path = ? WHERE id = ?', (title, body, image_name, post_id))
    else:
        db.execute('UPDATE posts SET title = ?, body = ? WHERE id = ?', (title, body, post_id))
    db.commit()
    flash('объявление исправлено')
    return redirect(url_for('moderator'))


@app.route('/uploads/<path:filename>')
def uploaded_file(filename: str):
    return send_from_directory(app.config['UPLOAD_FOLDER'], filename)


if __name__ == '__main__':
    init_db()
    app.run(debug=True, host='0.0.0.0', port=5000)
