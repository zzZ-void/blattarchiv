const $ = (id) => document.getElementById(id);
const state = { subjects: [], subject: 'Alle', mode: 'auto', current: null, polling: null };

async function api(path, options = {}) {
  const response = await fetch(path, options);
  if (!response.ok) throw new Error(`HTTP ${response.status}`);
  return response.json();
}

function escapeHtml(value) {
  return String(value ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
}

async function loadAll() {
  try {
    const [stats, subjectData, docData] = await Promise.all([
      api('/api/stats'), api('/api/subjects'), api('/api/documents?limit=1000')
    ]);
    state.subjects = subjectData.subjects;
    $('stat-total').textContent = `${stats.total} Blätter`;
    $('stat-engine').textContent = stats.semantic
      ? 'Semantische KI aktiv' : 'Textsuche aktiv (Modell nicht geladen)';
    $('statusline').textContent = stats.semantic
      ? 'Lokales Sprachmodell aktiv – keine Cloud'
      : `OCR: ${stats.ocr}`;
    renderSubjects(subjectData.subjects);
    renderDocs(docData.documents, 'Alle Blätter');
  } catch (error) {
    console.error(error);
  }
}

function renderSubjects(subjects) {
  const list = $('subject-list');
  list.textContent = '';
  const all = document.createElement('button');
  all.className = 'subject' + (state.subject === 'Alle' ? ' active' : '');
  all.innerHTML = `Alle <span>${subjects.reduce((sum, s) => sum + s.count, 0)}</span>`;
  all.onclick = () => { state.subject = 'Alle'; loadAll(); };
  list.appendChild(all);

  for (const subject of subjects) {
    if (subject.name === 'Unsortiert' && subject.count === 0) continue;
    const button = document.createElement('button');
    button.className = 'subject' + (state.subject === subject.name ? ' active' : '');
    const dot = `<span class="dot" style="background:${escapeHtml(subject.color)}"></span>`;
    button.innerHTML = `${dot}${escapeHtml(subject.name)} <span>${subject.count}</span>`;
    button.onclick = () => { state.subject = subject.name; loadAll(); };
    list.appendChild(button);
  }
}

function renderDocs(items, title) {
  const grid = $('grid');
  grid.textContent = '';
  $('results-title').textContent = title;
  $('results-count').textContent = `${items.length} Treffer`;
  if (!items.length) {
    grid.innerHTML = '<div class="empty">Noch keine Blätter vorhanden. Lade oben Bilder hoch.</div>';
    return;
  }
  for (const item of items) {
    const card = document.createElement('div');
    card.className = 'card';
    card.onclick = () => openDetail(item.id);
    const badges = [`<span class="badge">${escapeHtml(item.subject)}</span>`];
    if (item.page_number) badges.push(`<span class="badge">Seite ${item.page_number}</span>`);
    if (item.score !== null && item.score !== undefined) badges.push(`<span class="badge">${item.score}</span>`);
    card.innerHTML = `
      <img loading="lazy" src="/media/${encodeURI(item.thumb_path)}" alt="">
      <div class="card-info">
        <div class="card-title">${escapeHtml(item.title)}</div>
        <div class="card-snippet">${escapeHtml(item.snippet)}</div>
        <div class="badges">${badges.join('')}</div>
      </div>`;
    grid.appendChild(card);
  }
}

async function runSearch() {
  const query = $('search-input').value.trim();
  try {
    const data = await api('/api/search', {
      method: 'POST',
      headers: {'Content-Type': 'application/json'},
      body: JSON.stringify({query, mode: $('search-mode').value, subject: state.subject})
    });
    $('answer').textContent = data.answer;
    $('answer').classList.remove('hidden');
    renderDocs(data.results, query ? `Suche: ${query}` : 'Alle Blätter');
  } catch (error) {
    console.error(error);
  }
}

async function uploadFiles(files) {
  if (!files.length) return;
  const form = new FormData();
  for (const file of files) form.append('files', file);
  $('progress-wrap').classList.remove('hidden');
  $('progress-bar').style.width = '5%';
  $('progress-text').textContent = 'Upload …';
  try {
    const result = await api('/api/upload', {method: 'POST', body: form});
    pollJob(result.job);
  } catch (error) {
    $('progress-text').textContent = `Fehler: ${error.message}`;
  }
}

function pollJob(jobId) {
  if (state.polling) clearInterval(state.polling);
  const tick = async () => {
    try {
      const job = await api(`/api/jobs/${jobId}`);
      const percent = job.total ? Math.min(100, Math.round(job.done / job.total * 100)) : 5;
      $('progress-bar').style.width = `${percent}%`;
      $('progress-text').textContent = `${job.message} (${percent}%)`;
      if (job.status === 'done') {
        clearInterval(state.polling);
        state.polling = null;
        await loadAll();
      }
    } catch (error) {
      clearInterval(state.polling);
      state.polling = null;
      $('progress-text').textContent = `Fehler: ${error.message}`;
    }
  };
  state.polling = setInterval(tick, 1200);
  tick();
}

async function openDetail(id) {
  try {
    const doc = await api(`/api/documents/${id}`);
    state.current = doc;
    $('detail-image').src = `/media/${encodeURI(doc.file_path)}`;
    $('detail-title').value = doc.title;
    $('detail-page').value = doc.page_number || '';
    $('detail-notes').value = doc.notes || '';
    $('detail-text').value = doc.text || '';
    $('detail-keywords').textContent = `Schlagwörter: ${(doc.keywords || []).join(', ') || '–'}`;
    $('detail-meta').textContent = `${doc.source_file} · ${doc.width}×${doc.height} · ${doc.imported_at}`;
    const select = $('detail-subject');
    select.textContent = '';
    for (const subject of state.subjects) {
      const option = document.createElement('option');
      option.value = subject.name;
      option.textContent = subject.name;
      select.appendChild(option);
    }
    select.value = doc.subject;
    $('modal').classList.remove('hidden');
  } catch (error) {
    console.error(error);
  }
}

function closeDetail() { $('modal').classList.add('hidden'); }

async function saveDetail() {
  if (!state.current) return;
  const payload = {
    title: $('detail-title').value,
    subject: $('detail-subject').value,
    page_number: $('detail-page').value,
    notes: $('detail-notes').value,
    text: $('detail-text').value
  };
  await api(`/api/documents/${state.current.id}`, {
    method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(payload)
  });
  closeDetail();
  await loadAll();
}

async function deleteDetail() {
  if (!state.current || !confirm('Dieses Blatt wirklich löschen?')) return;
  await api(`/api/documents/${state.current.id}`, {method: 'DELETE'});
  closeDetail();
  await loadAll();
}

$('file-input').addEventListener('click', event => event.stopPropagation());
$('file-input').addEventListener('change', event => {
  uploadFiles([...event.target.files]);
  event.target.value = '';
});
const dropzone = $('dropzone');
dropzone.addEventListener('click', () => $('file-input').click());
dropzone.addEventListener('dragover', event => { event.preventDefault(); dropzone.classList.add('drag'); });
dropzone.addEventListener('dragleave', () => dropzone.classList.remove('drag'));
dropzone.addEventListener('drop', event => {
  event.preventDefault();
  dropzone.classList.remove('drag');
  uploadFiles([...event.dataTransfer.files]);
});
$('search-button').onclick = runSearch;
$('search-input').addEventListener('keydown', event => { if (event.key === 'Enter') runSearch(); });
$('detail-save').onclick = saveDetail;
$('detail-delete').onclick = deleteDetail;
document.querySelectorAll('[data-close]').forEach(element => element.onclick = closeDetail);
document.addEventListener('keydown', event => { if (event.key === 'Escape') closeDetail(); });
$('subject-form').addEventListener('submit', async event => {
  event.preventDefault();
  await api('/api/subjects', {
    method: 'POST', headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({
      name: $('new-subject').value,
      keywords: $('new-subject-keywords').value,
      description: $('new-subject-keywords').value
    })
  });
  $('new-subject').value = '';
  $('new-subject-keywords').value = '';
  await loadAll();
});

loadAll();
