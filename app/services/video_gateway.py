# app/services/video_gateway.py

import boto3
from botocore.exceptions import ClientError
import os
import uuid
from app.models import Consulta
import logging # Adicionado para melhor logging

# Configuração básica do logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

class VideoGateway:
    """
    Interface para o provedor de serviços de vídeo Amazon Chime SDK.
    Abstrai a lógica de criação e gerenciamento de salas de teleconsulta.
    """
    def __init__(self, app_config):
        self.config = app_config
        self.region = os.environ.get('AWS_REGION', 'us-east-1') # Garante fallback
        try:
            # Usar o cliente Chime SDK Meetings
            self.chime_sdk_meetings_client = boto3.client(
                'chime-sdk-meetings',
                aws_access_key_id=os.environ.get('AWS_ACCESS_KEY_ID'),
                aws_secret_access_key=os.environ.get('AWS_SECRET_ACCESS_KEY'),
                region_name=self.region
            )
            logger.info(f"Cliente Chime SDK Meetings inicializado na região {self.region}.")
        except Exception as e:
            logger.error(f"Erro ao inicializar o cliente Chime SDK Meetings: {e}")
            self.chime_sdk_meetings_client = None

    def criar_sala_teleconsulta(self, consulta_id, identidade_usuario):
        """
        Cria ou obtém uma Meeting (reunião) no Chime SDK e adiciona um Attendee (participante).

        Args:
            consulta_id: O ID da consulta no banco de dados.
            identidade_usuario: Um ID externo único para o participante (ex: 'prof_1', 'paciente_5').

        Returns:
            Um dicionário com as informações da Meeting e do Attendee necessárias
            para o frontend conectar, ou None em caso de erro.
            Formato: {'Meeting': {...}, 'Attendee': {...}}
        """
        if not self.chime_sdk_meetings_client:
            logger.error("Cliente Chime não inicializado.")
            return None

        consulta = Consulta.query.get(consulta_id)
        if not consulta:
            logger.error(f"Consulta com ID {consulta_id} não encontrada.")
            return None

        # Usar o UUID da consulta como MediaRegion e ExternalMeetingId garante que
        # todos os participantes da mesma consulta entrem na mesma reunião Chime.
        meeting_request_id = str(consulta.uuid) # ID único para esta consulta
        external_meeting_id = f"consulta_{consulta.id}_{meeting_request_id}" # ID mais descritivo

        try:
            # 1. Tenta criar a Meeting. Se já existir com esse ID, o Chime retorna os dados dela.
            #    Se não existir, cria uma nova.
            logger.info(f"Criando/Obtendo Meeting Chime com ExternalMeetingId: {external_meeting_id}")
            meeting_response = self.chime_sdk_meetings_client.create_meeting(
                ClientRequestToken=meeting_request_id, # Para idempotência
                MediaRegion=self.region, # Usar a mesma região do cliente
                ExternalMeetingId=external_meeting_id
            )
            meeting_info = meeting_response['Meeting']
            logger.info(f"Meeting Chime obtida/criada com ID: {meeting_info['MeetingId']}")

            # 2. Cria um Attendee (participante) para esta Meeting
            logger.info(f"Adicionando Attendee com ExternalUserId: {identidade_usuario} à Meeting {meeting_info['MeetingId']}")
            attendee_response = self.chime_sdk_meetings_client.create_attendee(
                MeetingId=meeting_info['MeetingId'],
                ExternalUserId=identidade_usuario # ID único do participante na aplicação
            )
            attendee_info = attendee_response['Attendee']
            logger.info(f"Attendee criado com ID: {attendee_info['AttendeeId']}")

            # Retorna a estrutura esperada pelo Chime SDK JS no frontend
            return {
                'Meeting': meeting_info,
                'Attendee': attendee_info
            }

        except ClientError as e:
            logger.error(f"Erro do AWS Chime SDK: {e.response['Error']['Code']} - {e.response['Error']['Message']}")
            return None
        except Exception as e:
            logger.error(f"Erro inesperado ao criar sala/participante Chime: {e}")
            return None

    def encerrar_sala_teleconsulta(self, meeting_id):
        """ Encerra uma Meeting (reunião) ativa no Chime SDK. """
        if not self.chime_sdk_meetings_client:
            logger.error("Cliente Chime não inicializado.")
            return False
        try:
            logger.info(f"Encerrando Meeting Chime com ID: {meeting_id}")
            self.chime_sdk_meetings_client.delete_meeting(MeetingId=meeting_id)
            logger.info(f"Meeting {meeting_id} encerrada com sucesso.")
            return True
        except ClientError as e:
            # Tratar erro caso a reunião já tenha sido encerrada ou não exista
            if e.response['Error']['Code'] == 'NotFoundException':
                logger.warning(f"Meeting {meeting_id} não encontrada para encerramento (pode já ter sido encerrada).")
                return True # Considera sucesso se não encontrada
            logger.error(f"Erro ao encerrar Meeting Chime {meeting_id}: {e}")
            return False
        except Exception as e:
            logger.error(f"Erro inesperado ao encerrar Meeting Chime: {e}")
            return False

    # Função adicional para remover um participante específico (pode ser útil)
    def remover_participante(self, meeting_id, attendee_id):
        if not self.chime_sdk_meetings_client:
             logger.error("Cliente Chime não inicializado.")
             return False
        try:
            logger.info(f"Removendo Attendee {attendee_id} da Meeting {meeting_id}")
            self.chime_sdk_meetings_client.delete_attendee(
                MeetingId=meeting_id,
                AttendeeId=attendee_id
            )
            logger.info(f"Attendee {attendee_id} removido com sucesso.")
            return True
        except ClientError as e:
            if e.response['Error']['Code'] == 'NotFoundException':
                 logger.warning(f"Attendee {attendee_id} ou Meeting {meeting_id} não encontrado para remoção.")
                 return True # Considera sucesso se não encontrado
            logger.error(f"Erro ao remover Attendee {attendee_id}: {e}")
            return False
        except Exception as e:
            logger.error(f"Erro inesperado ao remover Attendee: {e}")
            return False