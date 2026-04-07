from flask import Blueprint, render_template, request, redirect, url_for, flash, session
from datetime import datetime

from database import get_db
from auth import login_required, permission_required

maintenance_bp = Blueprint('maintenance', __name__)

@maintenance_bp.route('/problemas')
@login_required
def problemas():
    conn = get_db()
    lista_problemas = conn.execute("""
        SELECT p.*, n.numero_carrinho, strftime('%d/%m/%Y %H:%M', p.data_registro) as data_formatada
        FROM problemas p
        LEFT JOIN notebooks n ON p.notebook_id = n.id
        ORDER BY p.data_registro DESC
    """).fetchall()
    return render_template('problemas.html', problemas=lista_problemas)

@maintenance_bp.route('/manutencao/novo')
@permission_required('perm_movimentacao')
def nova_manutencao():
    return render_template('buscar_manutencao.html')

@maintenance_bp.route('/notebook/<string:notebook_id>/reportar_problema', methods=('GET', 'POST'))
@permission_required('perm_movimentacao')
def reportar_problema(notebook_id):
    conn = get_db()
    notebook = conn.execute("SELECT * FROM notebooks WHERE id = ?", (notebook_id,)).fetchone()
    if not notebook:
        flash('Notebook não encontrado!', 'error')
        return redirect(url_for('inventory.inventario'))

    if request.method == 'POST':
        tipo_problema = request.form['tipo_problema'].strip().upper()
        descricao = request.form['descricao'].strip().upper()
        responsavel = session.get('username', 'Sistema')
        data_registro = str(datetime.now())

        conn.execute(
            "INSERT INTO problemas (notebook_id, tipo_problema, descricao, data_registro, responsavel, status) VALUES (?, ?, ?, ?, ?, ?)",
            (notebook_id, tipo_problema, descricao, data_registro, responsavel, 'Aberto')
        )
        conn.execute("UPDATE notebooks SET status = 'Em manutenção' WHERE id = ?", (notebook_id,))
        conn.commit()
        flash('Problema reportado com sucesso!', 'success')
        if request.args.get('kiosk'):
            return redirect(url_for('maintenance.nova_manutencao', kiosk=1))
        return redirect(url_for('historico', notebook_id=notebook_id))

    return render_template('reportar_problema.html', notebook=notebook)

@maintenance_bp.route('/problemas/<int:problema_id>/resolver', methods=['POST'])
@permission_required('perm_cadastro')
def resolver_problema(problema_id):
    conn = get_db()
    problema = conn.execute("SELECT * FROM problemas WHERE id = ?", (problema_id,)).fetchone()
    if not problema:
        flash('Problema não encontrado!', 'error')
        return redirect(url_for('maintenance.problemas'))

    conn.execute("UPDATE problemas SET status = 'Resolvido' WHERE id = ?", (problema_id,))
    conn.execute("UPDATE notebooks SET status = 'Disponível' WHERE id = ?", (problema['notebook_id'],))
    obs = f"Problema ID {problema_id} resolvido."
    conn.execute("INSERT INTO historico (id_etiqueta, acao, usuario_movimentacao, data, obs) VALUES (?, ?, ?, ?, ?)",
                 (problema['notebook_id'], 'Manutenção Concluída', session.get('username', 'Sistema'), str(datetime.now()), obs))
    conn.commit()
    flash('Problema resolvido.', 'success')
    return redirect(url_for('maintenance.problemas'))