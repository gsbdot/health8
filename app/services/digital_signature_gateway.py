# app/services/digital_signature_gateway.py

class DigitalSignatureGateway:
    """
    Interface para o provedor de serviços de assinatura digital.
    """
    def __init__(self, app_config):
        self.config = app_config
        print("Gateway de Assinatura Digital Inicializado.")

    def assinar_documento(self, conteudo_documento, dados_signatario):
        """
        Envia um documento para ser assinado digitalmente.
        
        Retorna:
            Um hash ou identificador da assinatura.
        """
        print(f"Enviando documento para assinatura pelo signatário: {dados_signatario['nome']}")
        # TODO: Implementar a lógica de integração com o Atesta CFM ou outro provedor de assinatura digital.
        # A API deverá ser chamada aqui, passando o `conteudo_documento` e os `dados_signatario`.
        # O retorno deve ser o identificador único da assinatura gerado pelo provedor.
        return 'hash_de_assinatura_exemplo_fghij'