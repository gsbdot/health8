# app/services/messaging_gateway.py
import os
from twilio.rest import Client

class MessagingGateway:
    """
    Interface para o provedor de serviços de mensageria (ex: WhatsApp via Twilio).
    """
    def __init__(self, app_config):
        """
        Inicializa o cliente Twilio com as credenciais do ambiente.
        """
        self.account_sid = os.environ.get('TWILIO_ACCOUNT_SID')
        self.auth_token = os.environ.get('TWILIO_AUTH_TOKEN')
        self.whatsapp_number = os.environ.get('TWILIO_WHATSAPP_NUMBER')

        if not all([self.account_sid, self.auth_token, self.whatsapp_number]):
            print("AVISO: Credenciais da Twilio não configuradas. O serviço de mensageria não funcionará e usará apenas o console.")
            self.client = None
        else:
            self.client = Client(self.account_sid, self.auth_token)
            print("Gateway de Mensageria (Twilio) Inicializado com sucesso.")

    def enviar_mensagem(self, telefone_destino, mensagem):
        """
        Envia uma mensagem de texto via WhatsApp para o destinatário.
        """
        # Se o cliente não estiver configurado, apenas exibe a mensagem no console
        if not self.client:
            print("-" * 50)
            print(f"MODO SIMULAÇÃO: Enviando mensagem para {telefone_destino}")
            print(f"Conteúdo: {mensagem}")
            print("-" * 50)
            return {'status': 'sucesso_simulado', 'id_mensagem': 'msg_simulada_abcde'}

        try:
            # O número de destino deve estar no formato "whatsapp:+5511999998888"
            # O número de origem (Twilio) deve estar no formato "whatsapp:+14155238886"
            message = self.client.messages.create(
                body=mensagem,
                from_=f'whatsapp:{self.whatsapp_number}',
                to=f'whatsapp:{telefone_destino}'
            )
            print(f"Mensagem enviada para {telefone_destino} via Twilio. SID: {message.sid}")
            return {'status': 'sucesso', 'id_mensagem': message.sid}
        except Exception as e:
            print(f"ERRO ao enviar mensagem via Twilio para {telefone_destino}: {e}")
            # Retornar um erro claro para que o fluxo que chamou a função possa tratá-lo
            return {'status': 'falha', 'erro': str(e)}