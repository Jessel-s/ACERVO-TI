from flask import Blueprint, render_template, request, redirect, url_for, flash, session
from werkzeug.security import check_password_hash, generate_password_hash
from functools import wraps
from database import get_db

auth_bp = Blueprint('auth', __name__)

def login_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if 'user_id' not in session:
            flash('Por favor, faça login para acessar esta página.', 'warning')
            session['next_url'] = request.url
            return redirect(url_for('auth.login'))
        return f(*args, **kwargs)
    return decorated_function

def permission_required(permission):
    def decorator(f):
        @wraps(f)
        def decorated_function(*args, **kwargs):
            if 'user_id' not in session:
                session['next_url'] = request.url
                return redirect(url_for('auth.login'))
            if not session.get(permission):
                flash('Acesso negado. Você não tem permissão para realizar esta ação.', 'error')
                return redirect(url_for('dashboard'))
            return f(*args, **kwargs)
        return decorated_function
    return decorator

@auth_bp.route('/login', methods=('GET', 'POST'))
def login():
    if request.method == 'POST':
        username = request.form['username']
        password = request.form['password']
        db = get_db()
        user = db.execute('SELECT * FROM usuarios WHERE username = ?', (username,)).fetchone()
        if user is None:
            flash('Usuário não encontrado.', 'error')
        elif not check_password_hash(user['password'], password):
            flash('Senha incorreta.', 'error')
        else:
            next_url = session.get('next_url')
            session.clear()
            session['user_id'] = user['id']
            session['username'] = user['username']
            session['perm_movimentacao'] = user['perm_movimentacao']
            session['perm_cadastro'] = user['perm_cadastro']
            session['perm_config'] = user['perm_config']
            session['perm_kiosk'] = user['perm_kiosk']
            if next_url:
                return redirect(next_url)
            return redirect(url_for('dashboard'))
    return render_template('login.html')

@auth_bp.route('/logout')
def logout():
    session.clear()
    return redirect(url_for('auth.login'))