/**
 * AI Triage — Web Interface
 */

// === State ===
let investigations = [];
let currentFilter = { severity: '', status: '', service: '' };
let autoRefreshInterval = null;

// === Init ===
document.addEventListener('DOMContentLoaded', () => {
    initNavigation();
    initFilters();
    initTestAlertForm();
    initSettingsForm();
    initDetailModal();
    initKonamiCode();
    initFooterClock();

    loadInvestigations();
    startAutoRefresh();
});

// === Navigation ===
function initNavigation() {
    document.querySelectorAll('.nav-btn').forEach(btn => {
        btn.addEventListener('click', () => {
            const tab = btn.dataset.tab;
            switchTab(tab);
        });
    });
}

function switchTab(tabName) {
    document.querySelectorAll('.nav-btn').forEach(b => b.classList.remove('active'));
    document.querySelectorAll('.tab-content').forEach(t => t.classList.remove('active'));

    document.querySelector(`[data-tab="${tabName}"]`).classList.add('active');
    document.getElementById(`tab-${tabName}`).classList.add('active');

    if (tabName === 'investigations') {
        loadInvestigations();
    } else if (tabName === 'settings') {
        loadConfig();
    }
}

// === Investigations ===
async function loadInvestigations() {
    try {
        const resp = await fetch('/api/investigations?limit=50');
        const data = await resp.json();
        investigations = data.investigations;
        renderInvestigations();
    } catch (err) {
        console.error('Failed to load investigations:', err);
        updateStatus(false);
    }
}

function renderInvestigations() {
    const tbody = document.getElementById('investigationsBody');
    const emptyState = document.getElementById('emptyState');
    const table = document.getElementById('investigationsTable');

    const filtered = investigations.filter(inv => {
        if (currentFilter.severity && inv.alert_data.severity !== currentFilter.severity) return false;
        if (currentFilter.status && inv.status !== currentFilter.status) return false;
        if (currentFilter.service && !inv.alert_data.service?.toLowerCase().includes(currentFilter.service.toLowerCase())) return false;
        return true;
    });

    if (filtered.length === 0) {
        table.style.display = 'none';
        emptyState.style.display = 'block';
        return;
    }

    table.style.display = '';
    emptyState.style.display = 'none';

    tbody.innerHTML = filtered.map(inv => {
        const date = new Date(inv.created_at).toLocaleString('ru-RU', {
            day: '2-digit', month: '2-digit',
            hour: '2-digit', minute: '2-digit'
        });
        const severity = inv.alert_data.severity || 'info';
        const service = inv.alert_data.service || '—';
        const alertName = inv.alert_data.alertname || '—';
        const statusLabel = {
            completed: 'Завершено',
            processing: 'В процессе',
            pending: 'Ожидание',
            failed: 'Ошибка'
        }[inv.status] || inv.status;

        return `
            <tr>
                <td class="text-muted">${date}</td>
                <td><span class="truncate">${escapeHtml(service)}</span></td>
                <td><span class="truncate">${escapeHtml(alertName)}</span></td>
                <td><span class="badge badge-${severity}">${severity}</span></td>
                <td><span class="badge badge-${inv.status}">${statusLabel}</span></td>
                <td>
                    <button class="btn btn-sm btn-secondary" onclick="viewInvestigation('${inv.id}')">
                        Подробнее
                    </button>
                </td>
            </tr>
        `;
    }).join('');

    updateStatus(true);
}

function initFilters() {
    document.getElementById('filterSeverity').addEventListener('change', (e) => {
        currentFilter.severity = e.target.value;
        renderInvestigations();
    });

    document.getElementById('filterStatus').addEventListener('change', (e) => {
        currentFilter.status = e.target.value;
        renderInvestigations();
    });

    document.getElementById('filterService').addEventListener('input', (e) => {
        currentFilter.service = e.target.value;
        renderInvestigations();
    });

    document.getElementById('refreshBtn').addEventListener('click', () => {
        loadInvestigations();
    });
}

// === Investigation Detail ===
function initDetailModal() {
    document.getElementById('detailClose').addEventListener('click', closeDetailModal);
    document.querySelector('.modal-overlay').addEventListener('click', closeDetailModal);
    document.addEventListener('keydown', (e) => {
        if (e.key === 'Escape') closeDetailModal();
    });
}

async function viewInvestigation(id) {
    try {
        const resp = await fetch(`/api/investigations/${id}`);
        if (!resp.ok) throw new Error('Not found');
        const inv = await resp.json();
        renderDetail(inv);
        openDetailModal();
    } catch (err) {
        console.error('Failed to load investigation:', err);
    }
}

function renderDetail(inv) {
    document.getElementById('detailId').textContent = inv.id.slice(0, 8);

    const body = document.getElementById('detailBody');
    const date = new Date(inv.created_at).toLocaleString('ru-RU');
    const severity = inv.alert_data.severity || 'info';

    let stepsHtml = '';
    if (inv.steps && inv.steps.length > 0) {
        stepsHtml = inv.steps.map((step, i) => `
            <div class="detail-step">
                <div class="detail-step-header">
                    <span class="detail-step-tool">🔧 ${escapeHtml(step.tool_name)}</span>
                    <span class="detail-step-time">${new Date(step.timestamp).toLocaleTimeString('ru-RU')}</span>
                </div>
                <div class="detail-step-args">${escapeHtml(JSON.stringify(step.arguments, null, 2))}</div>
                <div class="detail-step-result">${escapeHtml(step.result)}</div>
            </div>
        `).join('');
    } else {
        stepsHtml = '<p class="text-muted">Шаги рассуждений отсутствуют</p>';
    }

    body.innerHTML = `
        <div class="detail-section">
            <div class="detail-section-title">
                <span>📡</span> Исходный алерт
                <span class="badge badge-${severity}" style="margin-left:auto;">${severity}</span>
            </div>
            <div class="detail-json">${escapeHtml(JSON.stringify(inv.alert_data, null, 2))}</div>
        </div>

        <div class="detail-section">
            <div class="detail-section-title">
                <span>🧠</span> Ход рассуждений агента
                <span class="text-muted" style="font-weight:400;text-transform:none;">(${inv.steps?.length || 0} шагов)</span>
            </div>
            <div class="detail-steps">${stepsHtml}</div>
        </div>

        <div class="detail-section">
            <div class="detail-section-title"><span>📝</span> Итоговый отчёт</div>
            <div class="detail-report">${inv.report ? escapeHtml(inv.report) : '<span class="text-muted">Расследование ещё не завершено...</span>'}</div>
        </div>

        <div class="detail-section">
            <div class="detail-section-title"><span>🕐</span> Информация</div>
            <div class="detail-json">ID: ${inv.id}\nСоздано: ${date}\nСтатус: ${inv.status}${inv.error ? '\nОшибка: ' + inv.error : ''}</div>
        </div>

        <div class="detail-actions">
            <button class="btn btn-secondary" onclick="exportMarkdown('${inv.id}')">
                <span>📄</span> Экспорт Markdown
            </button>
            <button class="btn btn-secondary" onclick="exportPDF('${inv.id}')">
                <span>📑</span> Экспорт PDF
            </button>
        </div>
    `;
}

function openDetailModal() {
    document.getElementById('detailModal').classList.add('active');
    document.body.style.overflow = 'hidden';
}

function closeDetailModal() {
    document.getElementById('detailModal').classList.remove('active');
    document.body.style.overflow = '';
}

// === Export ===
function exportMarkdown(id) {
    const inv = investigations.find(i => i.id === id) || {};
    // Fetch full data
    fetch(`/api/investigations/${id}`)
        .then(r => r.json())
        .then(full => {
            const date = new Date(full.created_at).toLocaleString('ru-RU');
            let md = `# AI Triage — Отчёт расследования\n\n`;
            md += `**ID:** ${full.id}\n`;
            md += `**Дата:** ${date}\n`;
            md += `**Статус:** ${full.status}\n\n`;
            md += `## Исходный алерт\n\n\`\`\`json\n${JSON.stringify(full.alert_data, null, 2)}\n\`\`\`\n\n`;

            if (full.steps && full.steps.length > 0) {
                md += `## Ход рассуждений\n\n`;
                full.steps.forEach((step, i) => {
                    md += `### Шаг ${i + 1}: ${step.tool_name}\n\n`;
                    md += `**Аргументы:**\n\`\`\`json\n${JSON.stringify(step.arguments, null, 2)}\n\`\`\`\n\n`;
                    md += `**Результат:**\n\`\`\`\n${step.result}\n\`\`\`\n\n`;
                });
            }

            md += `## Итоговый отчёт\n\n${full.report || 'Нет данных'}\n`;

            downloadFile(md, `triage-${full.id.slice(0, 8)}.md`, 'text/markdown');
        });
}

function exportPDF(id) {
    window.open(`/api/export/pdf/${id}`, '_blank');
}

function downloadFile(content, filename, mimeType) {
    const blob = new Blob([content], { type: mimeType });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = filename;
    a.click();
    URL.revokeObjectURL(url);
}

// === Test Alert Form ===
function initTestAlertForm() {
    const form = document.getElementById('testAlertForm');

    form.addEventListener('submit', async (e) => {
        e.preventDefault();
        clearErrors();

        const alertName = document.getElementById('alertName').value.trim();
        const service = document.getElementById('alertService').value.trim();

        if (!alertName) {
            showFieldError('errorAlertName', 'Укажите название алерта');
            return;
        }
        if (!service) {
            showFieldError('errorAlertService', 'Укажите имя сервиса');
            return;
        }

        const btn = document.getElementById('sendAlertBtn');
        btn.disabled = true;
        btn.innerHTML = '<span>⏳</span> Отправка...';

        try {
            const resp = await fetch('/api/test-alert', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({
                    alertname: alertName,
                    service: service,
                    severity: document.getElementById('alertSeverity').value,
                    description: document.getElementById('alertDescription').value
                })
            });

            if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
            const data = await resp.json();

            document.getElementById('alertResultId').textContent = data.investigation_id;
            document.getElementById('alertResult').style.display = 'block';
            document.getElementById('viewResultBtn').onclick = () => {
                viewInvestigation(data.investigation_id);
            };

            // Refresh list
            setTimeout(loadInvestigations, 2000);

        } catch (err) {
            alert(`Ошибка отправки: ${err.message}`);
        } finally {
            btn.disabled = false;
            btn.innerHTML = '<span>🚀</span> Отправить алерт';
        }
    });
}

// === Settings ===
function initSettingsForm() {
    const tempSlider = document.getElementById('cfgTemp');
    const tempValue = document.getElementById('cfgTempValue');

    tempSlider.addEventListener('input', () => {
        tempValue.textContent = tempSlider.value;
    });

    document.getElementById('settingsForm').addEventListener('submit', async (e) => {
        e.preventDefault();
        clearErrors();

        const mcpUrl = document.getElementById('cfgMcpUrl').value.trim();
        if (mcpUrl && !isValidUrl(mcpUrl)) {
            showFieldError('errorMcpUrl', 'Введите корректный URL');
            return;
        }

        const btn = document.getElementById('saveSettingsBtn');
        btn.disabled = true;
        btn.innerHTML = '<span>⏳</span> Сохранение...';

        try {
            const resp = await fetch('/api/config', {
                method: 'PUT',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({
                    mcp_server_url: mcpUrl || undefined,
                    model_name: document.getElementById('cfgModel').value.trim() || undefined,
                    temperature: parseFloat(tempSlider.value)
                })
            });

            const data = await resp.json();
            if (!resp.ok) throw new Error(data.detail || 'Unknown error');

            const saved = document.getElementById('settingsSaved');
            saved.style.display = 'block';
            setTimeout(() => saved.style.display = 'none', 3000);

        } catch (err) {
            alert(`Ошибка сохранения: ${err.message}`);
        } finally {
            btn.disabled = false;
            btn.innerHTML = '<span>💾</span> Сохранить';
        }
    });

    document.getElementById('resetSettingsBtn').addEventListener('click', () => {
        loadConfig();
    });
}

async function loadConfig() {
    try {
        const resp = await fetch('/api/config');
        const cfg = await resp.json();

        document.getElementById('cfgMcpUrl').value = cfg.mcp_server_url || '';
        document.getElementById('cfgTgToken').value = cfg.telegram_bot_token || '';
        document.getElementById('cfgTgChatId').value = cfg.telegram_chat_id || '';
        document.getElementById('cfgModel').value = cfg.model_name || '';
        document.getElementById('cfgTemp').value = cfg.temperature ?? 0.1;
        document.getElementById('cfgTempValue').textContent = cfg.temperature ?? 0.1;
    } catch (err) {
        console.error('Failed to load config:', err);
    }
}

// === Konami Code Easter Egg ===
function initKonamiCode() {
    const konamiSequence = [
        'ArrowUp', 'ArrowUp', 'ArrowDown', 'ArrowDown',
        'ArrowLeft', 'ArrowRight', 'ArrowLeft', 'ArrowRight',
        'KeyB', 'KeyA'
    ];
    let konamiIndex = 0;
    let retroActive = false;

    document.addEventListener('keydown', (e) => {
        // Konami Code
        if (e.code === konamiSequence[konamiIndex]) {
            konamiIndex++;
            if (konamiIndex === konamiSequence.length) {
                toggleRetroMode();
                konamiIndex = 0;
            }
        } else {
            konamiIndex = 0;
            if (e.code === konamiSequence[0]) konamiIndex = 1;
        }

        // ESC to exit retro mode
        if (e.key === 'Escape' && retroActive) {
            toggleRetroMode();
        }
    });

    function toggleRetroMode() {
        retroActive = !retroActive;
        document.getElementById('retroOverlay').style.display = retroActive ? 'flex' : 'none';
    }
}

// === Footer Clock ===
function initFooterClock() {
    function updateClock() {
        const now = new Date();
        document.getElementById('footerTime').textContent =
            now.toLocaleTimeString('ru-RU', { hour: '2-digit', minute: '2-digit', second: '2-digit' });
    }
    updateClock();
    setInterval(updateClock, 1000);
}

// === Auto Refresh ===
function startAutoRefresh() {
    autoRefreshInterval = setInterval(() => {
        const activeTab = document.querySelector('.tab-content.active');
        if (activeTab && activeTab.id === 'tab-investigations') {
            loadInvestigations();
        }
    }, 10000);
}

// === Helpers ===
function updateStatus(online) {
    const indicator = document.getElementById('statusIndicator');
    const dot = indicator.querySelector('.status-dot');
    const text = indicator.querySelector('.status-text');

    if (online) {
        dot.style.background = 'var(--accent-green)';
        dot.style.boxShadow = '0 0 6px var(--accent-green)';
        text.textContent = 'Подключено';
    } else {
        dot.style.background = 'var(--accent-red)';
        dot.style.boxShadow = '0 0 6px var(--accent-red)';
        text.textContent = 'Нет связи';
    }
}

function showFieldError(elementId, message) {
    const el = document.getElementById(elementId);
    if (el) {
        el.textContent = message;
        el.classList.add('visible');
    }
}

function clearErrors() {
    document.querySelectorAll('.form-error').forEach(el => {
        el.classList.remove('visible');
        el.textContent = '';
    });
}

function escapeHtml(str) {
    if (!str) return '';
    const div = document.createElement('div');
    div.textContent = str;
    return div.innerHTML;
}

function isValidUrl(string) {
    try {
        new URL(string);
        return true;
    } catch {
        return false;
    }
}
