from flask import Blueprint, render_template, request, redirect, url_for, flash, session
from datetime import datetime, timedelta

from database import get_db
from auth import login_required, permission_required

movements_bp = Blueprint('movements', __name__)

def get_periodo_atual():
    hora = datetime.now().hour
    if hora < 12: return 'Matutino'
    elif hora < 18: return 'Vespertino'
    else: return 'Noturno'

@movements_bp.route('/sessoes')
@login_required
def sessoes():
    conn = get_db()
    query = """
        SELECT s.*, strftime('%d/%m/%Y %H:%M', s.data_inicio) as data_formatada,
               GROUP_CONCAT(h.id_etiqueta, ', ') as lista_itens
        FROM sessoes_uso s
        LEFT JOIN historico h ON s.data_inicio = h.data AND h.acao = 'Saída/Empréstimo'
        GROUP BY s.id
        ORDER BY s.data_inicio DESC
    """
    sessoes_lista = conn.execute(query).fetchall()
    return render_template('sessoes.html', sessoes=sessoes_lista)

@movements_bp.route('/sessoes/registrar', methods=('GET', 'POST'))
@permission_required('perm_movimentacao')
def registrar_sessao():
    conn = get_db()
    agendamento_id = request.args.get('agendamento_id')
    
    preenchimento = {'turma': '', 'professor': '', 'lista_ids': ''}

    if agendamento_id and request.method == 'GET':
        agendamento = conn.execute("SELECT * FROM agendamentos WHERE id = ?", (agendamento_id,)).fetchone()
        if agendamento:
            preenchimento['turma'] = agendamento['finalidade']
            preenchimento['professor'] = agendamento['solicitante']
            preenchimento['lista_ids'] = agendamento['itens_reservados']

    if request.method == 'POST':
        preenchimento['turma'] = request.form.get('turma', '').strip()
        preenchimento['professor'] = request.form.get('professor', '').strip()
        preenchimento['lista_ids'] = request.form.get('lista_ids', '')
        
        turma = preenchimento['turma']
        professor = preenchimento['professor']
        lista_ids_str = preenchimento['lista_ids']
        
        programa = request.form.get('programa', 'Aula normal')
        observacoes = request.form.get('observacoes', '')
        data_inicio = str(datetime.now())

        if not lista_ids_str:
            flash('Nenhum equipamento foi selecionado.', 'error')
            return render_template('registrar_sessao.html', preenchimento=preenchimento)

        ids_list = [id.strip() for id in lista_ids_str.split(',') if id.strip()]
        ids_list = list(set(ids_list))
        
        if not ids_list:
            flash('Nenhum equipamento válido foi identificado na leitura.', 'error')
            return render_template('registrar_sessao.html', preenchimento=preenchimento)
            
        quantidade = len(ids_list)
        
        limit_date = (datetime.now() - timedelta(hours=24)).strftime('%Y-%m-%d %H:%M:%S')
        query_antecedentes = """
            SELECT s.turma, strftime('%d/%m %H:%M', s.data_inicio) as data_fmt
            FROM sessoes_uso s
            JOIN historico h ON s.data_inicio = h.data
            JOIN notebooks n ON h.id_etiqueta = n.id
            WHERE s.professor = ?
              AND s.data_inicio < ?
              AND n.status = 'Em uso'
              AND h.acao = 'Saída/Empréstimo'
              AND h.data = (SELECT MAX(data) FROM historico h2 WHERE h2.id_etiqueta = n.id AND h2.acao = 'Saída/Empréstimo')
            LIMIT 1
        """
        pendencia = conn.execute(query_antecedentes, (professor, limit_date)).fetchone()
        
        if pendencia:
            ignorar_bloqueio = request.form.get('ignorar_bloqueio') == '1'
            is_admin = session.get('perm_config', 0) == 1

            if is_admin and ignorar_bloqueio:
                flash(f"ALERTA ADMIN: Saída forçada para '{professor}'.", 'warning')
            else:
                flash(f"BLOQUEIO: Professor(a) '{professor}' possui pendências.", 'error')
                return render_template('registrar_sessao.html', preenchimento=preenchimento)
        
        placeholders = ','.join('?' for _ in ids_list)
        query_status = f"SELECT id, status FROM notebooks WHERE id IN ({placeholders})"
        itens_banco = conn.execute(query_status, ids_list).fetchall()
        itens_encontrados = {item['id']: item['status'] for item in itens_banco}
        
        nao_cadastrados = [x for x in ids_list if x not in itens_encontrados]
        if nao_cadastrados:
            flash(f'BLOQUEIO: Itens não cadastrados: {", ".join(nao_cadastrados)}', 'error')
            return render_template('registrar_sessao.html', preenchimento=preenchimento)
            
        em_manutencao = [id_chk for id_chk, status in itens_encontrados.items() if status == 'Em manutenção']
        if em_manutencao:
            flash(f'BLOQUEIO: Itens em manutenção: {", ".join(em_manutencao)}', 'error')
            return render_template('registrar_sessao.html', preenchimento=preenchimento)
        
        ja_em_uso = [id_chk for id_chk, status in itens_encontrados.items() if status == 'Em uso']
        if ja_em_uso:
            flash(f'BLOQUEIO: Equipamentos já estão em uso por outra pessoa: {", ".join(ja_em_uso)}', 'error')
            return render_template('registrar_sessao.html', preenchimento=preenchimento)
        
        hoje = datetime.now().strftime('%Y-%m-%d')
        periodo_atual = get_periodo_atual()
        
        agendamento_pendente = conn.execute("SELECT id FROM agendamentos WHERE solicitante = ? AND data_uso = ? AND periodo = ? AND status = 'Agendado'", (professor, hoje, periodo_atual)).fetchone()
        
        if agendamento_pendente:
            conn.execute("UPDATE agendamentos SET status = 'Realizado' WHERE id = ?", (agendamento_pendente['id'],))
            flash(f"Agendamento de '{professor}' baixado automaticamente.", 'success')

        conn.execute(
            "INSERT INTO sessoes_uso (turma, professor, programa, quantidade_notebooks, observacoes, data_inicio) VALUES (?, ?, ?, ?, ?, ?)",
            (turma, professor, programa, quantidade, observacoes, data_inicio)
        )
        
        for notebook_id in ids_list:
            conn.execute("UPDATE notebooks SET status = 'Em uso', localizacao = ? WHERE id = ?", (turma, notebook_id))
            obs_hist = f"Saída para {turma} (Resp: {professor})"
            conn.execute("INSERT INTO historico (id_etiqueta, acao, usuario_movimentacao, data, obs) VALUES (?, ?, ?, ?, ?)",
                         (notebook_id, 'Saída/Empréstimo', session.get('username', 'Sistema'), data_inicio, obs_hist))

        conn.commit()
        flash(f'Saída registrada! {quantidade} equipamentos.', 'success')
        if request.args.get('kiosk'):
            return redirect(url_for('movements.registrar_sessao', kiosk=1))
        return redirect(url_for('dashboard'))
    
    return render_template('registrar_sessao.html', preenchimento=preenchimento)

@movements_bp.route('/sessoes/devolucao', methods=('GET', 'POST'))
@permission_required('perm_movimentacao')
def registrar_devolucao():
    if request.method == 'POST':
        lista_ids_str = request.form.get('lista_ids', '')
        observacoes = request.form.get('observacoes', '')
        data_devolucao = str(datetime.now())

        if not lista_ids_str:
            flash('Nenhum equipamento escaneado.', 'error')
            return redirect(url_for('movements.registrar_devolucao'))

        ids_list = list(set([id.strip() for id in lista_ids_str.split(',') if id.strip()]))
        quantidade = len(ids_list)
        conn = get_db()
        
        placeholders = ','.join('?' for _ in ids_list)
        query_check = f"SELECT id, status FROM notebooks WHERE id IN ({placeholders})"
        itens_banco = conn.execute(query_check, ids_list).fetchall()
        itens_encontrados = {item['id']: item['status'] for item in itens_banco}
        
        nao_cadastrados = [x for x in ids_list if x not in itens_encontrados]
        if nao_cadastrados:
            flash(f'Itens não cadastrados: {", ".join(nao_cadastrados)}', 'error')
            return redirect(url_for('movements.registrar_devolucao'))
            
        ja_disponivel = [id_chk for id_chk, status in itens_encontrados.items() if status == 'Disponível']
        if ja_disponivel:
            flash(f'ATENÇÃO: Os equipamentos a seguir já estão disponíveis no estoque: {", ".join(ja_disponivel)}', 'warning')
            return redirect(url_for('movements.registrar_devolucao'))
            
        for notebook_id in ids_list:
            conn.execute("UPDATE notebooks SET status = 'Disponível' WHERE id = ?", (notebook_id,))
            obs_hist = f"Devolução registrada. {observacoes}"
            conn.execute("INSERT INTO historico (id_etiqueta, acao, usuario_movimentacao, data, obs) VALUES (?, ?, ?, ?, ?)",
                         (notebook_id, 'Devolução', session.get('username', 'Sistema'), data_devolucao, obs_hist))

        conn.commit()
        flash(f'Devolução de {quantidade} itens realizada!', 'success')
        if request.args.get('kiosk'):
            return redirect(url_for('movements.registrar_devolucao', kiosk=1))
        return redirect(url_for('dashboard'))
        
    return render_template('registrar_devolucao.html')

@movements_bp.route('/historico/devolucoes')
@login_required
def historico_devolucoes():
    conn = get_db()
    devolucoes = conn.execute("""
        SELECT h.*, strftime('%d/%m/%Y %H:%M', h.data) as data_formatada, 
               n.modelo, n.tipo
        FROM historico h
        LEFT JOIN notebooks n ON h.id_etiqueta = n.id
        WHERE h.acao = 'Devolução'
        ORDER BY h.data DESC
    """).fetchall()
    return render_template('historico_devolucoes.html', devolucoes=devolucoes)