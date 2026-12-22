/**
 * app/web/static/js/main.js
 * Script de gestion client pour l'orchestrateur.
 */

document.addEventListener('DOMContentLoaded', () => {
    // Gestionnaire de fermeture de modale
    document.querySelectorAll('.modal-close').forEach(btn => {
        btn.addEventListener('click', () => {
            document.querySelectorAll('.modal').forEach(m => m.classList.remove('active'));
        });
    });
});

function openModal(modalId) {
    const modal = document.getElementById(modalId);
    if (modal) modal.classList.add('active');
}

function closeModal(modalId) {
    const modal = document.getElementById(modalId);
    if (modal) modal.classList.remove('active');
}

async function apiCall(endpoint, method = 'GET', body = null) {
    const options = {
        method,
        headers: {
            'Content-Type': 'application/json',
            'Accept': 'application/json'
        }
    };
    if (body) options.body = JSON.stringify(body);

    const response = await fetch(`/api${endpoint}`, options);
    const data = await response.json();
    if (!response.ok) {
        throw new Error(data.detail || 'Erreur lors de la communication API.');
    }
    return data;
}

async function triggerFlowExecution(flowCode, payloadJson) {
    const outputElem = document.getElementById('execution-output');
    const statusBadge = document.getElementById('execution-status');
    
    if (outputElem) outputElem.textContent = 'Exécution en cours...';
    if (statusBadge) {
        statusBadge.className = 'badge badge-warning';
        statusBadge.textContent = 'RUNNING';
    }

    try {
        const payload = JSON.parse(payloadJson);
        const result = await apiCall('/v1/executions/trigger', 'POST', {
            flow_code: flowCode,
            input_payload: payload
        });

        if (outputElem) outputElem.textContent = JSON.stringify(result, null, 2);
        if (statusBadge) {
            statusBadge.className = result.status === 'SUCCESS' ? 'badge badge-success' : 'badge badge-danger';
            statusBadge.textContent = result.status;
        }
    } catch (err) {
        if (outputElem) outputElem.textContent = `Erreur: ${err.message}`;
        if (statusBadge) {
            statusBadge.className = 'badge badge-danger';
            statusBadge.textContent = 'FAILED';
        }
    }
}