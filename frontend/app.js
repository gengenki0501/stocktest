const analyzeBtn = document.getElementById('analyze-btn');
const loader = document.getElementById('loader');
const resultsGrid = document.getElementById('results');
const errorMsg = document.getElementById('error-message');

const API_URL = 'http://127.0.0.1:8000/api/recommendations';

analyzeBtn.addEventListener('click', async () => {
    // UI Update
    analyzeBtn.disabled = true;
    loader.classList.remove('hidden');
    resultsGrid.classList.add('hidden');
    resultsGrid.innerHTML = '';
    errorMsg.classList.add('hidden');

    try {
        const response = await fetch(API_URL);
        if (!response.ok) throw new Error('APIリクエストに失敗しました');
        
        const json = await response.json();
        
        if (json.status === 'loading') {
            showError('現在約500銘柄のデータを一括で取得・分析しています。数十秒待ってから再度「分析を開始する」を押してください。');
            return;
        }
        
        if (json.data && json.data.length > 0) {
            renderResults(json.data);
            resultsGrid.classList.remove('hidden');
        } else {
            showError('現在、条件を満たす強い買いシグナルの銘柄は見つかりませんでした。');
        }
    } catch (err) {
        showError('サーバーに接続できません。バックエンドサーバーが起動しているか確認してください。');
        console.error(err);
    } finally {
        analyzeBtn.disabled = false;
        loader.classList.add('hidden');
    }
});

function renderResults(stocks) {
    stocks.forEach(stock => {
        const card = document.createElement('div');
        card.className = 'stock-card';
        
        const reasonsHtml = stock.reasons.map(r => `<li>${r}</li>`).join('');
        
        card.innerHTML = `
            <div class="stock-header">
                <div>
                    <h2 class="stock-name">${stock.name}</h2>
                    <span class="stock-ticker">${stock.ticker}</span>
                </div>
                <div class="stock-score">スコア: ${stock.score} / 10</div>
            </div>
            <div class="stock-price">
                ${stock.price.toLocaleString()} <span class="currency">JPY</span>
            </div>
            <div class="reasons">
                <div class="reasons-title">買いシグナル要因</div>
                <ul class="reasons-list">
                    ${reasonsHtml}
                </ul>
            </div>
        `;
        resultsGrid.appendChild(card);
    });
}

function showError(msg) {
    errorMsg.textContent = msg;
    errorMsg.classList.remove('hidden');
}
