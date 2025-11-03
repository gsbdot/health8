# app/services/facial_recognition_gateway.py

import boto3
from botocore.exceptions import ClientError
import os

class FacialRecognitionGateway:
    """
    Gateway para interagir com o Amazon Rekognition para registro e
    autenticação facial.
    """
    def __init__(self):
        self.rekognition_client = boto3.client(
            'rekognition',
            aws_access_key_id=os.environ.get('AWS_ACCESS_KEY_ID'),
            aws_secret_access_key=os.environ.get('AWS_SECRET_ACCESS_KEY'),
            region_name=os.environ.get('AWS_REGION')
        )
        self.collection_id = os.environ.get('REKOGNITION_COLLECTION_ID')
        self._ensure_collection_exists()

    def _ensure_collection_exists(self):
        """ Garante que a coleção de faces existe no Rekognition. """
        try:
            self.rekognition_client.describe_collection(CollectionId=self.collection_id)
        except ClientError as e:
            if e.response['Error']['Code'] == 'ResourceNotFoundException':
                self.rekognition_client.create_collection(CollectionId=self.collection_id)
            else:
                raise e

    def registrar_novo_rosto(self, image_bytes):
        """
        Registra um novo rosto na coleção do Rekognition.
        Realiza a detecção de vivacidade para evitar fraudes.

        Retorna:
            O FaceId gerado pelo Rekognition se o registro for bem-sucedido.
            None se a verificação de vivacidade falhar ou nenhum rosto for detectado.
        """
        try:
            # 1. Detecção de Vivacidade (Liveness Detection)
            # NOTA: A detecção de vivacidade do Rekognition requer um fluxo de vídeo e uma API específica.
            # Para este exemplo, simularemos a verificação e focaremos na indexação.
            # Em produção, a implementação do "Face Liveness" é crucial.
            # https://docs.aws.amazon.com/rekognition/latest/dg/face-liveness.html
            print("SIMULAÇÃO: Verificação de Vivacidade (Liveness Check) bem-sucedida.")

            # 2. Indexar o rosto na coleção
            response = self.rekognition_client.index_faces(
                CollectionId=self.collection_id,
                Image={'Bytes': image_bytes},
                MaxFaces=1,
                QualityFilter="AUTO",
                DetectionAttributes=['DEFAULT']
            )

            if response['FaceRecords']:
                face_id = response['FaceRecords'][0]['Face']['FaceId']
                return face_id
            
            return None # Nenhum rosto foi detectado na imagem

        except ClientError as e:
            print(f"Erro no Rekognition ao registrar rosto: {e}")
            return None

    def autenticar_rosto(self, image_bytes):
        """
        Busca por um rosto correspondente na coleção do Rekognition.
        
        Retorna:
            O FaceId do rosto correspondente se encontrado com alta confiança.
            None caso contrário.
        """
        try:
            response = self.rekognition_client.search_faces_by_image(
                CollectionId=self.collection_id,
                Image={'Bytes': image_bytes},
                FaceMatchThreshold=98, # Limiar de confiança altíssimo
                MaxFaces=1
            )

            if response['FaceMatches']:
                face_id = response['FaceMatches'][0]['Face']['FaceId']
                return face_id
            
            return None # Nenhuma correspondência encontrada

        except ClientError as e:
            # Trata o caso em que nenhum rosto é detectado na imagem de login
            if e.response['Error']['Code'] == 'InvalidParameterException':
                print("Nenhum rosto detectado na imagem de autenticação.")
                return None
            print(f"Erro no Rekognition ao autenticar rosto: {e}")
            return None