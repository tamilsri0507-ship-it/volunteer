(function () {
    const root = document.getElementById('vc-chatbot-root');
    if (!root) return;

    const askUrl = root.dataset.askUrl;
    const toggleBtn = document.getElementById('vc-chatbot-toggle');
    const closeBtn = document.getElementById('vc-chatbot-close');
    const panel = document.getElementById('vc-chatbot-panel');
    const messagesEl = document.getElementById('vc-chatbot-messages');
    const form = document.getElementById('vc-chatbot-form');
    const input = document.getElementById('vc-chatbot-input');
    const csrfToken = document.querySelector('#vc-chatbot-csrf [name=csrfmiddlewaretoken]')?.value;

    function escapeHtml(str) {
        const div = document.createElement('div');
        div.textContent = str ?? '';
        return div.innerHTML;
    }

    function appendBubble(text, isUser, recs) {
        const div = document.createElement('div');
        div.className = `vc-chat-msg ${isUser ? 'vc-chat-user ms-auto' : 'vc-chat-bot'} mb-2`;
        let html = `<div>${escapeHtml(text)}</div>`;
        if (recs && recs.length) {
            html += '<div class="d-grid gap-1 mt-2">';
            recs.forEach((r) => {
                html += `<a href="${escapeHtml(r.url)}" class="d-block p-2 rounded bg-white border text-decoration-none text-dark" style="font-size: 0.75rem;">
                    <div class="fw-bold text-primary">${escapeHtml(r.title)}</div>
                    <div class="text-muted">${escapeHtml(r.date)} • ${escapeHtml(r.zone)}</div>
                </a>`;
            });
            html += '</div>';
        }
        div.innerHTML = html;
        messagesEl.appendChild(div);
        messagesEl.scrollTop = messagesEl.scrollHeight;
    }

    async function ask(text) {
        if (!text.trim()) return;
        appendBubble(text, true);
        input.value = '';
        try {
            const res = await fetch(askUrl, {
                method: 'POST',
                headers: {
                    'Content-Type': 'application/json',
                    'X-CSRFToken': csrfToken,
                },
                body: JSON.stringify({ message: text }),
            });
            const data = await res.json();
            appendBubble(data.reply || 'Here is what I found:', false, data.recommendations || []);
        } catch (err) {
            appendBubble('Could not reach the assistant right now.', false);
        }
    }

    toggleBtn?.addEventListener('click', () => panel.classList.toggle('d-none'));
    closeBtn?.addEventListener('click', () => panel.classList.add('d-none'));
    form?.addEventListener('submit', (e) => {
        e.preventDefault();
        ask(input.value);
    });
    document.querySelectorAll('.js-widget-chip').forEach((btn) => {
        btn.addEventListener('click', () => ask(btn.textContent));
    });
})();
