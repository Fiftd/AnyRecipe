// AnyRecipe 화면 동작
//  A. AI Agent 설정 (오른쪽 상단 탭): ① API 키 입력·기억  ② 모델 불러오기·선택
//  B. 설정이 비어 있으면 네비게이션 아래 안내 배너 표시
//  C. 분석 실행 → 2초마다 진행 상황 조회 → 결과 그리기
const $ = (id) => document.getElementById(id);
const KEY_STORE = 'anyrecipe.apiKey';   // 키 (기억하기를 체크했을 때만)
const MODEL_STORE = 'anyrecipe.model';  // 선택한 모델

// 브라우저 저장소는 일부 환경에서 막혀 있을 수 있어 try/catch 로 감쌈
const store = {
  get: (k) => { try { return localStorage.getItem(k) || ''; } catch { return ''; } },
  set: (k, v) => { try { v ? localStorage.setItem(k, v) : localStorage.removeItem(k); } catch {} },
};

// ================= A. AI Agent 설정 =================
const apiKey = () => $('key').value.trim();
const model = () => $('model').value;

// 저장된 값 불러오기
$('key').value = store.get(KEY_STORE);
$('remember').checked = !!store.get(KEY_STORE);
if (store.get(MODEL_STORE)) {
  const m = store.get(MODEL_STORE);
  $('model').innerHTML = `<option value="${m}">${m}</option>`;
}

// 패널 열기/닫기
function openPanel(tab) {
  $('agentPanel').hidden = false;
  $('agentTab').setAttribute('aria-expanded', 'true');
  if (tab) showTab(tab);
}
function closePanel() { $('agentPanel').hidden = true; $('agentTab').setAttribute('aria-expanded', 'false'); }
$('agentTab').onclick = () => ($('agentPanel').hidden ? openPanel() : closePanel());
$('openSetup').onclick = () => openPanel(apiKey() ? 'model' : 'key');
document.addEventListener('click', (e) => {         // 패널 바깥을 누르면 닫기
  if (!$('agentPanel').hidden && !$('agentPanel').contains(e.target) &&
      !$('agentTab').contains(e.target) && !$('openSetup').contains(e.target)) closePanel();
});

// 내부 탭 (1. API 키 / 2. 모델 선택)
function showTab(name) {
  document.querySelectorAll('.tab').forEach(t => t.classList.toggle('active', t.dataset.tab === name));
  document.querySelectorAll('.tab-body').forEach(b => (b.hidden = b.dataset.body !== name));
}
document.querySelectorAll('.tab').forEach(t => (t.onclick = () => showTab(t.dataset.tab)));

// ① API 키
$('toggleKey').onclick = () => {
  const show = $('key').type === 'password';
  $('key').type = show ? 'text' : 'password';
  $('toggleKey').textContent = show ? '숨기기' : '보기';
};
$('key').oninput = () => { if ($('remember').checked) store.set(KEY_STORE, apiKey()); refresh(); };
$('remember').onchange = () => store.set(KEY_STORE, $('remember').checked ? apiKey() : '');
$('forget').onclick = () => {
  store.set(KEY_STORE, ''); $('remember').checked = false; $('key').value = '';
  agentMsg('저장된 키를 삭제했어요.'); refresh();
};
$('toModel').onclick = () => { showTab('model'); loadModels(); };

// ② 모델
async function loadModels() {
  if (!apiKey()) { showTab('key'); return agentMsg('먼저 API 키를 입력해 주세요.', true); }
  agentMsg('모델 목록을 불러오는 중...');
  try {
    const { models, recommended } = await api('/api/models');
    const keep = models.includes(model()) ? model() : recommended;   // 전에 고른 모델 유지
    $('model').innerHTML = models.map(m =>
      `<option value="${m}">${m}${m === recommended ? '  (추천)' : ''}</option>`).join('');
    $('model').value = keep;
    store.set(MODEL_STORE, keep);
    agentMsg(`키 확인 완료! 사용 가능한 모델 ${models.length}개`);
  } catch (e) { agentMsg(e.message, true); }
  refresh();
}
$('loadModels').onclick = loadModels;
$('model').onchange = () => { store.set(MODEL_STORE, model()); refresh(); };
$('done').onclick = () => { if (refresh()) closePanel(); else agentMsg('API 키와 모델을 모두 설정해 주세요.', true); };

function agentMsg(text, bad = false) { $('agentMsg').textContent = text; $('agentMsg').classList.toggle('bad', bad); }

// ================= B. 설정 상태 표시 =================
// 키와 모델이 다 있으면 true. 네비게이션 점 색·배너를 갱신
function refresh() {
  const missing = [!apiKey() && 'API 키 입력', !model() && '모델 선택'].filter(Boolean);
  const ready = missing.length === 0;
  $('agentDot').classList.toggle('ok', ready);
  $('agentModel').textContent = ready ? model() : '설정 필요';
  $('setupBanner').hidden = ready;
  $('missing').textContent = missing.join(', ');
  return ready;
}
refresh();

// ================= C. 분석 실행 =================
const setStatus = (text, bad = false) => { $('status').textContent = text; $('status').classList.toggle('bad', bad); };

async function api(path, options = {}) {
  const res = await fetch(path, {
    headers: { 'Content-Type': 'application/json', 'X-Api-Key': apiKey() }, ...options });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(data.detail || `요청 실패 (${res.status})`);
  return data;
}

$('run').onclick = async () => {
  if (!refresh()) { setStatus('먼저 오른쪽 위 AI Agent에서 API 키와 모델을 설정해 주세요.', true); return openPanel(apiKey() ? 'model' : 'key'); }
  if (!$('url').value.trim()) return setStatus('유튜브 주소를 입력해 주세요.', true);
  $('run').disabled = true; $('log').innerHTML = ''; $('result').hidden = true; activeDeck = null;
  setStatus('분석을 시작합니다...');
  try {
    const { id } = await api('/api/jobs', { method: 'POST',
      body: JSON.stringify({ url: $('url').value.trim(), model: model(), agent: $('useAgent').checked }) });
    poll(id);
  } catch (e) { setStatus(e.message, true); $('run').disabled = false; }
};

async function poll(id) {
  const job = await api(`/api/jobs/${id}`);
  $('log').innerHTML = job.log.map(l => `<li>${escapeHtml(l)}</li>`).join('');
  if (job.status === 'running') { setStatus('AI가 작업 중이에요...'); return setTimeout(() => poll(id), 2000); }
  $('run').disabled = false;
  if (job.status === 'error') return setStatus(job.error, true);
  try {
    render(job);
    setStatus('레시피가 완성됐어요!');
  } catch (e) {   // 결과를 그리다 오류가 나도 원인을 보여 주기 (조용히 사라지지 않게)
    console.error(e);
    setStatus('결과를 표시하지 못했어요. 서버를 껐다 켠 뒤(Ctrl+C → 다시 실행) 새로고침해 주세요. (' + e.message + ')', true);
  }
}

// ================= 결과 그리기 =================
const escapeHtml = (s) => String(s ?? '').replace(/[&<>"']/g, c =>
  ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const toSec = (mmss) => mmss.split(':').map(Number).reduce((a, b) => a * 60 + b, 0);

function render(job) {
  const { book, usage, video_id } = job;
  const photos = job.photos || [];
  // enablejsapi=1 → 페이지를 새로 불러오지 않고 원하는 시점으로 이동(seekTo) 가능
  const player = `<iframe id="player" src="https://www.youtube.com/embed/${video_id}?enablejsapi=1" allow="autoplay" allowfullscreen></iframe>`;
  const decks = book.recipes.map((r, ri) => deckHtml(r, ri, photos[ri] || [])).join('');
  const warnings = (book.warnings || []).length
    ? `<ul class="warn">${(book.warnings || []).map(w => `<li>⚠ ${escapeHtml(w)}</li>`).join('')}</ul>` : '';
  // Agent 가 다시 본 구간 기록 (어떤 판단을 했는지 보여 주기)
  const agent = job.tools ? `
    <details class="agent-log"><summary>🤖 AI Agent 재확인 기록 — 문제 ${job.issues.length}개 발견, 재확인 ${job.tools.length}회</summary>
      ${job.issues.length ? `<p class="hint">초안에서 찾은 문제: ${job.issues.map(escapeHtml).join(' / ')}</p>` : ''}
      <ol>${job.tools.map(t => `<li><button class="time" data-t="${toSec(t.start || '0:0')}">${escapeHtml(t.range || t.start)}</button>
        <b>${escapeHtml(t.question)}</b><p>${escapeHtml(t.answer || t.error)}</p></li>`).join('')}</ol>
    </details>` : '';
  const cost = usage ? `<p class="hint">토큰: 입력 ${usage.input.toLocaleString()} · 출력 ${usage.output.toLocaleString()}`
    + (usage.usd != null ? ` · 예상 비용 $${usage.usd} (무료 등급은 0원)` : '') + '</p>' : '';
  $('result').innerHTML = player + decks + warnings + agent + cost;
  $('result').hidden = false;
  document.querySelectorAll('.deck').forEach(setupDeck);
  document.querySelectorAll('.time').forEach(b => b.onclick = () => seek(+b.dataset.t));
}

// 영상 이동: 유튜브 플레이어에 seekTo 명령 보내기
function seek(sec) {
  const win = $('player').contentWindow;
  const cmd = (func, args = []) => win.postMessage(JSON.stringify({ event: 'command', func, args }), '*');
  cmd('seekTo', [sec, true]); cmd('playVideo');
  $('player').scrollIntoView({ behavior: 'smooth', block: 'center' });
}

// ---------- 슬라이드 카드 ----------
// 0번 = 재료·손질, 1번부터 = 실제 사진 + 조리 설명
function deckHtml(r, ri, photos) {
  const prep = `
    <div class="slide prep-slide">
      <div class="prep-col"><h3>재료 <small>${escapeHtml(r.servings)}</small></h3>
        <ul>${r.ingredients.map(i => `<li><b>${escapeHtml(i.name)}</b> ${escapeHtml(i.amount)}</li>`).join('')}</ul></div>
      <div class="prep-col"><h3>손질</h3>
        ${(r.prep || []).length ? `<ol>${r.prep.map(p => `<li>${escapeHtml(p)}</li>`).join('')}</ol>` : '<p class="hint">별도 손질 없음</p>'}
        ${r.tips ? `<p class="tips">💡 ${escapeHtml(r.tips)}</p>` : ''}</div>
    </div>`;
  const steps = r.steps.map((s, i) => `
    <div class="slide step-slide">
      ${photos[i] ? `<img src="${photos[i]}" alt="${escapeHtml(s.title)} 장면" loading="lazy">` : '<div class="no-photo">사진 없음</div>'}
      <div class="step-text">
        <span class="step-no">${i + 1}단계</span>
        <h3>${escapeHtml(s.title)}</h3>
        <p>${escapeHtml(s.description)}</p>
        <button class="time" data-t="${toSec(s.start)}">▶ 영상 ${escapeHtml(s.start)}부터 보기</button>
      </div>
    </div>`).join('');
  const thumbs = [`<button class="thumb" data-i="0"><span>0</span>재료·손질</button>`]
    .concat(r.steps.map((s, i) => `<button class="thumb" data-i="${i + 1}" data-t="${toSec(s.start)}">
      ${photos[i] ? `<img src="${photos[i]}" alt="">` : ''}<span>${i + 1}</span>${escapeHtml(s.title)}</button>`)).join('');
  return `
    <article class="deck" tabindex="0" aria-label="${escapeHtml(r.title)} 레시피 슬라이드">
      <header class="deck-head"><h2>${escapeHtml(r.title)}</h2><span class="counter"></span></header>
      <div class="viewport">
        <button class="nav-btn prev" aria-label="이전">‹</button>
        <div class="track">${prep}${steps}</div>
        <button class="nav-btn next" aria-label="다음">›</button>
      </div>
      <div class="thumbs">${thumbs}</div>
    </article>`;
}

let activeDeck = null;   // 키보드 ← → 가 움직일 슬라이드
function setupDeck(deck) {
  const track = deck.querySelector('.track');
  const total = track.children.length;
  let index = 0, wheelLock = false;
  const go = (i) => {
    index = Math.max(0, Math.min(total - 1, i));
    track.style.transform = `translateX(-${index * 100}%)`;
    deck.querySelector('.counter').textContent = index === 0 ? `재료·손질 · 전체 ${total - 1}단계` : `${index} / ${total - 1}단계`;
    deck.querySelectorAll('.thumb').forEach(t => t.classList.toggle('active', +t.dataset.i === index));
    deck.querySelector('.thumb.active')?.scrollIntoView({ block: 'nearest', inline: 'nearest', behavior: 'smooth' });
    deck.querySelector('.prev').disabled = index === 0;
    deck.querySelector('.next').disabled = index === total - 1;
  };
  deck.go = (step) => go(index + step);
  deck.querySelector('.prev').onclick = () => deck.go(-1);
  deck.querySelector('.next').onclick = () => deck.go(1);
  // 아래 썸네일: 해당 단계로 이동 + 영상도 그 시점으로
  deck.querySelectorAll('.thumb').forEach(t => t.onclick = () => { go(+t.dataset.i); if (t.dataset.t) seek(+t.dataset.t); });
  // 슬라이드 위 마우스 휠: 한 번에 한 장씩 (0.5초 잠금)
  deck.querySelector('.viewport').addEventListener('wheel', (e) => {
    if (Math.abs(e.deltaY) + Math.abs(e.deltaX) < 10) return;
    e.preventDefault();
    if (wheelLock) return;
    wheelLock = true; setTimeout(() => (wheelLock = false), 500);
    deck.go((e.deltaY || e.deltaX) > 0 ? 1 : -1);
  }, { passive: false });
  deck.addEventListener('pointerenter', () => (activeDeck = deck));
  deck.addEventListener('focusin', () => (activeDeck = deck));
  activeDeck = activeDeck || deck;
  go(0);
}
// 키보드 ← → : 입력창에 글을 쓰는 중이 아닐 때만
document.addEventListener('keydown', (e) => {
  if (!activeDeck || /INPUT|SELECT|TEXTAREA/.test(document.activeElement.tagName)) return;
  if (e.key === 'ArrowRight') activeDeck.go(1);
  if (e.key === 'ArrowLeft') activeDeck.go(-1);
});
