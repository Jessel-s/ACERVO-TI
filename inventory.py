from flask import Blueprint, render_template, request, redirect, url_for, flash, session, send_file
import sqlite3
from datetime import datetime
import base64
import qrcode
from PIL import Image, ImageDraw, ImageFont
import io
import socket
import os
import sys
import pandas as pd

from database import get_db
from auth import login_required, permission_required

inventory_bp = Blueprint('inventory', __name__)

if getattr(sys, 'frozen', False):
    basedir = os.path.dirname(sys.executable)
else:
    basedir = os.path.abspath(os.path.dirname(__file__))

def _create_qr_label_image(notebook_id, size='d110'):
    conn = get_db()
    notebook = conn.execute("SELECT tipo FROM notebooks WHERE id = ?", (notebook_id,)).fetchone()
    titulo_etiqueta = notebook['tipo'].upper() if notebook and notebook['tipo'] else notebook_id

    # Presets para diferentes tamanhos de etiqueta
    presets = {
        'd110':   {'qr_box': 4, 'font_id': 50, 'font_titulo': 16, 'padding': 4, 'orientation': 'vertical'},
        '50x30':  {'qr_box': 5, 'font_id': 28, 'font_titulo': 20, 'padding': 10, 'orientation': 'vertical'},
        '30x20':  {'qr_box': 3, 'font_id': 22, 'font_titulo': 14, 'padding': 5, 'orientation': 'vertical'}
    }
    config = presets.get(size, presets['d110'])

    qr_box_size = config['qr_box']
    font_size_id = config['font_id']
    font_size_titulo = config['font_titulo']
    padding = config['padding']
    orientation = config['orientation']

    # --- MUDANÇA CRÍTICA: USA O IP NUMÉRICO DA REDE ---
    # Celulares não resolvem nomes Windows nativamente via Wi-Fi. O IP resolve isso.
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))
        meu_ip = s.getsockname()[0]
        s.close()
    except: 
        meu_ip = "127.0.0.1"
        
    qr_data = f"https://{meu_ip}:8080/notebook/{notebook_id}"
    qr_img = qrcode.make(qr_data, box_size=qr_box_size, border=1).convert('RGB')
    qr_width, qr_height = qr_img.size

    try:
        font_id = ImageFont.truetype(os.path.join(basedir, "arialbd.ttf"), font_size_id)
        font_titulo = ImageFont.truetype(os.path.join(basedir, "arialbd.ttf"), font_size_titulo)
    except IOError:
        font_id = ImageFont.load_default()
        font_titulo = ImageFont.load_default()

    bbox_titulo = font_titulo.getbbox(titulo_etiqueta)
    w_titulo, h_titulo = bbox_titulo[2] - bbox_titulo[0], bbox_titulo[3] - bbox_titulo[1]
    
    bbox_id = font_id.getbbox(notebook_id)
    w_id, h_id = bbox_id[2] - bbox_id[0], bbox_id[3] - bbox_id[1]

    if orientation == 'vertical':
        titulo_img = Image.new('RGB', (w_titulo + 2, h_titulo + 2), 'white')
        titulo_draw = ImageDraw.Draw(titulo_img)
        titulo_draw.text(((w_titulo + 2) / 2, (h_titulo + 2) / 2), titulo_etiqueta, font=font_titulo, fill="black", anchor="mm")
        rotated_titulo_img = titulo_img.rotate(90, expand=True)
        rw_titulo, rh_titulo = rotated_titulo_img.size

        id_img = Image.new('RGB', (w_id + 10, h_id + 10), 'white')
        id_draw = ImageDraw.Draw(id_img)
        id_draw.text(((w_id + 10) / 2, (h_id + 10) / 2), notebook_id, font=font_id, fill="black", anchor="mm")
        rotated_id_img = id_img.rotate(90, expand=True)
        rw_id, rh_id = rotated_id_img.size

        canvas_height = max(rh_titulo, qr_height, rh_id) + (padding * 2)
        canvas_width = rw_titulo + qr_width + rw_id + (padding * 4)

        final_img = Image.new('RGB', (canvas_width, canvas_height), 'white')

        x_titulo = padding
        y_titulo = (canvas_height - rh_titulo) // 2
        final_img.paste(rotated_titulo_img, (x_titulo, y_titulo))

        x_qr = rw_titulo + (padding * 2)
        y_qr = (canvas_height - qr_height) // 2
        final_img.paste(qr_img, (x_qr, y_qr))

        x_id = x_qr + qr_width + padding
        y_id = (canvas_height - rh_id) // 2
        final_img.paste(rotated_id_img, (x_id, y_id))
    else: # Horizontal
        canvas_width = qr_width + max(w_titulo, w_id) + (padding * 3)
        canvas_height = max(qr_height, h_titulo + h_id + padding) + (padding * 2)
        final_img = Image.new('RGB', (canvas_width, canvas_height), 'white')
        draw = ImageDraw.Draw(final_img)

        # QR Code à esquerda
        y_qr = (canvas_height - qr_height) // 2
        final_img.paste(qr_img, (padding, y_qr))

        # Textos à direita (Empilhados)
        x_text = qr_width + (padding * 2)
        y_text_start = (canvas_height - (h_titulo + h_id + padding)) // 2
        draw.text((x_text, y_text_start), titulo_etiqueta, font=font_titulo, fill="black")
        draw.text((x_text, y_text_start + h_titulo + padding), notebook_id, font=font_id, fill="black")
    
    return final_img

@inventory_bp.route('/inventario')
@login_required
def inventario():
    conn = get_db()
    
    # Captura os filtros digitados pelo usuário
    patrimonio_filtro = request.args.get('patrimonio', '').strip().upper()
    status_filtro = request.args.get('status', '').strip()
    
    query = "SELECT * FROM notebooks WHERE 1=1"
    params = []
    
    if patrimonio_filtro:
        query += " AND id LIKE ?"
        params.append(f"%{patrimonio_filtro}%")
        
    if status_filtro:
        query += " AND status = ?"
        params.append(status_filtro)
        
    query += " ORDER BY id"
    
    notebooks = conn.execute(query, params).fetchall()
    return render_template('inventario.html', notebooks=notebooks, filtro_patrimonio=patrimonio_filtro, filtro_status=status_filtro)

@inventory_bp.route('/cadastro', methods=('GET', 'POST'))
@permission_required('perm_cadastro')
def cadastro():
    conn = get_db()
    if request.method == 'POST':
        idn_raw = request.form['id'].strip()
        if not idn_raw.isdigit():
            flash('Erro: O Patrimônio deve conter apenas números!', 'error')
            return redirect(url_for('inventory.cadastro'))
            
        idn = idn_raw.zfill(5)
        tipo = request.form.get('tipo', 'EQUIPAMENTO').strip().upper()
        numero_carrinho = request.form.get('numero_carrinho', '').strip()
        numero_carrinho = int(numero_carrinho) if numero_carrinho.isdigit() else None
        modelo = request.form['modelo'].strip().upper()
        localizacao = request.form.get('localizacao', '').strip().upper()
        observacoes = request.form.get('observacoes', '').strip().upper()
        data_cadastro = str(datetime.now())
        
        try:
            conn.execute(
                "INSERT INTO notebooks (id, tipo, numero_carrinho, modelo, status, localizacao, observacoes, data_cadastro) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (idn, tipo, numero_carrinho, modelo, 'Disponível', localizacao, observacoes, data_cadastro)
            )
            obs = f"{tipo} ID '{idn}' (Nº {numero_carrinho}) cadastrado."
            conn.execute("INSERT INTO historico (id_etiqueta, acao, usuario_movimentacao, data, obs) VALUES (?, ?, ?, ?, ?)",
                         (idn, 'Cadastro', session.get('username', 'Sistema'), data_cadastro, obs))
            conn.commit()
            flash('Notebook cadastrado com sucesso!', 'success')
        except sqlite3.IntegrityError as e:
            erro_msg = str(e)
            if 'notebooks.id' in erro_msg:
                flash(f'Erro: O Patrimônio/ID "{idn}" já está cadastrado!', 'error')
            elif 'notebooks.numero_carrinho' in erro_msg:
                flash(f'Erro: O Número "{numero_carrinho}" já pertence a outro equipamento! Este número deve ser único (Ex: posição 1, 2, 3...).', 'error')
            else:
                flash('Erro ao cadastrar: Dados duplicados ou inválidos.', 'error')
            
    atual_max = conn.execute("SELECT MAX(numero_carrinho) FROM notebooks").fetchone()[0]
    sugestao_controle = (atual_max + 1) if atual_max else 1

    return render_template('cadastro.html', sugestao_controle=sugestao_controle)

@inventory_bp.route('/editar/<string:notebook_id>', methods=('GET', 'POST'))
@permission_required('perm_cadastro')
def editar(notebook_id):
    conn = get_db()
    notebook = conn.execute("SELECT * FROM notebooks WHERE id = ?", (notebook_id,)).fetchone()

    if not notebook:
        flash('Notebook não encontrado!', 'error')
        return redirect(url_for('inventory.inventario'))

    if request.method == 'POST':
        novo_numero_carrinho = request.form.get('numero_carrinho', '').strip()
        novo_numero_carrinho = int(novo_numero_carrinho) if novo_numero_carrinho.isdigit() else None
        novo_tipo = request.form.get('tipo', 'EQUIPAMENTO').strip().upper()
        novo_modelo = request.form['modelo'].strip().upper()
        nova_localizacao = request.form.get('localizacao', '').strip().upper()
        novas_observacoes = request.form.get('observacoes', '').strip().upper()

        try:
            conn.execute("""
                UPDATE notebooks 
                SET numero_carrinho = ?, tipo = ?, modelo = ?, localizacao = ?, observacoes = ?
                WHERE id = ?
            """, (novo_numero_carrinho, novo_tipo, novo_modelo, nova_localizacao, novas_observacoes, notebook_id))
        except sqlite3.IntegrityError:
            flash(f'Erro de integridade no banco de dados.', 'error')
            return redirect(url_for('inventory.editar', notebook_id=notebook_id))

        obs = f"Informações do notebook ID '{notebook_id}' atualizadas."
        conn.execute("INSERT INTO historico (id_etiqueta, acao, usuario_movimentacao, data, obs) VALUES (?, ?, ?, ?, ?)",
                     (notebook_id, 'Edição', session.get('username', 'Sistema'), str(datetime.now()), obs))
        conn.commit()
        flash('Notebook atualizado com sucesso!', 'success')
        return redirect(url_for('inventory.inventario'))

    return render_template('editar.html', notebook=notebook)

@inventory_bp.route('/remover/<string:notebook_id>', methods=['POST'])
@permission_required('perm_cadastro')
def remover(notebook_id):
    conn = get_db()
    notebook = conn.execute("SELECT * FROM notebooks WHERE id = ?", (notebook_id,)).fetchone()

    if notebook:
        conn.execute("DELETE FROM notebooks WHERE id = ?", (notebook_id,))
        conn.commit()
        flash(f'Notebook {notebook_id} e todo o seu histórico foram removidos permanentemente!', 'success')
    else:
        flash('Erro: O notebook não foi encontrado.', 'error')
    return redirect(url_for('inventory.inventario'))

@inventory_bp.route('/gerar_qr', methods=['POST'])
@permission_required('perm_cadastro')
def gerar_qr():
    selected_ids = request.form.getlist('selected_ids')
    label_size = request.form.get('label_size', 'd110')
    qr_codes_data = []
    for notebook_id in selected_ids:
        final_img = _create_qr_label_image(notebook_id, label_size)
        buffered = io.BytesIO()
        final_img.save(buffered, format="PNG")
        img_str = base64.b64encode(buffered.getvalue()).decode('utf-8')
        qr_codes_data.append({'id': notebook_id, 'image': f"data:image/png;base64,{img_str}"})
    return render_template('gerar_qr.html', qr_codes=qr_codes_data, label_size=label_size)

@inventory_bp.route('/download_qr/<string:notebook_id>')
@permission_required('perm_cadastro')
def download_qr(notebook_id):
    label_size = request.args.get('label_size', 'd110')
    final_img = _create_qr_label_image(notebook_id, label_size)
    img_io = io.BytesIO()
    final_img.save(img_io, 'PNG')
    img_io.seek(0)
    return send_file(img_io, as_attachment=True, download_name=f'qrcode_{notebook_id}.png', mimetype='image/png')

@inventory_bp.route('/importar', methods=('GET', 'POST'))
@permission_required('perm_cadastro')
def importar():
    conn = get_db()
    if request.method == 'POST':
        if 'file' not in request.files:
            flash('Nenhum arquivo enviado.', 'error')
            return redirect(url_for('inventory.importar'))
        
        file = request.files['file']
        if file.filename == '':
            flash('Nenhum arquivo selecionado.', 'error')
            return redirect(url_for('inventory.importar'))
            
        if not file.filename.endswith(('.xlsx', '.xls')):
            flash('Por favor, envie um arquivo Excel (.xlsx ou .xls).', 'error')
            return redirect(url_for('inventory.importar'))
            
        try:
            df = pd.read_excel(file)
            df.columns = [str(c).strip().upper() for c in df.columns]
            
            if 'ID_PATRIMONIO' not in df.columns or 'MODELO' not in df.columns:
                flash('ERRO: O Excel deve conter no mínimo as colunas "ID_PATRIMONIO" e "MODELO". Baixe a planilha de exemplo.', 'error')
                return redirect(url_for('inventory.importar'))
            
            # Força a coluna para numérico (ignora textos como 'EQ-01') e remove os vazios
            df['ID_PATRIMONIO'] = pd.to_numeric(df['ID_PATRIMONIO'], errors='coerce')
            df = df.dropna(subset=['ID_PATRIMONIO'])
            
            if df.empty:
                flash('A planilha está vazia ou os IDs não são números válidos.', 'error')
                return redirect(url_for('inventory.importar'))
            
            # Remove duplicados DENTRO da própria planilha de Excel antes de tentar salvar
            df = df.drop_duplicates(subset=['ID_PATRIMONIO'])
            
            # Formata para inteiro e preenche com zeros (Ex: 1 -> '00001')
            df['ID_PATRIMONIO'] = df['ID_PATRIMONIO'].astype(int).astype(str).str.zfill(5)
            ids_planilha = df['ID_PATRIMONIO'].tolist()
            
            placeholders = ','.join('?' for _ in ids_planilha)
            query_check = f"SELECT id FROM notebooks WHERE id IN ({placeholders})"
            existentes = [row['id'] for row in conn.execute(query_check, ids_planilha).fetchall()]
            
            if existentes:
                flash(f'BLOQUEIO: Os seguintes equipamentos já existem no sistema: {", ".join(existentes)}. Remova-os da planilha ou continue a numeração a partir de novos IDs.', 'error')
                return redirect(url_for('inventory.importar'))
            
            data_cadastro = str(datetime.now())
            usuario = session.get('username', 'Sistema')
            
            cadastrados = 0
            
            # Calcula o máximo de posições 1 ÚNICA vez antes de iniciar as inserções
            atual_max = conn.execute("SELECT MAX(numero_carrinho) FROM notebooks").fetchone()[0]
            prox_carrinho = (atual_max + 1) if atual_max else 1
            
            for index, row in df.iterrows():
                idn = str(row['ID_PATRIMONIO']).strip().upper()
                if pd.isna(row['ID_PATRIMONIO']) or not idn or idn == 'NAN': continue
                    
                tipo = str(row.get('TIPO', 'EQUIPAMENTO')).strip().upper() if pd.notna(row.get('TIPO')) else 'EQUIPAMENTO'
                modelo = str(row.get('MODELO', '')).strip().upper() if pd.notna(row.get('MODELO')) else 'NÃO INFORMADO'
                localizacao = str(row.get('LOCALIZACAO', '')).strip().upper() if pd.notna(row.get('LOCALIZACAO')) else ''
                observacoes = str(row.get('OBSERVACOES', '')).strip().upper() if pd.notna(row.get('OBSERVACOES')) else ''
                
                conn.execute("INSERT INTO notebooks (id, tipo, numero_carrinho, modelo, status, localizacao, observacoes, data_cadastro) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                             (idn, tipo, prox_carrinho, modelo, 'Disponível', localizacao, observacoes, data_cadastro))
                
                obs = f"Importação em lote (Excel). {tipo} adicionado."
                conn.execute("INSERT INTO historico (id_etiqueta, acao, usuario_movimentacao, data, obs) VALUES (?, ?, ?, ?, ?)", (idn, 'Cadastro', usuario, data_cadastro, obs))
                cadastrados += 1
                prox_carrinho += 1
            
            conn.commit()
            flash(f'Importação concluída com Sucesso! {cadastrados} equipamentos adicionados ao sistema.', 'success')
            return redirect(url_for('inventory.inventario'))
            
        except Exception as e:
            flash(f'Erro ao processar o arquivo Excel: Verifique os dados e tente novamente. (Erro técnico: {str(e)})', 'error')
            return redirect(url_for('inventory.importar'))
            
    return render_template('importar.html')

@inventory_bp.route('/download_template_excel')
@permission_required('perm_cadastro')
def download_template_excel():
    output = io.BytesIO()
    df = pd.DataFrame(columns=['ID_PATRIMONIO', 'TIPO', 'MODELO', 'LOCALIZACAO', 'OBSERVACOES'])
    df.loc[0] = ['00001', 'NOTEBOOK', 'DELL INSPIRON', 'ESTOQUE PRINCIPAL', 'COMPRA LOTE 2024']
    df.loc[1] = ['00002', 'TABLET', 'SAMSUNG GALAXY S6', 'ESTOQUE PRINCIPAL', '']
    with pd.ExcelWriter(output, engine='openpyxl') as writer:
        df.to_excel(writer, index=False, sheet_name='Template_Importacao')
    output.seek(0)
    return send_file(output, as_attachment=True, download_name='modelo_importacao.xlsx', mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')
