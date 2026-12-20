// ==UserScript==
// @name         JobBuddy · BOSS 招呼助手
// @namespace    local.jobbuddy
// @version      0.3.0
// @match        https://www.zhipin.com/*
// @noframes
// @connect      127.0.0.1
// @connect      localhost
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
      <header><strong>JobBuddy</strong><button id="reload">重读岗位</button><button id="close">收起</button></header>
      <small id="engine"></small>
      <details open><summary id="caption">核对岗位</summary>
        <input id="title" placeholder="岗位名称" maxlength="200">
        <input id="company" placeholder="公司名称（选填）" maxlength="200">
        <textarea id="jd" rows="5" maxlength="16000" placeholder="核对或粘贴职位描述"></textarea>
      </details>
      <nav>简历 <select id="profile"></select><button id="go" class="main">生成三版</button>
        <button id="cancel" hidden>取消任务</button></nav>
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
  const message = value => { $('status').textContent = value; };
  let epoch = 0, signature = '', active = '', drafts = {}, variant;
  let ready = false, busy = false;

  function api(path, method = 'GET', body) {
    return new Promise((resolve, reject) => {
      const fail = msg => reject(new Error(msg));
      const token = GM_getValue('pair', '');
      if (!token) return fail('请在油猴菜单中选择「配对本地服务」');
      GM_xmlhttpRequest({
        url: base + path, method, timeout: 10000, anonymous:true, redirect:'error',
        headers: {'Content-Type':'application/json'},
        data: body ? JSON.stringify(body) : undefined,
        onerror: () => fail('无法连接本地服务，请启动 JobBuddy'),
        ontimeout: () => fail('本地请求超时'),
        onload(res) {
          let data;
          try { data = JSON.parse(res.responseText); }
          catch { return fail('本地服务响应异常'); }
          if (res.status !== 200) return fail(typeof data.detail === 'string'
            ? data.detail : '请检查岗位和简历字段长度');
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
    $('cancel').hidden = !active;
    for (const field of ['title','company','jd','profile']) $(field).disabled = busy;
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
  async function openPanel() {
    panel.hidden = false;
    const attempt = ++connection;
    ready = false;
    loadJob(read());
    message('正在连接本地服务…');
    $('engine').textContent = '';
    try {
      const info = await api('/health');
      if (connection !== attempt) return;
      $('engine').textContent = [info.provider, info.model, info.provider === 'openai' ? 'API 单独计费' : 'CLI 登录'].filter(Boolean).join(' · ');
      $('profile').replaceChildren(...info.profiles.map(name => new Option(name,name)));
      const last = GM_getValue('profile','');
      if (info.profiles.includes(last)) $('profile').value = last;
      ready = info.profiles.length > 0;
      lock(false);
      message(!ready ? '请添加 Markdown 简历' : read().description.length > 16000 ?
        '描述已截断，请核对' : '核对岗位后生成，资料将发送给所选引擎');
    } catch (err) { if (connection === attempt) message(err.message); }
  }
  GM_registerMenuCommand('设置后端地址', () => {
    const input = prompt('输入 JobBuddy 后端地址（例如 http://127.0.0.1:18765）', serverUrl);
    if (input === null) return;
    try {
      const url = new URL(input.trim());
      if (!['http:', 'https:'].includes(url.protocol) || url.username || url.password ||
          url.pathname !== '/' || url.search || url.hash) throw new Error();
      GM_setValue('serverUrl', url.origin);
      location.reload();
    } catch {
      alert('请输入有效的 HTTP 或 HTTPS 服务地址，不带路径。');
    }
  });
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
    if (!title || description.length < 10) return message('请填写岗位名称及至少 10 字的描述');
    const job_id = read().id || (company + '|' + title);
    const current = ++epoch;
    GM_setValue('profile',profile);
    clearResult();
    lock(true);
    message('正在提交…');
    try {
      let state = await api('/generations','POST',{job_id,title,company,description,profile,force_refresh:force});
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
  for (const field of ['title','company','jd','profile']) $(field).oninput = clearResult;
  for (const button of $('tabs').children) button.onclick = () => show(button.dataset.key);
  $('copy').onclick = () => {
    if (!changed() && $('text').value.trim()) {
      GM_setClipboard($('text').value,'text');
      message('已复制，请核对聊天对象后粘贴');
    }
  };
  $('go').onclick = () => generate(false);
  $('redo').onclick = () => generate(true);
  $('reload').onclick = openPanel;
  $('close').onclick = () => { panel.hidden = true; };
  function toggle() {
    if (!panel.hidden) panel.hidden = true;
    else if (!ready) openPanel();
    else { panel.hidden = false; changed(); }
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
