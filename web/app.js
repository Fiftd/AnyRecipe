// AnyRecipe 화면 동작
// 1) 키 입력/기억  2) 모델 목록 불러오기  3) 분석 시작 → 2초마다 진행 상황 조회  4) 결과 그리기
const $ = (id) => document.getElementById(id);
const STORE = 'anyrecipe.apiKey';     // localStorage 저장 이름

// ---------- 1. API 키 ----------
// 브라우저 저장소는 일부 환경에서 막혀 있을 수 있어 try/catch 로 감쌈
function savedKey() { try { return localStorage.getItem(STORE) || ''; } catch { return ''; } }
function saveKey(v) { try { v ? localStorage.setItem(STORE, v) : localStorage.removeItem(STORE); } catch {} }

$('key').value = savedKey();
$('remember').checked = !!savedKey();

$('toggleKey').onclick = () => {
  const show = $('key').type === 'password';
  $('key').type = show ? 'text' : 'password';
  $('toggleKey').textContent = show ? '숨기기' : '보기';
};
$('remember').onchange = () => saveKey($('remember').checked ? $('key').value.trim() : '');
$('key').oninput = () => { if ($('remember').checked) saveKey($('key').value.trim()); };
$('forget').onclick = () => { saveKey(''); $('remember').checked = false; $('key').value = ''; setStatus('저장된 키를 삭제했어요.'); };

const headers = () => ({ 'Content-Type': 'application/json', 'X-Api-Key': $('key').value.trim() });
const setStatus = (text, bad = false) => { $('status').textContent = text; $('status').classList.toggle('bad', bad); };

async function api(path, options = {}) {
  const res = await fetch(path, { headers: headers(), ...options });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(data.detail || `요청 실패 (${res.status})`);
  return data;
}

// ---------- 2. 모델 목록 ----------
$('loadModels').onclick = async () => {
  setStatus('모델 목록을 불러오는 중...');
  try {
    const { models, recommended } = await api('/api/models');
    $('model').innerHTML = models.map(m =>
      `<option value="${m}">${m}${m === recommended ? '  (추천)' : ''}</option>`).join('');
    $('model').value = recommended;
    $('model').disabled = false;
    $('run').disabled = false;
    setStatus(`사용 가능한 모델 ${models.length}개를 불러왔어요.`);
  } catch (e) { setStatus(e.message, true); }
};

// ---------- 3. 분석 실행 ----------
$('run').onclick = async () => {
  $('run').disabled = true; $('log').innerHTML = ''; $('result').hidden = true;
  setStatus('분석을 시작합니다...');
  try {
    const { id } = await api('/api/jobs', { method: 'POST',
      body: JSON.stringify({ url: $('url').value.trim(), model: $('model').value }) });
    poll(id);
  } catch (e) { setStatus(e.message, true); $('run').disabled = false; }
};

async function poll(id) {
  const job = await api(`/api/jobs/${id}`);
  $('log').innerHTML = job.log.map(l => `<li>${escapeHtml(l)}</li>`).join('');
  if (job.status === 'running') { setStatus('AI가 작업 중이에요...'); return setTimeout(() => poll(id), 2000); }
  $('run').disabled = false;
  if (job.status === 'error') return setStatus(job.error, true);
  setStatus('레시피가 완성됐어요!');
  render(job);
}

// ---------- 4. 결과 그리기 ----------
const escapeHtml = (s) => String(s ?? '').replace(/[&<>"']/g, c =>
  ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const toSec = (mmss) => mmss.split(':').map(Number).reduce((a, b) => a * 60 + b, 0);
const BASIS = { explicit: '영상에서 언급', visual_estimate: '화면 보고 추정', unknown: '확인 불가' };

function render(job) {
  const { book, usage, video_id } = job;
  const player = `<iframe id="player" src="https://www.youtube.com/embed/${video_id}" allowfullscreen></iframe>`;
  const recipes = book.recipes.map(r => `
    <article class="recipe">
      <h2>${escapeHtml(r.title)} <small>${escapeHtml(r.servings)}</small></h2>
      <h3>0단계 · 재료</h3>
      <ul class="ingredients">${r.ingredients.map(i => `
        <li><b>${escapeHtml(i.name)}</b> ${escapeHtml(i.amount)}
          <span class="badge ${i.basis}">${BASIS[i.basis]}</span></li>`).join('')}</ul>
      <h3>조리 단계</h3>
      <ol class="steps">${r.steps.map(s => `
        <li><button class="time" data-t="${toSec(s.start)}">${escapeHtml(s.start)}</button>
          <b>${escapeHtml(s.title)}</b><p>${escapeHtml(s.description)}</p></li>`).join('')}</ol>
      ${r.tips ? `<p class="tips">💡 ${escapeHtml(r.tips)}</p>` : ''}
    </article>`).join('');
  const warnings = book.warnings.length
    ? `<ul class="warn">${book.warnings.map(w => `<li>⚠ ${escapeHtml(w)}</li>`).join('')}</ul>` : '';
  const cost = usage ? `<p class="hint">토큰: 입력 ${usage.input.toLocaleString()} · 출력 ${usage.output.toLocaleString()}`
    + (usage.usd != null ? ` · 예상 비용 $${usage.usd} (무료 등급은 0원)` : '') + '</p>' : '';
  $('result').innerHTML = player + recipes + warnings + cost;
  $('result').hidden = false;
  // 단계의 시간 버튼을 누르면 영상이 그 시점부터 재생
  document.querySelectorAll('.time').forEach(b => b.onclick = () => {
    $('player').src = `https://www.youtube.com/embed/${video_id}?start=${b.dataset.t}&autoplay=1`;
    $('player').scrollIntoView({ behavior: 'smooth' });
  });
}
