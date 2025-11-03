document.addEventListener("DOMContentLoaded", function(event) {
    const chatWindow = document.getElementById('chat-window');
    const chatForm = document.getElementById('chat-form');
    const messageInput = document.getElementById('message-input');
    const sessionId = `test-session-${Date.now()}`;

    // URLs da API passadas pelo template
    const testChatUrl = document.body.dataset.testChatUrl;

    // Adiciona uma mensagem de texto (do bot ou do usuário) à janela
    function addTextMessage(text, sender) {
        const messageDiv = document.createElement('div');
        messageDiv.className = `chat-message ${sender}-message`;
        messageDiv.innerHTML = `<p>${text}</p>`;
        chatWindow.appendChild(messageDiv);
        chatWindow.scrollTop = chatWindow.scrollHeight;
    }

    // Mostra ou esconde os botões de opção
    function showOptions(options = []) {
        const existingOptions = document.querySelector('.options-container');
        if (existingOptions) existingOptions.remove();

        if (options.length === 0) {
            chatForm.classList.remove('disabled');
            return;
        }

        const optionsContainer = document.createElement('div');
        optionsContainer.className = 'options-container';
        options.forEach(optionText => {
            const button = document.createElement('button');
            button.className = 'chat-option-button';
            button.textContent = optionText;
            button.onclick = () => selectOption(optionText);
            optionsContainer.appendChild(button);
        });

        chatWindow.appendChild(optionsContainer);
        chatForm.classList.add('disabled');
        chatWindow.scrollTop = chatWindow.scrollHeight;
    }

    // Chamado quando um botão é clicado
    function selectOption(optionText) {
        addTextMessage(optionText, 'user');
        sendMessageToServer(optionText);
    }

    // Envia mensagem (de texto ou de clique) para o backend
    function sendMessageToServer(text) {
        // Limpa as opções atuais enquanto espera a resposta
        showOptions([]); 
        
        fetch(testChatUrl, {
            method: 'POST',
            headers: {'Content-Type': 'application/json'},
            body: JSON.stringify({ message: text, session_id: sessionId })
        })
        .then(res => res.json())
        .then(data => {
            console.log("Resposta do Servidor:", data); // Depuração
            if (data.reply) addTextMessage(data.reply, 'bot');
            if (data.options) showOptions(data.options);
        });
    }
    
    // Trata do envio do formulário de texto
    chatForm.addEventListener('submit', function(e) {
        e.preventDefault();
        const messageText = messageInput.value;
        if (!messageText) return;
        addTextMessage(messageText, 'user');
        messageInput.value = '';
        sendMessageToServer(messageText);
    });

    // Inicia a conversa
    sendMessageToServer('start_conversation');
});