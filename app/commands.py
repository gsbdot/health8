# Arquivo: app/commands.py

import click
from flask.cli import with_appcontext
from .extensions import db
from .models import Prefeitura, Usuario, SuperAdmin, Configuracao, MensagemChatbot, Paciente # <-- CORREÇÃO AQUI
import json

def get_default_flow():
    """Retorna a estrutura padrão do novo fluxo de chatbot."""
    return {
      "nodes": {
        "step-1": {
          "id": "step-1",
          "next_node": "step-2",
          "text": "Olá! Sou a assistente virtual da Secretaria de Saúde. 👩‍⚕️",
          "type": "message"
        },
        "step-2": {
          "id": "step-2",
          "options": [
            { "text": "1. Teleconsultas", "next_node": None },
            { "text": "2. Informações sobre Vacinas", "next_node": None },
            { "text": "3. Endereços de Unidades", "next_node": None }
          ],
          "text": "Como posso te ajudar hoje?",
          "type": "question_options"
        }
      },
      "start_node": "step-1"
    }

@click.command(name="seed-db")
@with_appcontext
def seed_db_command():
    """Cria dados padrão (super admin, prefeitura, gestor, etc) para testes."""
    
    # --- CRIAÇÃO DO SUPER ADMIN PADRÃO ---
    if not SuperAdmin.query.filter_by(email='superadmin@plataforma.com').first():
        print("Criando Super Admin padrão...")
        admin = SuperAdmin(
            nome_completo='Admin da Plataforma',
            email='superadmin@plataforma.com'
        )
        admin.set_password('superadmin')
        db.session.add(admin)
        print("Usuário 'superadmin@plataforma.com' (senha: superadmin) criado.")
    
    # --- Criação da Prefeitura e Gestor Padrão ---
    prefeitura_padrao = Prefeitura.query.filter_by(subdominio='default').first()
    if not prefeitura_padrao:
        prefeitura_padrao = Prefeitura(nome_cidade='Cidade Padrão', subdominio='default')
        db.session.add(prefeitura_padrao)
        print("Prefeitura 'default' criada com sucesso.")
    
    db.session.flush()

    gestor_padrao = Usuario.query.filter_by(email='gestor@default.com', prefeitura_id=prefeitura_padrao.id).first()
    if not gestor_padrao:
        print("Criando novo usuário 'gestor@default.com'...")
        gestor_padrao = Usuario(
            prefeitura_id=prefeitura_padrao.id, nome_completo='Gestor Padrão',
            email='gestor@default.com', role='GESTOR', is_active=True
        )
        gestor_padrao.set_password('admin')
        db.session.add(gestor_padrao)
        print("Usuário 'gestor@default.com' (senha: admin) criado.")

    paciente_teste = Paciente.query.filter_by(cpf='11122233344', prefeitura_id=prefeitura_padrao.id).first()
    if not paciente_teste:
        paciente_teste = Paciente(
            prefeitura_id=prefeitura_padrao.id, nome_completo='Maria da Silva (Paciente Teste)',
            cpf='11122233344', cns='980016293300003', telefone_whatsapp='temp_11122233344'
        )
        db.session.add(paciente_teste)
        print("Paciente de teste 'Maria da Silva' criado com sucesso.")
        
    Configuracao.query.filter(Configuracao.chave.like('CHATBOT_%'), Configuracao.prefeitura_id==prefeitura_padrao.id).delete()
    MensagemChatbot.query.filter_by(prefeitura_id=prefeitura_padrao.id).delete()

    fluxo_padrao_dict = get_default_flow()
    
    config_fluxo = Configuracao.query.filter_by(chave='CHATBOT_FLOW_JSON', prefeitura_id=prefeitura_padrao.id).first()
    if not config_fluxo:
        config_fluxo = Configuracao(prefeitura_id=prefeitura_padrao.id, chave='CHATBOT_FLOW_JSON', descricao='Definição do fluxo do chatbot em formato JSON (Novo Editor Visual).')
        db.session.add(config_fluxo)
        print("Nova definição de fluxo padrão do chatbot (JSON) criada.")
        
    config_fluxo.valor=json.dumps(fluxo_padrao_dict, indent=2, ensure_ascii=False)
    
    db.session.commit()
    print("Banco de dados populado e corrigido com sucesso.")