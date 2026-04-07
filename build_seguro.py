import os
import subprocess
import shutil
import sys

# Garante que o script rode na pasta correta do projeto, independente de onde for chamado
os.chdir(os.path.abspath(os.path.dirname(__file__)))

print("=== INICIANDO BLINDAGEM E COMPILACAO DO ACERVO TI ===")

# 1. Instalar ferramentas garantindo que estão atualizadas
print("\n1. Verificando PyArmor e PyInstaller...")
subprocess.run([sys.executable, "-m", "pip", "install", "pyarmor", "pyinstaller"])

# 2. Obfuscar o código fonte
print("\n2. Blindando o codigo fonte com PyArmor...")
arquivos_py = "app.py auth.py database.py inventory.py maintenance.py movements.py settings.py"
subprocess.run(f"pyarmor gen -O blindado {arquivos_py}", shell=True)

# 3. Copiar interface e pastas necessárias
print("\n3. Copiando arquivos de interface para a area segura...")
for pasta in ['templates', 'static']:
    if os.path.exists(pasta):
        shutil.copytree(pasta, f"blindado/{pasta}", dirs_exist_ok=True)

# 4. Encontrar a biblioteca criptografada que o PyArmor gera
try:
    runtime_folder = [f for f in os.listdir('blindado') if f.startswith('pyarmor_runtime_')][0]
except IndexError:
    print("Erro: Pasta do PyArmor runtime nao encontrada. A blindagem falhou.")
    exit(1)

# 5. Compilar tudo em .exe usando PyInstaller
print("\n4. Gerando o Executavel (.exe) protegido...")
os.chdir('blindado')

pyinstaller_cmd = (
    'pyinstaller --name "AcervoTI" '
    '--add-data "templates;templates" '
    '--add-data "static;static" '
    f'--add-data "{runtime_folder};{runtime_folder}" '
    '--icon "static/favicon.png" '
    '--windowed '
    '--hidden-import flask --hidden-import pandas --hidden-import qrcode --hidden-import werkzeug '
    '--hidden-import PIL --hidden-import OpenSSL --hidden-import cryptography --hidden-import cffi --hidden-import flask_wtf '
    '--hidden-import sqlite3 --hidden-import uuid --hidden-import hashlib --hidden-import logging.handlers '
    '--hidden-import auth --hidden-import database --hidden-import inventory '
    '--hidden-import maintenance --hidden-import movements --hidden-import settings '
    '--noconfirm '
    'app.py'
)
subprocess.run(pyinstaller_cmd, shell=True)

# 6. Mover as fontes e certificados para o local correto ao lado do .exe
print("\n5. Organizando arquivos finais de apoio...")
exe_dir = os.path.join('dist', 'AcervoTI')
arquivos_raiz = ['arialbd.ttf', 'cert_secure.pem', 'key_secure.pem']
for arq in arquivos_raiz:
    if os.path.exists(f"../{arq}"):
        shutil.copy(f"../{arq}", exe_dir)

print("\n=== SUCESSO! ===")
print(f"Seu sistema blindado esta pronto na pasta: {os.path.abspath(exe_dir)}")