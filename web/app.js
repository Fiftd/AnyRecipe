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
  $('logToggle').hidden = true; showLog(true);
  setStatus('분석을 시작합니다...');
  try {
    const { id } = await api('/api/jobs', { method: 'POST',
      body: JSON.stringify({ url: $('url').value.trim(), model: model(), agent: $('useAgent').checked }) });
    poll(id);
  } catch (e) { setStatus(e.message, true); $('run').disabled = false; }
};

// 진행 기록 접기/펼치기: 작업 중에는 펼쳐 두고, 끝나면 ▼ 버튼 뒤로 숨김
function showLog(open) {
  $('log').hidden = !open;
  $('logToggle').textContent = open ? '▲' : '▼';
  $('logToggle').setAttribute('aria-expanded', String(open));
}
$('logToggle').onclick = () => showLog($('log').hidden);

async function poll(id) {
  const job = await api(`/api/jobs/${id}`);
  $('log').innerHTML = job.log.map(l => `<li>${escapeHtml(l)}</li>`).join('');
  if (job.status === 'running') { setStatus('AI가 작업 중이에요...'); return setTimeout(() => poll(id), 2000); }
  $('run').disabled = false;
  $('logToggle').hidden = false;
  if (job.status === 'error') return setStatus(job.error, true);   // 오류일 때는 기록을 펼친 채로 둠
  showLog(false);
  try {
    render(job);
    setStatus('레시피가 완성됐어요! 저장된 레시피 탭에 3일간 보관돼요.');
    loadSaved();
  } catch (e) {   // 결과를 그리다 오류가 나도 원인을 보여 주기 (조용히 사라지지 않게)
    console.error(e);
    setStatus('결과를 표시하지 못했어요. 서버를 껐다 켠 뒤(Ctrl+C → 다시 실행) 새로고침해 주세요. (' + e.message + ')', true);
  }
}

// ================= 화면 전환 (레시피 만들기 / 저장된 레시피) =================
function showView(name) {
  $('makeView').hidden = name !== 'make';
  $('savedView').hidden = name !== 'saved';
  document.querySelectorAll('.nav-tab').forEach(t => t.classList.toggle('active', t.dataset.view === name));
  if (name === 'saved') loadSaved();
  window.scrollTo({ top: 0 });
}
document.querySelectorAll('.nav-tab').forEach(t => (t.onclick = () => showView(t.dataset.view)));

// ================= 저장된 레시피 =================
const leftText = (h) => h.favorite ? '★ 영구 보관' : h.hours_left >= 24 ? `${Math.ceil(h.hours_left / 24)}일 후 삭제` : `${h.hours_left}시간 후 삭제`;

async function loadSaved() {
  let items = [];
  try { items = await (await fetch('/api/saved')).json(); } catch {}
  $('savedCount').textContent = items.length || '';
  $('savedEmpty').hidden = items.length > 0;
  $('savedList').innerHTML = items.map(h => `
    <article class="saved-card ${h.favorite ? 'fav' : ''}">
      <button class="open" data-id="${h.id}">
        ${h.image ? `<img src="${h.image}" alt="">` : '<div class="no-photo">🍳</div>'}
        <b>${escapeHtml(h.title)}</b>
        <small>${escapeHtml(h.finished)} · ${h.agent ? 'Agent 재확인' : '1회 분석'}</small>
      </button>
      <div class="saved-foot">
        <span class="left ${h.favorite ? 'fav' : ''}">${leftText(h)}</span>
        <button class="star ${h.favorite ? 'on' : ''}" data-id="${h.id}" title="즐겨찾기 (영구 보관)">${h.favorite ? '★' : '☆'}</button>
        <button class="del" data-id="${h.id}" title="삭제">삭제</button>
      </div>
    </article>`).join('');
  document.querySelectorAll('.saved-card .open').forEach(b => b.onclick = () => openSaved(b.dataset.id));
  document.querySelectorAll('.saved-card .star').forEach(b => b.onclick = async () => {
    await setFavorite(b.dataset.id, !b.classList.contains('on')); loadSaved();
  });
  document.querySelectorAll('.saved-card .del').forEach(b => b.onclick = async () => {
    if (!confirm('이 레시피를 삭제할까요? 되돌릴 수 없어요.')) return;
    await fetch('/api/saved/' + b.dataset.id, { method: 'DELETE' }); loadSaved();
  });
}

async function setFavorite(id, on) {
  const res = await fetch(`/api/saved/${id}/favorite`, { method: 'POST',
    headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ favorite: on }) });
  return res.ok;
}

async function openSaved(id) {
  const res = await fetch('/api/jobs/' + id);
  if (!res.ok) { alert('레시피를 찾을 수 없어요. 보관 기간이 지나 삭제되었을 수 있어요.'); return loadSaved(); }
  const job = await res.json();
  showView('make');
  $('url').value = job.url || '';
  $('log').innerHTML = (job.log || []).map(l => `<li>${escapeHtml(l)}</li>`).join('');
  $('logToggle').hidden = !(job.log || []).length; showLog(false); activeDeck = null;
  try { render(job); setStatus(`저장된 레시피를 불러왔어요. (${job.finished || ''})`); }
  catch (e) { setStatus('저장된 결과를 표시하지 못했어요. (' + e.message + ')', true); }
}
loadSaved();   // 탭의 개수 표시용

// ================= 결과 그리기 =================
const escapeHtml = (s) => String(s ?? '').replace(/[&<>"']/g, c =>
  ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const toSec = (mmss) => mmss.split(':').map(Number).reduce((a, b) => a * 60 + b, 0);

function render(job) {
  const { book, usage, video_id } = job;
  const photos = job.photos || [];
  // enablejsapi=1 → 페이지를 새로 불러오지 않고 원하는 시점으로 이동(seekTo) 가능
  const edits = job.edits || [];
  // 편집 영상이 있으면 레시피마다 편집 영상을, 없으면 유튜브 원본을 보여 줌
  const player = edits.some(Boolean) ? '' :
    `<iframe id="player" src="https://www.youtube.com/embed/${video_id}?enablejsapi=1" allow="autoplay" allowfullscreen></iframe>`;
  const decks = book.recipes.map((r, ri) => deckHtml(r, ri, photos[ri] || [], edits[ri], video_id)).join('');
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
  const favBar = job.id && job.status === 'done' ? `
    <div class="fav-bar"><span id="favNote">${job.favorite ? '★ 즐겨찾기 — 영구 보관 중' : '이 레시피는 3일 후 자동 삭제돼요.'}</span>
      <button id="favBtn" class="ghost ${job.favorite ? 'on' : ''}" type="button">${job.favorite ? '★ 즐겨찾기 해제' : '☆ 즐겨찾기 (영구 보관)'}</button></div>` : '';
  $('result').innerHTML = favBar + player + decks + warnings + agent + cost;
  if (favBar) $('favBtn').onclick = async () => {
    const on = !job.favorite;
    if (await setFavorite(job.id, on)) { job.favorite = on; render(job); loadSaved(); }
  };
  $('result').hidden = false;
  document.querySelectorAll('.deck').forEach(setupDeck);
  // Agent 기록의 시간은 원본 기준이므로 유튜브 원본을 그 시점으로 새 탭에서 열기
  document.querySelectorAll('.agent-log .time').forEach(b => b.onclick = () =>
    window.open(`https://www.youtube.com/watch?v=${video_id}&t=${b.dataset.t}s`, '_blank', 'noopener'));
}

// 영상 이동: 유튜브 플레이어에 seekTo 명령 보내기
function seek(sec) {   // 유튜브 원본 플레이어 이동 (편집 영상이 없을 때)
  if (!$('player')) return;
  const win = $('player').contentWindow;
  const cmd = (func, args = []) => win.postMessage(JSON.stringify({ event: 'command', func, args }), '*');
  cmd('seekTo', [sec, true]); cmd('playVideo');
  $('player').scrollIntoView({ behavior: 'smooth', block: 'center' });
}

// ---------- 슬라이드 카드 ----------
// 0번 = 재료·손질, 1번부터 = 실제 사진 + 조리 설명
// 원본 시각 → 편집본 시각. 잘려 나간 부분이면 바로 다음 조각의 시작으로
function toEditTime(map, t) {
  for (const m of map) {
    if (t < m.src_start) return m.edit_start;
    if (t <= m.src_end) return m.edit_start + (t - m.src_start);
  }
  const last = map[map.length - 1];
  return last.edit_start + (last.src_end - last.src_start);
}
const mmss = (sec) => `${String(Math.floor(sec / 60)).padStart(2, '0')}:${String(Math.floor(sec % 60)).padStart(2, '0')}`;

function deckHtml(r, ri, photos, edit, videoId) {
  const n = r.steps.length;
  const editBox = edit ? `
    <div class="edit-box">
      <video class="edit-video" src="${edit.url}" controls preload="metadata" playsinline></video>
      <p class="hint">✂ 조리 장면만 이어 붙인 편집 영상 (${mmss(edit.duration)}, 원본에서 ${edit.map.length}개 구간)
        <a href="https://www.youtube.com/watch?v=${videoId}" target="_blank" rel="noopener">유튜브 원본 보기 ↗</a></p>
    </div>` : '';
  // 0단계: 재료는 눌러서 체크하는 목록 (재료를 꺼내 두며 하나씩 지우기)
  const prep = `
    <div class="slide prep-slide">
      <section class="prep-col">
        <h3>재료 <small>${escapeHtml(r.servings)}</small></h3>
        <ul class="checklist">${r.ingredients.map(x => `
          <li><label><input type="checkbox"><span class="name">${escapeHtml(x.name)}</span><span class="amt">${escapeHtml(x.amount)}</span></label></li>`).join('')}</ul>
      </section>
      <section class="prep-col">
        <h3>손질</h3>
        ${(r.prep || []).length ? `<ol class="prep-steps">${r.prep.map(p => `<li>${escapeHtml(p)}</li>`).join('')}</ol>` : '<p class="hint">따로 손질할 재료가 없어요.</p>'}
        ${r.tips ? `<p class="tips">💡 ${escapeHtml(r.tips)}</p>` : ''}
      </section>
    </div>`;
  // 1단계부터: 큰 실제 장면 사진 + 큰 단계 번호 + 설명
  const steps = r.steps.map((s, i) => `
    <div class="slide step-slide">
      <figure class="shot">
        ${photos[i] ? `<img src="${photos[i]}" alt="${escapeHtml(s.title)} 장면" loading="lazy">` : '<div class="no-photo">사진 없음</div>'}
      </figure>
      <div class="step-text">
        <p class="step-no"><span class="big">${i + 1}</span><span class="of">/ ${n}</span></p>
        <h3>${escapeHtml(s.title)}</h3>
        <p class="desc">${escapeHtml(s.description)}</p>
        <button class="time" data-t="${toSec(s.start)}">▶ 이 단계 영상 보기</button>
        <small class="src">원본 ${escapeHtml(s.start)}</small>
      </div>
    </div>`).join('');
  // 필름 스트립 썸네일
  const thumbs = [`<button class="thumb prep-thumb" data-i="0" aria-label="재료와 손질"><span class="tn">0</span><em>재료·손질</em></button>`]
    .concat(r.steps.map((s, i) => `<button class="thumb" data-i="${i + 1}" data-t="${toSec(s.start)}" aria-label="${i + 1}단계 ${escapeHtml(s.title)}">
      ${photos[i] ? `<img src="${photos[i]}" alt="">` : '<i class="blank"></i>'}<span class="tn">${i + 1}</span><em>${escapeHtml(s.title)}</em></button>`)).join('');
  // 진행 막대: 0단계 + 조리 단계 수만큼 칸
  const bar = `<div class="progress" aria-hidden="true">${'<i></i>'.repeat(n + 1)}</div>`;
  return `
    <article class="deck" tabindex="0" aria-label="${escapeHtml(r.title)} 레시피 슬라이드" data-edit='${edit ? JSON.stringify(edit.map) : ''}'>
      <header class="deck-head"><h2>${escapeHtml(r.title)}</h2><span class="counter"></span></header>${editBox}
      ${bar}
      <div class="viewport">
        <button class="nav-btn prev" aria-label="이전 단계"><svg viewBox="0 0 24 24" width="22" height="22" aria-hidden="true"><path d="M15 5l-7 7 7 7" fill="none" stroke="currentColor" stroke-width="2.6" stroke-linecap="round" stroke-linejoin="round"/></svg></button>
        <div class="track">${prep}${steps}</div>
        <button class="nav-btn next" aria-label="다음 단계"><svg viewBox="0 0 24 24" width="22" height="22" aria-hidden="true"><path d="M9 5l7 7-7 7" fill="none" stroke="currentColor" stroke-width="2.6" stroke-linecap="round" stroke-linejoin="round"/></svg></button>
      </div>
      <div class="thumbs">${thumbs}</div>
    </article>`;
}

let activeDeck = null;   // 키보드 ← → 가 움직일 슬라이드
function setupDeck(deck) {
  const track = deck.querySelector('.track');
  const total = track.children.length;
  let index = 0, wheelLock = false, syncing = false;
  const video = deck.querySelector('.edit-video');              // 편집 영상 (없으면 null)
  const map = deck.dataset.edit ? JSON.parse(deck.dataset.edit) : null;
  const stepSrc = [...deck.querySelectorAll('.thumb[data-t]')].map(t => +t.dataset.t);   // 단계별 원본 시각

  // 카드 화면만 바꾸기
  const show = (i) => {
    index = Math.max(0, Math.min(total - 1, i));
    track.style.transform = `translateX(-${index * 100}%)`;
    deck.querySelector('.counter').textContent = index === 0 ? `재료·손질 · 전체 ${total - 1}단계` : `${index} / ${total - 1}단계`;
    deck.querySelectorAll('.thumb').forEach(t => t.classList.toggle('active', +t.dataset.i === index));
    deck.querySelector('.thumb.active')?.scrollIntoView({ block: 'nearest', inline: 'nearest', behavior: 'smooth' });
    deck.querySelector('.prev').disabled = index === 0;
    deck.querySelector('.next').disabled = index === total - 1;
    deck.querySelectorAll('.progress i').forEach((bar, k) => { bar.classList.toggle('done', k < index); bar.classList.toggle('now', k === index); });
    fitHeight();
  };
  // 보이는 슬라이드 높이에 맞춰 카드 높이 조절 (화면 크기가 바뀌어도)
  const viewport = deck.querySelector('.viewport');
  const fitHeight = () => { viewport.style.height = track.children[index].offsetHeight + 'px'; };
  window.addEventListener('resize', fitHeight);
  deck.querySelectorAll('.shot img').forEach(img => img.addEventListener('load', fitHeight));
  // 글꼴 로딩·창 크기 변화로 슬라이드 내용 높이가 바뀌어도 잘리지 않게 계속 맞춤
  if ('ResizeObserver' in window) { const ro = new ResizeObserver(fitHeight); [...track.children].forEach(sl => ro.observe(sl)); }

  // 영상 이동: 편집 영상이 있으면 편집본의 해당 시점, 없으면 유튜브 원본
  const jump = (srcSec, scroll = true) => {
    if (video && map) {
      syncing = true;                                          // 이동 중에는 자동 연동이 카드를 건드리지 않게
      video.currentTime = toEditTime(map, srcSec);
      video.play().catch(() => {});
      if (scroll) video.scrollIntoView({ behavior: 'smooth', block: 'center' });
    } else seek(srcSec);
  };
  if (video) video.addEventListener('seeked', () => setTimeout(() => (syncing = false), 300));

  // 사용자가 직접 카드를 넘길 때 (버튼·키보드·휠)
  //  - 0단계(재료·손질)로 가면 영상 일시정지 (해당 영상 구간이 없으므로)
  //  - 영상 재생 중에 다른 단계로 넘기면 영상도 그 단계로 이동
  const go = (i) => {
    show(i);
    if (!video || !map) return;
    if (index === 0) video.pause();
    else if (!video.paused) jump(stepSrc[index - 1], false);
  };
  deck.go = (step) => go(index + step);
  deck.querySelector('.prev').onclick = () => deck.go(-1);
  deck.querySelector('.next').onclick = () => deck.go(1);
  // 썸네일: 해당 단계로 이동 + 영상도 그 시점부터 재생 (0단계는 영상 정지)
  deck.querySelectorAll('.thumb').forEach(t => t.onclick = () => {
    show(+t.dataset.i);
    if (t.dataset.t) jump(+t.dataset.t); else if (video) video.pause();
  });
  deck.querySelectorAll('.step-slide .time').forEach(b => b.onclick = () => jump(+b.dataset.t));

  // 영상 → 카드 자동 연동: 영상이 재생되는 위치에 맞춰 해당 단계 카드 표시
  if (video && map) {
    const starts = stepSrc.map(t => toEditTime(map, t));
    video.addEventListener('timeupdate', () => {
      if (video.paused || syncing) return;
      let step = 0;
      starts.forEach((st, i) => { if (video.currentTime + 0.3 >= st) step = i + 1; });
      if (step && step !== index) show(step);                 // 카드만 바꾸고 영상은 그대로 재생
    });
  }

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
  show(0);
}
// 키보드 ← → : 입력창에 글을 쓰는 중이 아닐 때만
document.addEventListener('keydown', (e) => {
  if (!activeDeck || /INPUT|SELECT|TEXTAREA/.test(document.activeElement.tagName)) return;
  if (e.key === 'ArrowRight') activeDeck.go(1);
  if (e.key === 'ArrowLeft') activeDeck.go(-1);
});
