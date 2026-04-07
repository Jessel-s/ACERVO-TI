# c:\DESENVOLVIMENTO\gestao_ativos_web\app.py
from flask import Flask, render_template, render_template_string, request, redirect, url_for, flash, g, send_file, session
import sqlite3
from datetime import datetime, timedelta
import pandas as pd
import os
import uuid
import hashlib
import logging
from logging.handlers import RotatingFileHandler
import traceback
import sys
from flask_wtf.csrf import CSRFProtect

from database import get_db, close_db
from auth import auth_bp, login_required, permission_required # Importa login_required e permission_required para uso em app.py
from inventory import inventory_bp
from movements import movements_bp # Importa o novo Blueprint de Movimentações
from maintenance import maintenance_bp # Importa o novo Blueprint de Manutenção
from settings import settings_bp # Importa o novo Blueprint de Configurações

app = Flask(__name__)

app.register_blueprint(auth_bp)
app.register_blueprint(inventory_bp) # Registra o Blueprint de Inventário
app.register_blueprint(movements_bp) # Registra o Blueprint de Movimentações
app.register_blueprint(maintenance_bp) # Registra o Blueprint de Manutenção
app.register_blueprint(settings_bp) # Registra o Blueprint de Configurações
app.teardown_appcontext(close_db)

# Define o caminho absoluto para a pasta do projeto
if getattr(sys, 'frozen', False):
    basedir = os.path.dirname(sys.executable)
else:
    basedir = os.path.abspath(os.path.dirname(__file__))

# --- SISTEMA DE LOGS PARA SUPORTE TÉCNICO ---
log_file = os.path.join(basedir, 'sistema_erros.log')
# Cria um arquivo de log que chega no máximo a 1MB e guarda até 3 backups antigos
file_handler = RotatingFileHandler(log_file, maxBytes=1024 * 1024, backupCount=3)
file_handler.setFormatter(logging.Formatter('%(asctime)s - %(levelname)s - %(message)s [em %(pathname)s:%(lineno)d]'))
file_handler.setLevel(logging.INFO)
app.logger.addHandler(file_handler)
app.logger.setLevel(logging.INFO)
app.logger.info('--- INICIALIZANDO O SISTEMA ---')

# --- SEGURANÇA COMERCIAL: GERENCIAMENTO DE CHAVE SECRETA ---
secret_file = os.path.join(basedir, 'secret.key')
if os.path.exists(secret_file):
    with open(secret_file, 'rb') as f:
        app.secret_key = f.read()
else:
    random_key = os.urandom(24)
    with open(secret_file, 'wb') as f:
        f.write(random_key)
    app.secret_key = random_key

# --- CONFIGURAÇÃO DE SEGURANÇA COMERCIAL ---
csrf = CSRFProtect(app) 
app.config['SESSION_COOKIE_HTTPONLY'] = True
app.config['SESSION_COOKIE_SAMESITE'] = 'Lax'

# --- TRATAMENTO GLOBAL DE ERROS ---
@app.errorhandler(Exception)
def handle_exception(e):
    from werkzeug.exceptions import HTTPException
    # Se for um erro normal de navegação (como página ou imagem não encontrada - 404), deixa o Flask cuidar
    if isinstance(e, HTTPException):
        return e
    # Grava o erro completo (Traceback) no arquivo de log
    app.logger.error(f"Erro não tratado capturado:\n{traceback.format_exc()}")
    # Retorna uma mensagem amigável para o usuário em vez da tela branca do Flask
    return "Ocorreu um erro interno no sistema. Por favor, contate o suporte e envie o arquivo 'sistema_erros.log'.", 500

# --- SISTEMA DE LICENÇA E TRIAL ---
def get_license_status():
    mac_address = uuid.getnode()
    secret_salt = "PROPRIEDADE_INTELLECTUAL_DE_SEU_NOME_2024_ACERVO"
    expected_signature = hashlib.sha256(f"{mac_address}{secret_salt}".encode()).hexdigest()
    
    license_file = os.path.join(basedir, "licenca.key")
    
    if os.path.exists(license_file):
        try:
            with open(license_file, 'r') as f:
                stored_key = f.read().strip()
            if stored_key == expected_signature:
                return 'VALID', 0
        except (IOError, ValueError):
            pass 

    trial_file = os.path.join(basedir, '.sys_init')
    if not os.path.exists(trial_file):
        with open(trial_file, 'w') as f:
            f.write(str(datetime.now().timestamp()))
        return 'TRIAL', 7
    
    try:
        with open(trial_file, 'r') as f:
            start_timestamp = float(f.read().strip())
        start_date = datetime.fromtimestamp(start_timestamp)
        days_passed = (datetime.now() - start_date).days
        days_left = 7 - days_passed
        
        if days_left > 0:
            return 'TRIAL', days_left
        else:
            return 'EXPIRED', 0
    except (IOError, ValueError):
        return 'EXPIRED', 0

def init_db():
    with app.app_context():
        conn = get_db()
        conn.execute("PRAGMA foreign_keys = ON;")

        conn.execute("""
            CREATE TABLE IF NOT EXISTS notebooks(
                id TEXT PRIMARY KEY,
                numero_carrinho INTEGER UNIQUE,
                modelo TEXT,
                status TEXT NOT NULL DEFAULT 'Disponível',
                localizacao TEXT,
                observacoes TEXT,
                data_cadastro TEXT
            )
        """)

        conn.execute("""
            CREATE TABLE IF NOT EXISTS sessoes_uso(
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                turma TEXT,
                professor TEXT,
                programa TEXT,
                data_inicio TEXT,
                quantidade_notebooks INTEGER,
                observacoes TEXT
            )
        """)

        conn.execute("""
            CREATE TABLE IF NOT EXISTS problemas(
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                notebook_id TEXT,
                tipo_problema TEXT,
                descricao TEXT,
                data_registro TEXT,
                responsavel TEXT,
                status TEXT,
                FOREIGN KEY (notebook_id) REFERENCES notebooks (id) ON DELETE CASCADE
            )
        """)

        conn.execute("""
            CREATE TABLE IF NOT EXISTS historico(
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                id_etiqueta TEXT,
                acao TEXT,
                usuario_movimentacao TEXT,
                data TEXT,
                obs TEXT
            )
        """)
        
        conn.execute("""
            CREATE TABLE IF NOT EXISTS usuarios(
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT UNIQUE NOT NULL,
                password TEXT NOT NULL,
                perm_movimentacao INTEGER NOT NULL DEFAULT 0,
                perm_cadastro INTEGER NOT NULL DEFAULT 0,
                perm_config INTEGER NOT NULL DEFAULT 0
            )
        """)
        
        conn.execute("""
            CREATE TABLE IF NOT EXISTS agendamentos(
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                solicitante TEXT,
                data_uso TEXT,
                periodo TEXT,
                quantidade INTEGER,
                finalidade TEXT,
                itens_reservados TEXT,
                horario_retirada TEXT,
                horario_devolucao TEXT,
                status TEXT DEFAULT 'Agendado',
                data_criacao TEXT
            )
        """)

        def add_column_if_not_exists(table_name, column_name, column_definition):
            cursor = conn.cursor()
            cursor.execute(f"PRAGMA table_info('{table_name}')")
            columns = [info[1] for info in cursor.fetchall()]
            
            if column_name not in columns:
                try:
                    conn.execute(f"ALTER TABLE {table_name} ADD COLUMN {column_name} {column_definition}")
                    app.logger.info(f"MIGRAÇÃO: Adicionada coluna '{column_name}' à tabela '{table_name}'.")
                    return True
                except sqlite3.OperationalError as e:
                    if "duplicate column name" in str(e).lower():
                        pass
                    else:
                        raise e
            return False

        perms_to_add = {
            'perm_movimentacao': 'INTEGER NOT NULL DEFAULT 0',
            'perm_cadastro': 'INTEGER NOT NULL DEFAULT 0',
            'perm_config': 'INTEGER NOT NULL DEFAULT 0',
            'perm_kiosk': 'INTEGER NOT NULL DEFAULT 0'
        }
        migration_needed = any(add_column_if_not_exists('usuarios', perm, definition) for perm, definition in perms_to_add.items())

        cursor = conn.cursor()
        cursor.execute("PRAGMA table_info(usuarios)")
        user_columns = [info[1] for info in cursor.fetchall()]
        if migration_needed and 'role' in user_columns:
            conn.execute("UPDATE usuarios SET perm_movimentacao=1, perm_cadastro=1, perm_config=1 WHERE role = 'admin'")
            conn.execute("UPDATE usuarios SET perm_movimentacao=1, perm_cadastro=1, perm_config=0 WHERE role = 'operador'")

        migrations_notebooks = {
            'numero_carrinho': 'INTEGER',
            'tipo': "TEXT DEFAULT 'Notebook'",
            'localizacao': 'TEXT',
            'observacoes': 'TEXT',
            'data_cadastro': 'TEXT'
        }
        for col, definition in migrations_notebooks.items():
            add_column_if_not_exists('notebooks', col, definition)

        try:
            conn.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_notebooks_numero_carrinho ON notebooks(numero_carrinho)")
        except sqlite3.OperationalError:
            pass

        add_column_if_not_exists('agendamentos', 'itens_reservados', 'TEXT')
        add_column_if_not_exists('agendamentos', 'horario_retirada', 'TEXT')
        add_column_if_not_exists('agendamentos', 'horario_devolucao', 'TEXT')
        
        # --- CRIA O USUÁRIO ADMIN PADRÃO NA PRIMEIRA EXECUÇÃO ---
        cursor.execute("SELECT COUNT(*) FROM usuarios")
        if cursor.fetchone()[0] == 0:
            from werkzeug.security import generate_password_hash
            conn.execute("INSERT INTO usuarios (username, password, perm_movimentacao, perm_cadastro, perm_config, perm_kiosk) VALUES (?, ?, 1, 1, 1, 1)", ('admin', generate_password_hash('admin')))
            app.logger.info("Usuário padrão 'admin' criado com sucesso.")
            
        conn.commit()

@app.before_request
def check_license_access():
    if request.endpoint in ['ativacao', 'static', 'favicon']:
        return
        
    status, days = get_license_status()
    
    g.license_status = status
    g.days_left = days
    
    if status == 'EXPIRED':
        return redirect(url_for('ativacao'))

@app.route('/')
def dashboard():
    if 'user_id' not in session:
        return redirect(url_for('auth.login'))
    conn = get_db()
    total = conn.execute("SELECT COUNT(*) FROM notebooks WHERE status != 'Inativo'").fetchone()[0]
    disponiveis = conn.execute("SELECT COUNT(*) FROM notebooks WHERE status='Disponível'").fetchone()[0]
    manutencao = conn.execute("SELECT COUNT(*) FROM notebooks WHERE status='Em manutenção'").fetchone()[0]
    por_tipo = conn.execute("SELECT tipo, COUNT(*) as qtd FROM notebooks WHERE status != 'Inativo' GROUP BY tipo").fetchall()
    
    data_limite = (datetime.now() - timedelta(days=7)).strftime('%Y-%m-%d')
    
    movimentacoes = conn.execute("""
        SELECT strftime('%Y-%m-%d', data) as dia, acao, COUNT(*) as total 
        FROM historico 
        WHERE data >= ? AND acao IN ('Saída/Empréstimo', 'Devolução')
        GROUP BY dia, acao
        ORDER BY dia ASC
    """, (data_limite,)).fetchall()
    
    movimentacoes = [dict(row) for row in movimentacoes]

    em_uso_agora = conn.execute("""
        SELECT id, tipo, modelo, localizacao, 
               (SELECT data FROM historico WHERE id_etiqueta = notebooks.id AND acao = 'Saída/Empréstimo' ORDER BY data DESC LIMIT 1) as data_saida
        FROM notebooks
        WHERE status = 'Em uso'
    """).fetchall()

    lista_em_uso = []
    agora = datetime.now()
    for item in em_uso_agora:
        item_dict = dict(item)
        item_dict['alerta_atraso'] = False
        item_dict['tempo_decorrido'] = "Recente"
        
        if item['data_saida']:
            dt_saida = datetime.strptime(item['data_saida'], '%Y-%m-%d %H:%M:%S.%f')
            diff = agora - dt_saida
            horas_totais = diff.total_seconds() / 3600
            
            if horas_totais > 5:
                item_dict['alerta_atraso'] = True
            
            if horas_totais < 1:
                item_dict['tempo_decorrido'] = f"{int(diff.total_seconds() / 60)} min"
            else:
                item_dict['tempo_decorrido'] = f"{int(horas_totais)}h"
                
        lista_em_uso.append(item_dict)

    # CORRECAO: Conta baseado na lista real processada para evitar divergência
    em_uso = len(lista_em_uso)

    # Busca agendamentos de HOJE
    hoje_str = datetime.now().strftime('%Y-%m-%d')
    agendamentos_hoje = conn.execute("SELECT * FROM agendamentos WHERE data_uso = ? AND status = 'Agendado' ORDER BY horario_retirada ASC", (hoje_str,)).fetchall()

    # --- VISUALIZACAO DE ITENS (Cronograma) ---
    # CORRECAO: Busca TUDO que não está cancelado e filtra no Python para garantir que datas funcionem
    
    todos_agendamentos = conn.execute("SELECT * FROM agendamentos WHERE status != 'Cancelado' ORDER BY data_uso ASC, horario_retirada ASC").fetchall()
    
    raw_agendamentos = []
    for row in todos_agendamentos:
        # Filtra datas futuras ou iguais a hoje (comparação simples de string ISO YYYY-MM-DD funciona bem aqui)
        if row['data_uso'] >= hoje_str:
            raw_agendamentos.append(row)
        else:
            # Opcional: Mostra no console o que foi ignorado (passado)
            pass

    agenda_map = {}
    for row in raw_agendamentos:
        d = row['data_uso']
        if d not in agenda_map: agenda_map[d] = []
        
        horario = f"{row['horario_retirada'] or '?'}h"
        prof_nome = row['solicitante'].split()[0] if row['solicitante'] else '?'

        # Verifica se tem itens reservados e se não é uma string vazia ou 'None'
        tem_itens = row['itens_reservados'] and str(row['itens_reservados']).strip()
        
        if tem_itens:
            itens = [x.strip() for x in str(row['itens_reservados']).split(',') if x.strip()]
            for it in itens:
                agenda_map[d].append({'id': it, 'prof': prof_nome, 'hora': horario})
        else:
            # Fallback: Se não houver itens específicos, cria itens genéricos baseados na quantidade
            qtd = row['quantidade'] if row['quantidade'] else 1
            for i in range(qtd):
                agenda_map[d].append({'id': 'Item', 'prof': prof_nome, 'hora': horario})
            
    previsao_agenda = []
    dias_semana = ['Seg', 'Ter', 'Qua', 'Qui', 'Sex', 'Sáb', 'Dom']
    
    for d in sorted(agenda_map.keys())[:14]:
        try:
            dt_obj = datetime.strptime(d, '%Y-%m-%d')
            dia_sem = dias_semana[dt_obj.weekday()]
            data_fmt = dt_obj.strftime('%d/%m')
        except ValueError:
            data_fmt = d
            dia_sem = '-'

        previsao_agenda.append({
            'data': data_fmt, 
            'dia_sem': dia_sem, 
            'itens': agenda_map[d]
        })

    return render_template('dashboard.html', 
                           total=total, 
                           disponiveis=disponiveis, 
                           em_uso=em_uso, 
                           manutencao=manutencao, 
                           por_tipo=por_tipo, 
                           movimentacoes=movimentacoes, 
                           em_uso_agora=lista_em_uso, 
                           agendamentos_hoje=agendamentos_hoje, 
                           previsao_agenda=previsao_agenda)

@app.route('/favicon.ico')
def favicon():
    return "", 204

@app.route('/api/verificar_ativo/<string:asset_id>')
@login_required
def api_verificar_ativo(asset_id):
    conn = get_db()
    asset = conn.execute("SELECT id, status, modelo FROM notebooks WHERE id = ?", (asset_id.upper(),)).fetchone()
    if asset:
        return {"exists": True, "status": asset['status'], "modelo": asset['modelo']}
    return {"exists": False}

# --- API PARA O GRID DE AGENDAMENTO ---
@app.route('/api/disponibilidade')
@login_required
def api_disponibilidade():
    data_uso = request.args.get('data') # YYYY-MM-DD
    # Recebe horários solicitados (defaults para garantir funcionamento)
    req_inicio = request.args.get('hora_inicio', '07:00')
    req_fim = request.args.get('hora_fim', '12:30')
    
    if not data_uso:
        return {'items': []}

    try:
        conn = get_db()
        notebooks = conn.execute("SELECT id, numero_carrinho, status, modelo, tipo FROM notebooks WHERE status != 'Inativo' ORDER BY numero_carrinho, id").fetchall()
        # Busca todos agendamentos do dia
        agendamentos = conn.execute("SELECT itens_reservados, horario_retirada, horario_devolucao FROM agendamentos WHERE data_uso = ? AND status = 'Agendado'", (data_uso,)).fetchall()
        
        blocked_ids = []
        for ag in agendamentos:
            if ag['itens_reservados']:
                # Lógica de colisão de horário: (InicioA < FimB) e (FimA > InicioB)
                ag_inicio = ag['horario_retirada'] or '07:00'
                ag_fim = ag['horario_devolucao'] or '18:00' # Se não tiver devolução, assume dia todo
                
                # Se houver sobreposição de horário, bloqueia os itens
                if req_inicio < ag_fim and req_fim > ag_inicio:
                    blocked_ids.extend([x.strip() for x in str(ag['itens_reservados']).split(',') if x.strip()])
                
        resultado = []
        hoje_str = datetime.now().strftime('%Y-%m-%d')
        
        for nb in notebooks:
            status_visual = 'livre'
            if nb['id'] in blocked_ids:
                status_visual = 'reservado'
            elif nb['status'] == 'Em manutenção':
                status_visual = 'manutencao'
            
            # Itens 'Em uso' no dia atual não são bloqueados aqui. O bloqueio real é feito pela verificação de colisão de horário com outros agendamentos,
            # permitindo agendar para um horário futuro no mesmo dia.
            resultado.append({
                'id': nb['id'],
                'carrinho': nb['numero_carrinho'] if nb['numero_carrinho'] else '?',
                'modelo': nb['modelo'],
                'tipo': nb['tipo'],
                'status_visual': status_visual
            })
            
        return {'items': resultado}
    except Exception as e:
        app.logger.error(f"ERRO API AGENDAMENTO: {e}")
        return {'items': []}

@app.route('/api/verificar_agendamento_item/<string:item_id>')
@login_required
def api_verificar_agendamento_item(item_id):
    conn = get_db()
    hoje_str = datetime.now().strftime('%Y-%m-%d')
    hora_atual_str = datetime.now().strftime('%H:%M')

    # Query para encontrar agendamentos conflitantes para este item específico
    # Um conflito ocorre se a hora atual está entre a retirada e a devolução
    query = """
        SELECT solicitante FROM agendamentos
        WHERE data_uso = ? 
          AND status = 'Agendado'
          AND ? >= horario_retirada 
          AND ? < horario_devolucao
          AND (',' || itens_reservados || ',') LIKE ?
    """
    conflito = conn.execute(query, (hoje_str, hora_atual_str, hora_atual_str, f'%,{item_id},%')).fetchone()

    if conflito:
        return {"reservado": True, "responsavel": conflito['solicitante']}
    return {"reservado": False}

@app.route('/agendamento', methods=['GET', 'POST'])
@login_required
def agendamento():
    conn = get_db()
    if request.method == 'POST':
        itens = request.form.get('itens_selecionados', '')
        # Validação robusta: Cria lista removendo espaços vazios para garantir que existem IDs
        itens_validos = [x.strip() for x in itens.split(',') if x.strip()]
        
        if itens_validos:
            conn.execute("INSERT INTO agendamentos (solicitante, data_uso, periodo, quantidade, finalidade, itens_reservados, horario_retirada, horario_devolucao, data_criacao) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                         (request.form.get('solicitante').strip().upper(), request.form.get('data_uso'), 'Matutino', len(itens_validos), request.form.get('finalidade'), itens, request.form.get('horario_retirada'), request.form.get('horario_devolucao'), str(datetime.now())))
            conn.commit()
            flash('Agendamento realizado com sucesso!', 'success')
        else:
            flash('Erro: Selecione pelo menos um equipamento no mapa antes de confirmar.', 'error')
        if request.args.get('kiosk'):
            return redirect(url_for('agendamento', kiosk=1))
        return redirect(url_for('agendamento'))
            
    hoje = datetime.now().strftime('%Y-%m-%d')
    
    # Busca agendamentos brutos
    raw_agendamentos = conn.execute("SELECT * FROM agendamentos WHERE data_uso >= ? AND status != 'Cancelado' ORDER BY data_uso ASC, horario_retirada ASC", (hoje,)).fetchall()
    
    # Mapa de Modelos (ID -> Modelo) para consulta rápida
    all_notebooks = conn.execute("SELECT id, modelo FROM notebooks").fetchall()
    model_map = {nb['id']: nb['modelo'] for nb in all_notebooks}

    meus_agendamentos = []
    for row in raw_agendamentos:
        ag = dict(row)
        if ag['itens_reservados']:
            ids = [x.strip() for x in str(ag['itens_reservados']).split(',') if x.strip()]
            # Cria string: "NB01 (Chromebook), NB02 (Tablet)..."
            detalhes = []
            for i in ids:
                m = model_map.get(i, '')
                detalhes.append(f"{i} ({m})" if m else i)
            ag['itens_detalhados'] = ", ".join(detalhes)
        else:
            ag['itens_detalhados'] = f"{ag['quantidade']} itens (s/ detalhes)"
        meus_agendamentos.append(ag)

    return render_template('agendamento.html', agendamentos=meus_agendamentos, username=session.get('username'), hoje=hoje)


@app.route('/agendamento/cancelar/<int:id>')
@login_required
def cancelar_agendamento(id):
    conn = get_db()
    conn.execute("UPDATE agendamentos SET status = 'Cancelado' WHERE id = ?", (id,))
    conn.commit()
    flash('Agendamento cancelado e estoque liberado.', 'success')
    return redirect(url_for('dashboard'))

@app.route('/ativacao', methods=['GET', 'POST'])
def ativacao():
    if request.method == 'POST':
        key_input = request.form.get('license_key', '').strip()
        license_path = os.path.join(basedir, "licenca.key")
        
        # Tenta salvar e validar
        with open(license_path, 'w') as f:
            f.write(key_input)
            
        new_status, _ = get_license_status()
        if new_status == 'VALID':
            flash("Sistema ATIVADO com sucesso! Faça login.", "success")
            return redirect(url_for('auth.login'))
        else:
            if os.path.exists(license_path): os.remove(license_path)
            flash("Chave de licença inválida.", "error")

    machine_id = uuid.getnode()
    return render_template('ativacao.html', machine_id=machine_id)

# Nova Rota: Redireciona links curtos (sem /scan) para o histórico ou ação correta
@app.route('/notebook/<string:notebook_id>')
def redirect_notebook_root(notebook_id):
    # Redireciona para a visualização de histórico/detalhes
    return redirect(url_for('historico', notebook_id=notebook_id))

@app.route('/notebook/<string:notebook_id>/scan')
def scan_notebook(notebook_id):
    if 'user_id' not in session:
        flash('Por favor, faça login.', 'warning')
        return redirect(url_for('auth.login', next=request.url))
    return redirect(url_for('historico', notebook_id=notebook_id))

@app.route('/historico/<string:notebook_id>')
@login_required
def historico(notebook_id):
    conn = get_db()
    notebook = conn.execute("SELECT * FROM notebooks WHERE id = ?", (notebook_id,)).fetchone()
    if not notebook:
        flash('Notebook não encontrado!', 'error')
        return redirect(url_for('inventario'))
    problem_history = conn.execute("SELECT *, strftime('%d/%m/%Y %H:%M', data_registro) as data_formatada FROM problemas WHERE notebook_id = ? ORDER BY data_registro DESC", (notebook_id,)).fetchall()
    general_history = conn.execute("SELECT *, strftime('%d/%m/%Y %H:%M', data) as data_formatada FROM historico WHERE id_etiqueta = ? ORDER BY data DESC", (notebook_id,)).fetchall()
    return render_template('historico.html', notebook=notebook, problem_history=problem_history, general_history=general_history)

@app.route('/historico_geral')
@permission_required('perm_cadastro')
def historico_geral():
    conn = get_db()
    start_date = request.args.get('start_date')
    end_date = request.args.get('end_date')
    query = "SELECT strftime('%d/%m/%Y %H:%M', data) as data_formatada, id_etiqueta, acao, usuario_movimentacao as usuario, obs FROM historico"
    params = []
    conditions = []
    if start_date:
        conditions.append("data >= ?")
        params.append(f"{start_date} 00:00:00")
    if end_date:
        conditions.append("data <= ?")
        params.append(f"{end_date} 23:59:59")
    if conditions:
        query += " WHERE " + " AND ".join(conditions)
    query += " ORDER BY data DESC"
    history_records = conn.execute(query, params).fetchall()
    return render_template('historico_geral.html', history=history_records, start_date=start_date, end_date=end_date)

@app.route('/atalhos_acesso')
@permission_required('perm_config')
def atalhos_acesso():
    import socket
    import qrcode
    import io
    from PIL import Image, ImageDraw, ImageFont
    
    # --- CORREÇÃO: VOLTA A USAR O IP LOCAL DA REDE ---
    # Isso garante que celulares e outros dispositivos na mesma rede possam acessar os links.
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        # Conecta a um IP externo (Google) para forçar o sistema a revelar seu IP local real
        s.connect(("8.8.8.8", 80)) 
        IP = s.getsockname()[0]
        s.close()
    except: 
        # Fallback garantido: pega o IP pela URL que você está acessando no momento
        IP = request.host.split(':')[0]
        
    base_url = f"https://{IP}:8080"

    links = [
        ("REGISTRAR SAIDA", f"{base_url}{url_for('movements.registrar_sessao')}?kiosk=1"),
        ("REGISTRAR DEVOLUCAO", f"{base_url}{url_for('movements.registrar_devolucao')}?kiosk=1"),
        ("REPORTAR DEFEITO", f"{base_url}{url_for('maintenance.nova_manutencao')}?kiosk=1"),
        ("AGENDAMENTOS", f"{base_url}{url_for('agendamento')}?kiosk=1")
    ]
    
    # Cria uma folha A4 branca a 300dpi (2480 x 3508 pixels)
    img = Image.new('RGB', (2480, 3508), 'white')
    draw = ImageDraw.Draw(img)
    
    try:
        font_title = ImageFont.truetype(os.path.join(basedir, "arialbd.ttf"), 90)
        font_sub = ImageFont.truetype(os.path.join(basedir, "arialbd.ttf"), 60)
    except IOError:
        font_title = font_sub = ImageFont.load_default()

    draw.text((1240, 250), "QR CODES DE ACESSO RAPIDO", fill="black", font=font_title, anchor="mm")
    draw.text((1240, 350), "MODO AUTOATENDIMENTO (KIOSK)", fill="gray", font=font_sub, anchor="mm")
    
    posicoes = [(620, 1100), (1860, 1100), (620, 2400), (1860, 2400)]
    
    for i, (titulo, url) in enumerate(links):
        qr_img = qrcode.make(url, box_size=22, border=2).convert('RGB')
        w, h = qr_img.size
        x, y = posicoes[i]
        
        img.paste(qr_img, (x - w//2, y - h//2))
        draw.text((x, y - h//2 - 60), titulo, fill="black", font=font_title, anchor="mm")
        
    pdf_io = io.BytesIO()
    img.save(pdf_io, "PDF", resolution=300.0)
    pdf_io.seek(0)
    
    # Retorna o arquivo diretamente na tela (as_attachment=False fará abrir no navegador)
    return send_file(pdf_io, as_attachment=False, download_name='qrs_acesso.pdf', mimetype='application/pdf')

@app.route('/ajuda')
@login_required
def ajuda():
    return render_template('ajuda.html')

@app.route('/desligar_sistema', methods=['POST'])
@login_required
def desligar_sistema():
    import os
    import threading
    import time
    # Aguarda 1 segundo para a página carregar a mensagem e "mata" o processo do servidor
    threading.Thread(target=lambda: (time.sleep(1), os._exit(0)), daemon=True).start()
    return render_template_string("""<html><body style="background:#1e1e2d;color:white;text-align:center;font-family:sans-serif;padding-top:100px;"><h1>Sistema Encerrado!</h1><p>Você já pode fechar esta aba do navegador.</p></body></html>""")

if __name__ == '__main__':
    try:
        init_db()
        
        # HTTPS SETUP
        import warnings
        warnings.filterwarnings("ignore", category=DeprecationWarning)
        import OpenSSL
        from OpenSSL import crypto
        import socket
        try:
            s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            s.connect(("8.8.8.8", 80))
            meu_ip = s.getsockname()[0]
            s.close()
        except: meu_ip = "127.0.0.1"
            
        cert_file = os.path.join(basedir, 'cert_secure.pem')
        key_file = os.path.join(basedir, 'key_secure.pem')
        
        if not os.path.exists(cert_file) or not os.path.exists(key_file):
            k = crypto.PKey()
            k.generate_key(crypto.TYPE_RSA, 2048)
            cert = crypto.X509()
            cert.get_subject().C = "BR"
            cert.get_subject().CN = "Sistema Ativos Local"
            cert.set_serial_number(1000)
            cert.gmtime_adj_notBefore(0)
            cert.gmtime_adj_notAfter(365*24*60*60)
            cert.set_issuer(cert.get_subject())
            cert.set_pubkey(k)
            san_list = [f"IP:{meu_ip}", "IP:127.0.0.1", "DNS:localhost"]
            cert.add_extensions([crypto.X509Extension(b"subjectAltName", False, ", ".join(san_list).encode())])
            cert.sign(k, 'sha256')
            
            with open(cert_file, "wt") as f: f.write(crypto.dump_certificate(crypto.FILETYPE_PEM, cert).decode("utf-8"))
            with open(key_file, "wt") as f: f.write(crypto.dump_privatekey(crypto.FILETYPE_PEM, k).decode("utf-8"))
            
        # NOVIDADE: Abre o navegador automaticamente
        import threading
        import webbrowser
        import time
        def open_browser():
            time.sleep(2)
            webbrowser.open("https://127.0.0.1:8080")
        threading.Thread(target=open_browser, daemon=True).start()
        
        print("\n" + "="*50)
        print(" SISTEMA INICIADO COM SUCESSO!")
        print(" O navegador abrira automaticamente em instantes.")
        print("="*50 + "\n")
        
        app.run(debug=False, use_reloader=False, threaded=True, host='0.0.0.0', port=8080, ssl_context=(cert_file, key_file))
    except ImportError as e:
        print(f"\n[ERRO DE BIBLIOTECA] Faltou instalar: {e}")
        input("Pressione ENTER para fechar...")
    except Exception as e:
        import traceback
        print(f"\n[ERRO FATAL] Ocorreu um problema ao ligar:\n{traceback.format_exc()}")
        input("Pressione ENTER para fechar...")
