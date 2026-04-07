import hashlib
import time

def limpar_tela():
    import os
    os.system('cls' if os.name == 'nt' else 'clear')

def gerar_licenca(machine_id):
    # ATENÇÃO: Esta é a mesma "senha secreta" que está no seu app.py
    # Se você mudar lá, tem que mudar aqui!
    secret_salt = "PROPRIEDADE_INTELLECTUAL_DE_SEU_NOME_2024_ACERVO"
    
    # Gera o hash exato que o sistema do cliente vai calcular
    assinatura = hashlib.sha256(f"{machine_id}{secret_salt}".encode()).hexdigest()
    return assinatura

limpar_tela()
print("="*60)
print("   GERADOR DE LICENÇAS COMERCIAIS - ACERVO TI")
print("="*60)
print("Instruções: Peça ao cliente o 'ID da Máquina' que aparece")
print("na tela de Configurações ou na Tela de Ativação.\n")

cliente_id = input("Digite o ID da Máquina do Cliente: ").strip()

if cliente_id:
    chave = gerar_licenca(cliente_id)
    print(f"\n[ SUCESSO! LICENÇA GERADA ]")
    print(f"CHAVE: {chave}\n")
    print("Copie a chave acima e envie para o seu cliente!")
    input("\nPressione ENTER para sair...")