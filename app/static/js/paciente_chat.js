document.addEventListener('DOMContentLoaded', function() {
    const chatWindow = document.getElementById('chat-window');
    const optionsContainer = document.getElementById('chat-options-container');
    const statusApiUrl = '/portal/api/paciente_status';
    const entrarFilaApiUrl = '/portal/api/entrar_fila';

    let statusCheckInterval;

    // --- CÓDIGO DO CHIME REMOVIDO ---
    // O código do Amazon Chime foi removido daqui pois a aplicação
    // está usando PeerJS nas rotas da sala de vídeo.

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
        chatWindow.innerHTML = '';
        addMessage(`Olá, ${document.body.dataset.pacienteNome}! Bem-vindo(a) ao seu portal de atendimento.`, 'bot');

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
                
                // --- CORREÇÃO PRINCIPAL AQUI ---
                // O botão agora abre a URL da sala de vídeo (PeerJS) em uma nova aba,
                // usando o UUID da consulta que a API (corrigida) agora fornece.
                renderOptions([{
                    text: '✅ Entrar na Consulta Agora',
                    onClick: () => {
                        if (data.consulta_uuid) {
                            const salaUrl = `/portal/atendimento/sala/${data.consulta_uuid}`;
                            window.open(salaUrl, '_blank');
                        } else {
                            alert('Erro: Não foi possível obter o ID da sala. Tente atualizar a página.');
                        }
                    }
                }]);
                // --- FIM DA CORREÇÃO ---
                
                clearInterval(statusCheckInterval);
                break;
            case 'FINALIZADO':
                addMessage('Seu último atendimento foi finalizado.', 'bot');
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

    // --- LÓGICA DE VÍDEO DO CHIME (REMOVIDA) ---
    // A função connectToVideo() foi removida pois usava o Chime SDK.

    // Reinicia o ciclo de verificação quando a chamada é desconectada
    // (A lógica de desconexão agora fica na própria página da sala_video.html)
    
    // Inicia o ciclo de verificação
    checkStatus();
    statusCheckInterval = setInterval(checkStatus, 7000);
});