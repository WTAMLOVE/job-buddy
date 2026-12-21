// ==UserScript==
// @name         JobBuddy · BOSS 招呼助手
// @namespace    local.jobbuddy
// @version      0.5.0
// @match        https://www.zhipin.com/*
// @noframes
// @connect      127.0.0.1
// @connect      localhost
// @connect      *
// @grant        GM_xmlhttpRequest
// @grant        GM_getValue
// @grant        GM_setValue
// @grant        GM_setClipboard
// @grant        GM_registerMenuCommand
// ==/UserScript==
(() => {
  'use strict';
  const serverUrl = GM_getValue('serverUrl', 'http://127.0.0.1:18765');
  const base = serverUrl + '/api/v1';
  const host = document.createElement('div');
  document.body.append(host);
  const root = host.attachShadow({mode:'closed'});
  root.innerHTML = `
    <style>
      :host{all:initial}
      section,aside{position:fixed;right:18px;bottom:8vh;z-index:2147483645;
        font:14px/1.6 "Microsoft YaHei",sans-serif;color:#193438}
      aside{bottom:15vh;width:min(370px,87vw);max-height:76vh;overflow:auto;
        background:white;border-radius:18px;padding:18px;box-shadow:0 8px 42px #16343b40}
      [hidden]{display:none!important}
      header,nav{display:flex;align-items:center;gap:6px;flex-wrap:wrap;margin:6px 0}
      strong{flex:1;font-size:17px}
      button,select,input,textarea{font:inherit;color:inherit;border-radius:8px;padding:6px 9px;
        border:1px solid #d5e2e1;background:white;box-sizing:border-box}
      textarea,input{width:100%;margin:3px 0;resize:vertical}
      button{cursor:pointer}
      button:hover{border-color:#00786c}
      button:disabled{opacity:.5;cursor:default}
      .main,[aria-pressed=true]{background:#006e65;color:white;border-color:transparent}
      #open{box-shadow:0 4px 20px #123a4133;padding:9px 15px}
      summary{cursor:pointer;overflow-wrap:anywhere}
      p,small{white-space:pre-wrap;color:#48666b;overflow-wrap:anywhere}
      p{background:#f2f8f7;border-radius:8px;padding:8px;margin:8px 0}
      select{max-width:200px}
    </style>
    <section><button class="main" id="open">✦ AI 打招呼</button></section>
    <aside hidden>
      <header><strong>JobBuddy</strong><button id="settings">服务地址</button><button id="reload">重读岗位</button><button id="close">收起</button></header>
      <small id="address"></small>
      <small id="engine"></small>
      <details open><summary id="caption">核对岗位</summary>
        <input id="title" placeholder="岗位名称" maxlength="200">
        <input id="company" placeholder="公司名称（选填）" maxlength="200">
        <textarea id="jd" rows="5" maxlength="16000" placeholder="核对或粘贴职位描述"></textarea>
      </details>
      <nav>简历 <select id="profile"></select><button id="refresh">刷新配置</button></nav>
      <nav>模型 <select id="model" aria-label="AI 模型"></select></nav>
      <nav id="effortRow" hidden>思考级别 <select id="effort" aria-label="思考级别"></select></nav>
      <nav><button id="go" class="main">生成三版</button><button id="cancel" hidden>取消任务</button></nav>
      <p id="status" role="status"></p>
      <div id="result" hidden>
        <nav id="tabs"><button data-key="recommended">推荐</button><button data-key="short">简短</button>
          <button data-key="technical">技术</button></nav>
        <textarea id="text" rows="5"></textarea>
        <nav><small id="count"></small><button id="redo">重新生成</button>
          <button id="copy" class="main">复制当前版本</button></nav>
        <small id="notes"></small>
      </div>
    </aside>`;
  const $ = id => root.getElementById(id);
  const panel = root.querySelector('aside');
  $('address').textContent = serverUrl;
  const message = value => { $('status').textContent = value; };
  let epoch = 0, signature = '', active = '', drafts = {}, variant;
  let ready = false, busy = false;
  let models = [], defaults = {}, loading = false;

  function api(path, method = 'GET', body) {
    return new Promise((resolve, reject) => {
      const fail = msg => reject(new Error(msg));
      GM_xmlhttpRequest({
        url: base + path, method, timeout: 10000, anonymous:true, redirect:'error',
        headers: {'Content-Type':'application/json'},
        data: body ? JSON.stringify(body) : undefined,
        onerror: () => fail('无法连接 ' + serverUrl + '，请检查服务地址、网络及油猴连接权限'),
        ontimeout: () => fail('请求 ' + serverUrl + ' 超时'),
        onload(res) {
          let data;
          if (res.status === 204) return resolve(null);
          try { data = JSON.parse(res.responseText); }
          catch { return fail('服务响应异常（HTTP ' + res.status + '），请确认地址指向 JobBuddy 或其 API 代理'); }
          if (res.status < 200 || res.status >= 300) return fail(typeof data?.detail === 'string'
            ? data.detail : '请求失败（HTTP ' + res.status + '），请检查岗位和简历字段');
          resolve(data);
        }
      });
    });
  }

  function visible(scope, selectors) {
    for (const selector of selectors) {
      for (const el of scope.querySelectorAll(selector)) {
        if (el.getClientRects().length && el.innerText?.trim()) return el;
      }
    }
  }
  function read() {
    const scope = visible(document, ['.job-detail-container','.job-detail-wrap','.job-detail-box']) || document;
    const standalone = location.pathname.includes('/job_detail/');
    const get = (where, selectors) => visible(where, selectors)?.innerText.trim() || '';
    const title = (standalone && get(document,['.job-banner h1','.job-primary h1'])) ||
      get(scope, ['.job-name','.job-title','h1']);
    const company = get(scope,['.company-name','.company-info h3','.sider-company .title']) ||
      get(document,['.sider-company .title','.company-info a[title]']);
    const description = get(scope,['.job-sec-text','.job-description .text','.job-detail-section .text','.job-sec .text']);
    const link = scope.querySelector('a[href*="/job_detail/"]')?.pathname;
    const id = standalone ? location.pathname : scope === document ? '' : link;
    return {title, company, description, id, url: location.href};
  }

  function lock(value) {
    busy = value;
    $('go').disabled = !ready || busy;
    $('refresh').disabled = busy || loading;
    $('cancel').hidden = !active;
    for (const field of ['title','company','jd']) $(field).disabled = busy;
    $('profile').disabled = busy || loading || !$('profile').value;
    $('model').disabled = busy || loading || !models.length;
    $('effort').disabled = busy || loading;
  }
  function clearResult() {
    $('result').hidden = true;
    $('text').value = '';
    drafts = {};
    $('notes').textContent = '';
    $('caption').textContent = [$('title').value,$('company').value].filter(Boolean).join(' · ') || '核对岗位';
  }
  function loadJob(job) {
    ++epoch;
    signature = JSON.stringify(job);
    active = '';
    lock(false);
    $('title').value = job.title.slice(0,200);
    $('company').value = job.company.slice(0,200);
    $('jd').value = job.description.slice(0,16000);
    root.querySelector('details').open = true;
    clearResult();
    if (ready) message(job.description.length > 16000 ? '描述已截断，请核对' : '请核对岗位，缺失时可粘贴补充');
  }
  function changed() {
    const job = read();
    if (JSON.stringify(job) === signature) return false;
    loadJob(job);
    return true;
  }
  let connection = 0;
  function selectedModel() {
    return models.find(model => model.id === $('model').value);
  }

  function syncSelection() {
    const model = selectedModel();
    ready = !loading && !!$('profile').value && !!model;
    $('engine').textContent = model
      ? [model.provider_name, model.name, model.kind === 'codex' ? 'CLI 登录' : 'API 单独计费'].join(' · ') : '';
    lock(busy);
  }

  function updateEfforts(preferred) {
    const model = selectedModel();
    const efforts = model?.efforts || [];
    $('effortRow').hidden = !efforts.length;
    $('effort').replaceChildren(new Option('模型默认', ''), ...efforts.map(level => new Option(level, level)));
    const level = preferred === undefined
      ? (model?.id === defaults.model_id ? defaults.reasoning_effort : model?.default_effort)
      : preferred;
    if (efforts.includes(level)) $('effort').value = level;
    syncSelection();
  }

  async function refreshConfig(useDefault = false) {
    if (busy || loading) return;
    const attempt = ++connection;
    const last = $('profile').value || GM_getValue('profile','');
    const oldModel = $('model').value;
    const oldEffort = $('effort').value;
    loading = true;
    ready = false;
    lock(false);
    $('profile').replaceChildren(new Option('正在加载…', ''));
    $('model').replaceChildren(new Option('正在加载…', ''));
    message('正在读取简历和模型配置…');
    try {
      const [profiles, available, settings] = await Promise.all([
        api('/profiles'), api('/models?enabled_only=true'), api('/settings')
      ]);
      if (connection !== attempt) return;
      if (!Array.isArray(profiles) || profiles.some(name => typeof name !== 'string') || !Array.isArray(available)) {
        throw new Error('配置格式异常，请检查后端版本');
      }
      models = available;
      defaults = settings;
      $('profile').replaceChildren(...profiles.map(name => new Option(name,name)));
      if (profiles.includes(last)) $('profile').value = last;
      if (!profiles.length) $('profile').append(new Option('暂无简历', ''));
      $('model').replaceChildren(new Option(models.length ? '请选择模型' : '暂无可用模型', ''));
      const groups = new Map();
      for (const model of models) {
        if (!groups.has(model.provider_id)) {
          const group = document.createElement('optgroup');
          group.label = model.provider_name;
          groups.set(model.provider_id, group);
          $('model').append(group);
        }
        groups.get(model.provider_id).append(new Option(model.name, model.id));
      }
      const target = useDefault || !oldModel ? defaults.model_id : oldModel;
      if (models.some(model => model.id === target)) $('model').value = target;
      loading = false;
      updateEfforts(!useDefault && oldModel && target === oldModel ? oldEffort : undefined);
      if ((last && $('profile').value !== last) || (oldModel && $('model').value !== oldModel) ||
          (oldModel && $('effort').value !== oldEffort)) clearResult();
      message(!profiles.length ? '请添加 Markdown 简历' : !models.length ? '请在管理页面配置并启用模型' :
        !selectedModel() ? '请选择可用模型' : '核对岗位后生成，资料将发送给所选引擎');
    } catch (err) {
      if (connection !== attempt) return;
      loading = false;
      models = [];
      $('profile').replaceChildren(new Option('加载失败', ''));
      $('model').replaceChildren(new Option('加载失败', ''));
      updateEfforts();
      message(err.message);
    }
  }
  function openPanel() {
    panel.hidden = false;
    changed();
    refreshConfig(true);
  }
  function configureServer() {
    const input = prompt('输入 JobBuddy 后端地址（例如 http://127.0.0.1:18765）', serverUrl);
    if (input === null) return;
    try {
      const url = new URL(input.trim());
      if (!['http:', 'https:'].includes(url.protocol) || url.username || url.password ||
          ['0.0.0.0', '[::]'].includes(url.hostname) ||
          url.pathname !== '/' || url.search || url.hash) throw new Error();
      GM_setValue('serverUrl', url.origin);
      location.reload();
    } catch {
      alert('请输入浏览器可访问的 HTTP 或 HTTPS 服务地址，不带路径。');
    }
  }
  GM_registerMenuCommand('设置后端地址', configureServer);
  GM_registerMenuCommand('管理简历', () => {
    window.open(serverUrl + '/', '_blank', 'noopener');
  });
  function count() { $('count').textContent = Array.from($('text').value).length + ' 字'; }
  function show(key) {
    variant = key;
    $('text').value = drafts[key];
    for (const button of $('tabs').children) button.setAttribute('aria-pressed', String(button.dataset.key === key));
    count();
  }

  async function generate(force) {
    if (busy || !ready || changed()) return;
    const title = $('title').value.trim(), company = $('company').value.trim();
    const description = $('jd').value.trim(), profile = $('profile').value;
    const model_id = $('model').value, reasoning_effort = $('effort').value || null;
    if (!title || description.length < 10) return message('请填写岗位名称及至少 10 字的描述');
    const job_id = read().id || (company + '|' + title);
    const current = ++epoch;
    GM_setValue('profile',profile);
    clearResult();
    lock(true);
    message('正在提交…');
    try {
      let state = await api('/generations','POST',{job_id,title,company,description,profile,model_id,reasoning_effort,force_refresh:force});
      while (current === epoch && !changed()) {
        if (state.job_id !== job_id) throw new Error('岗位不匹配，已忽略结果');
        if (state.status === 'completed') {
          drafts = state.result;
          $('result').hidden = false;
          root.querySelector('details').open = false;
          show('recommended');
          $('notes').textContent = '匹配依据\n' + drafts.highlights.join('\n') +
            (drafts.gaps.length ? '\n资料未体现\n' + drafts.gaps.join('\n') : '');
          message((state.cached ? '已读取缓存' : '耗时 ' + (state.elapsed_ms/1000).toFixed(1) + ' 秒') + ' · 请核实经历');
          return;
        }
        if (state.status === 'failed') throw new Error(state.error);
        if (state.status === 'cancelled') return message('任务已取消');
        active = state.task_id;
        $('cancel').hidden = false;
        message(state.status === 'queued' ? '排队中…' : '正在生成…');
        await new Promise(resolve => setTimeout(resolve, 900));
        if (current !== epoch) return;
        state = await api('/tasks/' + active);
      }
    } catch (err) { if (current === epoch) message(err.message); }
    finally { if (current === epoch) { active = ''; lock(false); } }
  }
  $('cancel').onclick = async () => {
    const current = epoch;
    try { await api('/tasks/' + active, 'DELETE'); }
    catch (err) { if (current === epoch) message(err.message); }
  };
  $('text').oninput = () => { drafts[variant] = $('text').value; count(); };
  for (const field of ['title','company','jd']) $(field).oninput = clearResult;
  $('profile').onchange = () => {
    GM_setValue('profile', $('profile').value);
    syncSelection();
    clearResult();
  };
  for (const button of $('tabs').children) button.onclick = () => show(button.dataset.key);
  $('copy').onclick = () => {
    if (!changed() && $('text').value.trim()) {
      GM_setClipboard($('text').value,'text');
      message('已复制，请核对聊天对象后粘贴');
    }
  };
  $('go').onclick = () => generate(false);
  $('redo').onclick = () => generate(true);
  $('reload').onclick = () => { loadJob(read()); refreshConfig(); };
  $('refresh').onclick = () => refreshConfig();
  $('model').onchange = () => { updateEfforts(); clearResult(); };
  $('effort').onchange = clearResult;
  $('settings').onclick = configureServer;
  $('close').onclick = () => { panel.hidden = true; };
  function toggle() {
    if (!panel.hidden) panel.hidden = true;
    else openPanel();
  }
  $('open').onclick = toggle;
  document.addEventListener('keydown', e => {
    if (e.altKey && e.code === 'KeyG' && !e.repeat) toggle();
  });
  let timer;
  new MutationObserver(() => {
    if (panel.hidden || timer) return;
    timer = setTimeout(() => { timer = null; if (!panel.hidden) changed(); }, 300);
  }).observe(document.body, {subtree:true,childList:true,characterData:true,attributes:true,attributeFilter:['class']});
})();
