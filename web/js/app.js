let items = [];
document.addEventListener('DOMContentLoaded', () => {
    loadStock();
    loadVarianceHistory();
    document.getElementById('burn-form').addEventListener('submit', handleBurn);
    document.getElementById('count-form').addEventListener('submit', handleCount);
    setInterval(loadStock, 10000);
});

function showTab(tabName, btn) {
    document.querySelectorAll('.tab-content').forEach(t => t.classList.remove('active'));
    document.querySelectorAll('.tab-btn').forEach(b => b.classList.remove('active'));
    document.getElementById(tabName + '-tab').classList.add('active');
    btn.classList.add('active');
    if (tabName === 'stock') loadStock();
    if (tabName === 'variance') loadVarianceHistory();
}

async function loadStock() {
    try {
        const res = await fetch('/api/v1/stock');
        items = await res.json();
        document.getElementById('stock-list').innerHTML = items.map(item => `
            <div class="stock-item ${item.is_low ? 'low' : 'ok'}">
                <div class="item-info"><h3>${item.name}</h3>
                <div class="item-meta">Par Level: ${item.par_level} ${item.unit}</div></div>
                <div class="item-stock"><div class="stock-number">${item.stock}</div>
                <div class="stock-label">${item.unit}</div>
                <span class="status-badge ${item.is_low ? 'low' : 'ok'}">${item.status}</span></div>
            </div>`).join('');
        updateDropdowns();
    } catch (e) { console.error('Stock load failed:', e); }
}

function updateDropdowns() {
    const opts = items.map(i => `<option value="${i.id}">${i.name} (${i.stock} ${i.unit})</option>`).join('');
    document.getElementById('burn-item').innerHTML = opts;
    document.getElementById('count-item').innerHTML = opts;
}

async function handleBurn(e) {
    e.preventDefault();
    const item_id = parseInt(document.getElementById('burn-item').value);
    const quantity = parseFloat(document.getElementById('burn-qty').value);
    const ticket_id = document.getElementById('burn-ticket').value;
    const rd = document.getElementById('burn-result');
    rd.innerHTML = '<div class="alert">Processing...</div>';
    try {
        const res = await fetch('/api/v1/burn', {
            method: 'POST', headers: {'Content-Type': 'application/json'},
            body: JSON.stringify({item_id, quantity, ticket_id})});
        const result = await res.json();
        if (res.ok) {
            rd.innerHTML = `<div class="alert success">OK: ${result.message}<br><small>UUID: ${result.burn_uuid}</small></div>`;
            loadStock();
            document.getElementById('burn-form').reset();
        } else { throw new Error(result.detail || 'Burn failed'); }
    } catch (e) { rd.innerHTML = `<div class="alert error">FAIL: ${e.message}</div>`; }
}

async function handleCount(e) {
    e.preventDefault();
    const item_id = parseInt(document.getElementById('count-item').value);
    const actual_qty = parseFloat(document.getElementById('count-qty').value);
    const notes = document.getElementById('count-notes').value;
    const rd = document.getElementById('count-result');
    rd.innerHTML = '<div class="alert">Processing...</div>';
    try {
        const res = await fetch('/api/v1/count', {
            method: 'POST', headers: {'Content-Type': 'application/json'},
            body: JSON.stringify({item_id, actual_qty, notes})});
        const result = await res.json();
        if (res.ok) {
            const ex = !result.within_tolerance;
            rd.innerHTML = `<div class="alert ${ex ? 'warning' : 'success'}">${ex ? 'WARNING' : 'OK'} Variance: ${result.variance_percent}%<br>Theoretical: ${result.theoretical} | Actual: ${result.actual}${result.alert ? '<br><strong>' + result.alert + '</strong>' : ''}</div>`;
            loadStock();
            loadVarianceHistory();
        } else { throw new Error(result.detail || 'Count failed'); }
    } catch (e) { rd.innerHTML = `<div class="alert error">FAIL: ${e.message}</div>`; }
}

async function loadVarianceHistory() {
    try {
        const res = await fetch('/api/v1/variance-history?limit=20');
        const history = await res.json();
        const c = document.getElementById('variance-list');
        if (!history.length) { c.innerHTML = '<div class="loading">No variance records yet</div>'; return; }
        c.innerHTML = history.map(r => `
            <div class="variance-item ${r.variance_percent > 4 ? 'exceeded' : 'ok'}">
                <div><strong>${r.name}</strong>
                <div style="color:#64748b;font-size:0.9rem;">${new Date(r.timestamp).toLocaleString()}${r.notes ? ' | ' + r.notes : ''}</div></div>
                <div class="variance-percent ${r.variance_percent > 4 ? 'exceeded' : ''}">${r.variance_percent}%</div>
            </div>`).join('');
    } catch (e) { console.error('Variance load failed:', e); }
}
