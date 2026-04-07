from flask import Blueprint, render_template, request, redirect, url_for, flash, session, send_file, g
from werkzeug.security import generate_password_hash
from datetime import datetime
import pandas as pd
import io
import os
import uuid
import sys

from database import get_db
from auth import login_required, permission_required

settings_bp = Blueprint('settings', __name__)

if getattr(sys, 'frozen', False):
    basedir = os.path.dirname(sys.executable)
else:
    basedir = os.path.abspath(os.path.dirname(__file__))

DB_NAME = os.path.join(basedir, "patrimonio_ti.db")

@settings_bp.route('/configuracoes', methods=['GET', 'POST'])
@permission_required('perm_config')
def configuracoes():
    if request.method == 'POST' and 'license_key' in request.form:
        key_input = request.form.get('license_key', '').strip()
        license_path = os.path.join(basedir, "licenca.key")
        
        # Fazemos a validação direta aqui para evitar Erro 500 de importação (from app import...) no EXE compilado
        import hashlib
        mac_address = uuid.getnode()
        secret_salt = "PROPRIEDADE_INTELLECTUAL_DE_SEU_NOME_2024_ACERVO"
        expected_signature = hashlib.sha256(f"{mac_address}{secret_salt}".encode()).hexdigest()
        
        if key_input == expected_signature:
            with open(license_path, 'w') as f:
                f.write(key_input)
            flash("Sistema ATIVADO!", "success")
            return redirect(url_for('settings.configuracoes'))
        else:
            if os.path.exists(license_path): os.remove(license_path)
            flash("Chave inválida.", "error")
            return redirect(url_for('settings.configuracoes'))
            
    db = get_db()
    users = db.execute('SELECT id, username, perm_movimentacao, perm_cadastro, perm_config, perm_kiosk FROM usuarios ORDER BY username').fetchall()
    machine_id = uuid.getnode()
    
    # --- NOVO: Obtém IP da máquina e Lê o Log ---
    import socket
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))
        meu_ip = s.getsockname()[0]
        s.close()
    except: 
        meu_ip = "127.0.0.1"
    url_acesso = f"https://{meu_ip}:8080"
    
    log_path = os.path.join(basedir, 'sistema_erros.log')
    if os.path.exists(log_path):
        with open(log_path, 'r', encoding='utf-8', errors='ignore') as f:
            log_content = "".join(f.readlines()[-100:]) # Pega as últimas 100 linhas para não travar
    else:
        log_content = "Nenhum log de inicialização encontrado ainda."
        
    # g.license_status e g.days_left são definidos no before_request do app.py
    return render_template('configuracoes.html', users=users, status=g.license_status, days=g.days_left, machine_id=machine_id, url_acesso=url_acesso, log_content=log_content)

@settings_bp.route('/configuracoes/add_user', methods=['GET', 'POST'])
@permission_required('perm_config')
def add_user():
    if request.method == 'POST':
        username = request.form['username']
        password = request.form['password']
        perm_movimentacao = 1 if 'perm_movimentacao' in request.form else 0
        perm_cadastro = 1 if 'perm_cadastro' in request.form else 0
        perm_config = 1 if 'perm_config' in request.form else 0
        perm_kiosk = 1 if 'perm_kiosk' in request.form else 0
        db = get_db()
        db.execute('INSERT INTO usuarios (username, password, perm_movimentacao, perm_cadastro, perm_config, perm_kiosk) VALUES (?, ?, ?, ?, ?, ?)', (username, generate_password_hash(password), perm_movimentacao, perm_cadastro, perm_config, perm_kiosk))
        db.commit()
        flash(f'Usuário {username} criado!', 'success')
        return redirect(url_for('settings.configuracoes'))
    return render_template('add_user.html')

@settings_bp.route('/configuracoes/edit_user/<int:user_id>', methods=['GET', 'POST'])
@permission_required('perm_config')
def edit_user(user_id):
    db = get_db()
    user = db.execute('SELECT * FROM usuarios WHERE id = ?', (user_id,)).fetchone()
    if request.method == 'POST':
        password = request.form.get('password')
        perm_movimentacao = 1 if 'perm_movimentacao' in request.form else 0
        perm_cadastro = 1 if 'perm_cadastro' in request.form else 0
        perm_config = 1 if 'perm_config' in request.form else 0
        perm_kiosk = 1 if 'perm_kiosk' in request.form else 0
        if password:
            db.execute('UPDATE usuarios SET password = ?, perm_movimentacao = ?, perm_cadastro = ?, perm_config = ?, perm_kiosk = ? WHERE id = ?', (generate_password_hash(password), perm_movimentacao, perm_cadastro, perm_config, perm_kiosk, user_id))
        else:
            db.execute('UPDATE usuarios SET perm_movimentacao = ?, perm_cadastro = ?, perm_config = ?, perm_kiosk = ? WHERE id = ?', (perm_movimentacao, perm_cadastro, perm_config, perm_kiosk, user_id))
        db.commit()
        flash(f'Usuário atualizado!', 'success')
        return redirect(url_for('settings.configuracoes'))
    return render_template('edit_user.html', user=user)

@settings_bp.route('/configuracoes/remove_user/<int:user_id>', methods=['POST'])
@permission_required('perm_config')
def remove_user(user_id):
    if user_id == 1:
        flash('Não é possível remover o usuário administrador principal.', 'error')
        return redirect(url_for('settings.configuracoes'))
    db = get_db()
    db.execute('DELETE FROM usuarios WHERE id = ?', (user_id,))
    db.commit()
    flash('Usuário removido.', 'success')
    return redirect(url_for('settings.configuracoes'))

@settings_bp.route('/configuracoes/cleanup_history', methods=['POST'])
@permission_required('perm_config')
def cleanup_history():
    db = get_db()
    cursor = db.execute("DELETE FROM historico WHERE data < date('now', '-30 days')")
    db.commit()
    flash(f'{cursor.rowcount} registros de histórico com mais de 30 dias foram removidos.', 'success')
    return redirect(url_for('settings.configuracoes'))

@settings_bp.route('/configuracoes/backup')
@permission_required('perm_config')
def backup_db():
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    return send_file(DB_NAME, as_attachment=True, download_name=f'backup_acervo_{timestamp}.db')

@settings_bp.route('/exportar')
@permission_required('perm_cadastro')
def exportar():
    conn = get_db()
    df_notebooks = pd.read_sql_query("SELECT * FROM notebooks", conn)
    df_sessoes = pd.read_sql_query("SELECT * FROM sessoes_uso ORDER BY data_inicio DESC", conn)
    df_problemas = pd.read_sql_query("SELECT * FROM problemas ORDER BY data_registro DESC", conn)
    df_historico = pd.read_sql_query("SELECT * FROM historico ORDER BY data DESC", conn)
    output = io.BytesIO()
    with pd.ExcelWriter(output, engine='openpyxl') as writer:
        df_notebooks.to_excel(writer, sheet_name='Inventario', index=False)
        df_sessoes.to_excel(writer, sheet_name='Sessoes_de_Uso', index=False)
        df_problemas.to_excel(writer, sheet_name='Problemas_e_Manutencao', index=False)
        df_historico.to_excel(writer, sheet_name='Historico_Completo', index=False)
    output.seek(0)
    return send_file(output, as_attachment=True, download_name='relatorio_acervo.xlsx', mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')

@settings_bp.route('/configuracoes/clear_logs', methods=['POST'])
@permission_required('perm_config')
def clear_logs():
    log_path = os.path.join(basedir, 'sistema_erros.log')
    if os.path.exists(log_path):
        with open(log_path, 'w', encoding='utf-8') as f:
            f.write("") # Apaga todo o conteúdo do arquivo
        flash('Logs do sistema limpos com sucesso!', 'success')
    return redirect(url_for('settings.configuracoes'))