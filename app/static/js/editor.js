let flowData = {};
let navStack = []; // A pilha que controla a navegação hierárquica

// URLs da API passadas pelo template
const getFlowUrl = document.body.dataset.getFlowUrl;
const saveFlowUrl = document.body.dataset.saveFlowUrl;
const testerUrl = document.body.dataset.testerUrl;


// INICIALIZAÇÃO
document.addEventListener('DOMContentLoaded', () => loadFlow());

function loadFlow() {
    fetch(getFlowUrl)
        .then(response => {
            if (!response.ok) {
                throw new Error(`HTTP error! status: ${response.status}`);
            }
            return response.json();
        })
        .then(data => {
            if (data.error) {
                console.error("Erro ao carregar fluxo:", data.error);
                // Carrega um fluxo padrão em caso de erro para que o editor não quebre
                flowData = { "nodes": { "step-1": { "id": "step-1", "text": "Bem-vindo! Edite este passo para começar.", "type": "message", "next_node": null } }, "start_node": "step-1" };
            } else {
                flowData = data;
            }
            navigateTo(flowData.start_node, 'Fluxo Principal');
        })
        .catch(error => {
            console.error("Erro fatal ao carregar o fluxo:", error);
            alert("Não foi possível carregar o fluxo do chatbot. Um fluxo padrão será usado.");
            flowData = { "nodes": { "step-1": { "id": "step-1", "text": "Bem-vindo! Edite este passo para começar.", "type": "message", "next_node": null } }, "start_node": "step-1" };
            navigateTo(flowData.start_node, 'Fluxo Principal');
        });
}


// NAVEGAÇÃO
function navigateTo(nodeId, breadcrumbName) {
    if (!flowData.nodes[nodeId]) {
        alert(`Erro de navegação: O nó com ID "${nodeId}" não existe.`);
        return;
    }
    navStack.push({ nodeId, name: breadcrumbName });
    renderCurrentView();
}

function navigateBack(toIndex) {
    navStack.splice(toIndex + 1);
    renderCurrentView();
}

// RENDERIZAÇÃO
function renderCurrentView() {
    const editor = document.getElementById('conversation-editor');
    editor.innerHTML = '';
    const currentView = navStack[navStack.length - 1];
    if (!currentView || !flowData.nodes[currentView.nodeId]) {
        editor.innerHTML = '<p style="color: red;">Erro: Nó de início para esta vista não encontrado.</p>';
        return;
    }

    let currentNode = flowData.nodes[currentView.nodeId];
    while (currentNode) {
        const block = document.createElement('div');
        block.className = 'message-block';
        block.id = `block-${currentNode.id}`;
        block.innerHTML = renderNodeAsHTML(currentNode);
        editor.appendChild(block);

        if (currentNode.type === 'question_options') break;
        currentNode = currentNode.next_node ? flowData.nodes[currentNode.next_node] : null;
    }
    renderBreadcrumb();
    renderFooter();
}

function renderBreadcrumb() {
    const nav = document.getElementById('breadcrumb-nav');
    nav.innerHTML = navStack.map((level, index) => {
        const isLast = index === navStack.length - 1;
        const prefix = index > 0 ? `<span>/</span> ` : '';
        return isLast ? `${prefix}${level.name}` : `${prefix}<a href="#" onclick="event.preventDefault(); navigateBack(${index})">${level.name}</a>`;
    }).join('');
}

function renderFooter() {
    document.getElementById('editor-footer').innerHTML = `
        <button class="btn btn-primary" onclick="addNodeToCurrentView('message')">Adicionar Mensagem</button>
        <button class="btn btn-primary" onclick="addNodeToCurrentView('question_options')">Adicionar Pergunta (Opções)</button>
        <button class="btn btn-primary" onclick="addNodeToCurrentView('question_open')">Adicionar Pergunta (Aberta)</button>`;
}

function renderNodeAsHTML(node, isEditing = false) {
    if (isEditing) return generateEditFormHTML(node.id);

    const nextNodeText = (nodeId) => !nodeId ? 'Fim da conversa' : (flowData.nodes[nodeId]?.text.substring(0, 25) + '...' || 'Passo inválido');
    let bubbleContent = (node.id === flowData.start_node) ? '<div class="start-node-indicator">INÍCIO</div>' : '';
    bubbleContent += `<div class="message-text">${node.text || '<i>Texto vazio</i>'}</div>`;

    if (node.type === 'question_options') {
        let optionsHtml = '<div class="options-list">';
        (node.options || []).forEach(opt => {
            const actionHtml = opt.next_node
                ? `<button class="drill-down-btn" onclick="navigateTo('${opt.next_node}', 'Opção: ${opt.text}')">Ver Continuação ➡️</button>`
                : `<div class="next-step-actions">${createNextStepActions(node.id, node.options.indexOf(opt), false)}</div>`;
            optionsHtml += `<div class="option-button">${opt.text}${actionHtml}</div>`;
        });
        optionsHtml += '</div>';
        bubbleContent += optionsHtml;
    } else if (node.next_node) {
        bubbleContent += `<div class="open-question-info"><span class="next-step-info">&rarr; Continua com: "${nextNodeText(node.next_node)}"</span></div>`;
    }

    return `<div class="message-bubble ${node.type.startsWith('question') ? 'question-bubble' : ''}">${bubbleContent}</div>
            <div class="block-controls">
                <button class="control-btn" onclick="editBlock('${node.id}')">✏️</button>
                <button class="control-btn" onclick="deleteBlock('${node.id}')">🗑️</button>
            </div>`;
}

// EDIÇÃO
function editBlock(nodeId) {
    document.getElementById(`block-${nodeId}`).classList.add('is-editing');
    document.getElementById(`block-${nodeId}`).innerHTML = generateEditFormHTML(nodeId);
}

function generateEditFormHTML(nodeId) {
    const node = flowData.nodes[nodeId];
    let form = `<label class="edit-form-label">Texto da Mensagem:</label><textarea class="form-control edit-form-textarea" id="edit-text-${nodeId}">${node.text}</textarea>`;
    if (node.type !== 'question_options') {
        form += `<label class="edit-form-label">Próximo Passo:</label><div class="next-step-actions">${createNextStepActions(nodeId)}</div>`;
    } else {
        form += `<label class="edit-form-label">Opções de Resposta:</label><div class="edit-options-container" id="edit-options-${nodeId}">`;
        (node.options || []).forEach((opt, i) => {
            form += `<div class="option-edit-row">
                        <input type="text" class="form-control" value="${opt.text}" placeholder="Texto da opção">
                        <div class="next-step-actions">${createNextStepActions(nodeId, i)}</div>
                        <button class="delete-option-btn" onclick="removeOptionFromForm('${nodeId}', ${i})">🗑️</button>
                    </div>`;
        });
        form += `</div><button class="btn btn-sm btn-info edit-form-add-option" onclick="addOptionToForm('${nodeId}')">Adicionar Opção</button>`;
    }
    return `${form}<div class="edit-form-controls"><button class="btn btn-secondary edit-form-cancel" onclick="cancelEdit()">Cancelar</button><button class="btn btn-success edit-form-save" onclick="saveBlockChanges('${nodeId}')">Salvar</button></div>`;
}

function createNextStepActions(parentNodeId, optionIndex = -1, inForm = true) {
    const node = flowData.nodes[parentNodeId];
    const linkTarget = (optionIndex > -1) ? node.options[optionIndex] : node;
    if (linkTarget.next_node && flowData.nodes[linkTarget.next_node]) {
        return `<div class="next-step-display">Ligado a: "${flowData.nodes[linkTarget.next_node].text.substring(0, 20)}..."</div>`;
    }
    const editParam = inForm ? 'true' : 'false';
    return `<button class="action-btn" onclick="linkOrCreateNode('${parentNodeId}', ${optionIndex}, 'message', ${editParam})">+ Mensagem</button>
            <button class="action-btn" onclick="linkOrCreateNode('${parentNodeId}', ${optionIndex}, 'question_options', ${editParam})">+ Opções</button>
            <button class="action-btn" onclick="linkOrCreateNode('${parentNodeId}', ${optionIndex}, 'question_open', ${editParam})">+ Aberta</button>`;
}

function cancelEdit() { renderCurrentView(); }

function saveBlockChanges(nodeId) {
    const node = flowData.nodes[nodeId];
    node.text = document.getElementById(`edit-text-${nodeId}`).value;
    if (node.type === 'question_options') {
        const optionRows = document.querySelectorAll(`#edit-options-${nodeId} .option-edit-row`);
        const newOptions = Array.from(optionRows).map((row, i) => {
            const text = row.querySelector('input').value;
            return text ? { text, next_node: node.options[i]?.next_node || null } : null;
        }).filter(Boolean);
        node.options = newOptions;
    }
    renderCurrentView();
}

function addOptionToForm(nodeId) {
    if (!flowData.nodes[nodeId].options) flowData.nodes[nodeId].options = [];
    flowData.nodes[nodeId].options.push({ text: 'Nova Opção', next_node: null });
    editBlock(nodeId);
}

function removeOptionFromForm(nodeId, optionIndex) {
    const node = flowData.nodes[nodeId];
    if (node && node.options && node.options[optionIndex]) {
        node.options.splice(optionIndex, 1);
        editBlock(nodeId);
    }
}

// CRIAÇÃO E LIGAÇÃO DE NÓS
function linkOrCreateNode(sourceNodeId, optionIndex, newNodeType, editImmediately) {
    const newId = 'step-' + Date.now();
    flowData.nodes[newId] = { id: newId, type: newNodeType, text: ``, next_node: null };
    if (newNodeType === 'question_options') flowData.nodes[newId].options = [];
    if (optionIndex > -1) {
        flowData.nodes[sourceNodeId].options[optionIndex].next_node = newId;
    } else {
        flowData.nodes[sourceNodeId].next_node = newId;
    }
    if (editImmediately) {
        editBlock(sourceNodeId);
    } else {
        navigateTo(newId, 'Novo Passo');
        setTimeout(() => editBlock(newId), 50);
    }
}

function addNodeToCurrentView(type) {
    const currentView = navStack[navStack.length - 1];
    let lastNode = flowData.nodes[currentView.nodeId];
    while (lastNode.next_node && lastNode.type !== 'question_options') {
        lastNode = flowData.nodes[lastNode.next_node];
    }
    if (lastNode.type === 'question_options') {
        return alert("Não é possível adicionar um passo aqui. Crie uma continuação a partir de uma das opções.");
    }
    const newId = 'step-' + Date.now();
    flowData.nodes[newId] = { id: newId, type, text: 'Novo Passo...', next_node: null };
    if (type === 'question_options') flowData.nodes[newId].options = [];
    lastNode.next_node = newId;
    renderCurrentView();
    setTimeout(() => editBlock(newId), 50);
}

// AÇÕES GERAIS
function deleteBlock(nodeId) {
    if (nodeId === flowData.start_node) return alert("Não é possível apagar o nó inicial.");
    if (!confirm(`Tem a certeza que quer apagar este passo e TODAS as suas continuações?`)) return;
    const nodesToDelete = new Set();
    function findChildren(id) {
        if (!id || nodesToDelete.has(id)) return;
        nodesToDelete.add(id);
        const node = flowData.nodes[id];
        if (node.next_node) findChildren(node.next_node);
        if (node.options) node.options.forEach(opt => findChildren(opt.next_node));
    }
    findChildren(nodeId);
    nodesToDelete.forEach(id => delete flowData.nodes[id]);
    Object.values(flowData.nodes).forEach(node => {
        if (nodesToDelete.has(node.next_node)) node.next_node = null;
        if (node.options) node.options.forEach(opt => {
            if (nodesToDelete.has(opt.next_node)) opt.next_node = null;
        });
    });
    renderCurrentView();
}

function saveFlow() {
    fetch(saveFlowUrl, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(flowData)
    })
    .then(res => res.json())
    .then(data => {
        if (data.error) {
            alert(`Erro: ${data.error}`);
        } else {
            alert(data.message || 'Fluxo salvo!');
        }
    })
    .catch(err => {
        console.error("Erro ao salvar:", err);
        alert("Ocorreu um erro de rede ao tentar salvar o fluxo.");
    });
}

function runTest() {
    window.open(testerUrl, '_blank');
}