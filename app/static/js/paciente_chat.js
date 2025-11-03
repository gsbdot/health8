document.addEventListener('DOMContentLoaded', function() {
    const chatWindow = document.getElementById('chat-window');
    const optionsContainer = document.getElementById('chat-options-container');
    const videoContainer = document.getElementById('video-call-container');
    const localVideo = document.getElementById('localVideo');
    const remoteVideo = document.getElementById('remoteVideo');
    const statusApiUrl = '/portal/api/paciente_status';
    const entrarFilaApiUrl = '/portal/api/entrar_fila';

    let statusCheckInterval;
    let meetingSession = null; // Guarda a sessão do Chime

    // Funções de UI
    function addMessage(text, sender = 'bot') {
        const messageDiv = document.createElement('div');
        messageDiv.className = `chat-message ${sender}-message`;
        if (sender === 'info') {
            messageDiv.innerHTML = text;
        } else {
            const bubble = document.createElement('div');
            bubble.className = 'chat-bubble';
            bubble.innerHTML = text;
            messageDiv.appendChild(bubble);
        }
        chatWindow.appendChild(messageDiv);
        chatWindow.scrollTop = chatWindow.scrollHeight;
    }

    function renderOptions(buttons) {
        optionsContainer.innerHTML = '';
        if (!buttons || buttons.length === 0) {
            optionsContainer.style.display = 'none';
            return;
        }
        optionsContainer.style.display = 'block';
        buttons.forEach(btnInfo => {
            const button = document.createElement('button');
            button.className = 'chat-option-button';
            button.textContent = btnInfo.text;
            button.disabled = btnInfo.disabled || false;
            button.onclick = btnInfo.onClick;
            optionsContainer.appendChild(button);
        });
    }

    async function checkStatus() {
        try {
            const response = await fetch(statusApiUrl);
            if (!response.ok) {
                addMessage('Sua sessão expirou.', 'info');
                clearInterval(statusCheckInterval);
                return;
            }
            const data = await response.json();
            updateUI(data);
        } catch (error) {
            console.error('Erro ao buscar status:', error);
        }
    }

    async function entrarNaFila(tipoFila) {
        renderOptions([{ text: 'Aguarde...', disabled: true }]);
        try {
            await fetch(entrarFilaApiUrl, {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ fila: tipoFila })
            });
            await checkStatus();
        } catch (error) {
            console.error('Erro ao entrar na fila:', error);
        }
    }

    function updateUI(data) {
        // Não limpa a janela se a chamada de vídeo estiver ativa
        if (!meetingSession) {
            chatWindow.innerHTML = '';
            addMessage(`Olá, ${document.body.dataset.pacienteNome}! Bem-vindo(a) ao seu portal de atendimento.`, 'bot');
        }

        switch (data.status) {
            case 'AGUARDANDO_ACOLHIMENTO':
            case 'AGUARDANDO_MEDICO':
                const tipoAtendimento = data.status === 'AGUARDANDO_ACOLHIMENTO' ? 'o acolhimento de enfermagem' : 'a consulta médica';
                addMessage(`Você está na fila para ${tipoAtendimento}.`, 'bot');
                addMessage(`<div class="info-message">Sua posição na fila é: <strong>${data.posicao_fila}</strong></div>`, 'info');
                renderOptions([]);
                break;
            case 'EM_ATENDIMENTO':
                addMessage('É a sua vez! A sala de atendimento está pronta.', 'bot');
                renderOptions([]); // Limpa os botões
                
                // Se já não houver uma sessão, inicia a chamada de vídeo
                if (!meetingSession && data.dados_sala) {
                    connectToVideo(data.dados_sala);
                }
                
                clearInterval(statusCheckInterval); // Para de verificar o status
                break;
            case 'FINALIZADO':
                addMessage('Seu último atendimento foi finalizado.', 'bot');
                disconnectFromVideo(); // Garante que a chamada de vídeo seja encerrada
                renderInitialOptions();
                if (data.documentos && data.documentos.length > 0) {
                     addMessage('Você tem novos documentos disponíveis! Veja abaixo:', 'bot');
                     data.documentos.forEach(doc => {
                         const docHtml = `<a href="${doc.conteudo}" target="_blank" class="document-link">
                                            <strong>${doc.tipo}</strong> - ${doc.data}<br>
                                            <small>Clique para abrir o documento</small>
                                          </a>`;
                         addMessage(docHtml, 'bot');
                     });
                }
                break;
            default:
                addMessage('Como podemos te ajudar hoje?', 'bot');
                renderInitialOptions();
                break;
        }
    }

    function renderInitialOptions() {
         renderOptions([
            { text: 'Falar com Enfermagem', onClick: () => entrarNaFila('ACOLHIMENTO_ENF') },
            { text: 'Falar com Médico', onClick: () => entrarNaFila('CONSULTA_MEDICA') }
        ]);
    }

    async function connectToVideo(dados_sala) {
        if (!dados_sala || !dados_sala.Meeting || !dados_sala.Attendee) {
            console.error("Dados da sala do Chime inválidos!");
            addMessage("Erro ao tentar conectar à chamada de vídeo.", "info");
            return;
        }

        videoContainer.style.display = 'flex'; // Mostra o contêiner de vídeo

        const logger = new ChimeSDK.ConsoleLogger('ChimeMeetingLogs', ChimeSDK.LogLevel.INFO);
        const deviceController = new ChimeSDK.DefaultDeviceController(logger);

        const configuration = new ChimeSDK.MeetingSessionConfiguration(dados_sala.Meeting, dados_sala.Attendee);
        meetingSession = new ChimeSDK.DefaultMeetingSession(configuration, logger, deviceController);

        try {
            const audioInputDevices = await meetingSession.audioVideo.listAudioInputDevices();
            const videoInputDevices = await meetingSession.audioVideo.listVideoInputDevices();

            await meetingSession.audioVideo.chooseAudioInputDevice(audioInputDevices[0].deviceId);
            await meetingSession.audioVideo.chooseVideoInputDevice(videoInputDevices[0].deviceId);

            const observer = {
                videoTileDidUpdate: tileState => {
                    if (tileState.localTile) {
                        meetingSession.audioVideo.bindVideoElement(tileState.tileId, localVideo);
                    } else {
                        meetingSession.audioVideo.bindVideoElement(tileState.tileId, remoteVideo);
                    }
                },
                videoTileWasRemoved: tileId => {
                     // Se o tile removido for o remoto, pode indicar que o profissional desconectou
                     // A lógica de reconexão ou finalização pode ser adicionada aqui
                }
            };
            meetingSession.audioVideo.addObserver(observer);

            await meetingSession.audioVideo.startLocalVideoTile();
            await meetingSession.audioVideo.start();

            addMessage("Você foi conectado à teleconsulta.", "info");

        } catch (err) {
            console.error('Erro ao conectar com o Chime:', err);
            addMessage("Não foi possível iniciar a câmera/microfone. Verifique as permissões.", "info");
        }
    }

    function disconnectFromVideo() {
        if (meetingSession) {
            meetingSession.audioVideo.stopLocalVideoTile();
            meetingSession.audioVideo.stop();
            meetingSession = null;
        }
        videoContainer.style.display = 'none'; // Esconde o contêiner de vídeo
    }
    
    // Inicia o ciclo de verificação
    checkStatus();
    statusCheckInterval = setInterval(checkStatus, 7000);
});