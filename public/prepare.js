/* The browser keeps unsubmitted files in memory. Only a generated trip persists. */
const Prep = (() => {
  const slots = ['center', 'ebird']
  const labels = { chart: 'eBird 柱状图', center: '记录中心', ebird: 'eBird' }
  const month = new Date().getMonth() + 1
  let files = {},
    settings = {},
    job = {},
    months = [month],
    place = '',
    skip = false,
    withNotes = false,
    dismissedNotes = false,
    loading = false
  let estimate,
    timer,
    revision = 0,
    problem = '',
    pending = false,
    generated = '',
    disconnected = false
  let lifeCounts = null,
    ticking = false,
    pollTimer
  const locked = () => loading || job.running
  const disabled = () => (locked() ? 'disabled' : '')
  const action = (key, text, cls = '', attrs = '') =>
    `<button type="button" data-prep="${key}" class="${cls}" ${attrs}>${text}</button>`
  const payload = () => ({
    chart: files.chart?.data,
    name: place.trim(),
    months,
    center: skip ? null : files.center?.data,
    ebird: skip ? null : files.ebird?.data,
  })
  function navigation(preparing) {
    return `<div class="workspace" aria-label="主导航">${[
      ['prepare', 'upload', '准备数据'],
      ['home', 'binoculars', '观鸟预习'],
    ]
      .map(([id, ic, t]) =>
        btn('go:' + id, icon(ic, 19) + t, '', preparing === (id === 'prepare') ? 'aria-current="page"' : ''),
      )
      .join('')}</div>`
  }
  function drop(id) {
    const f = files[id],
      chart = id === 'chart'
    const detail = chart ? '全年 TXT · 简体中文名或学名' : 'XLSX / XLS / CSV'
    const input = `<input type="file" hidden aria-label="${labels[id]}" data-file="${id}" accept="${chart ? '.txt' : '.csv,.xlsx,.xls,.tsv,.txt'}" ${chart ? '' : 'multiple'}>`
    const clear = f
      ? action('clear:' + id, icon('x', 17), 'iconbtn', `aria-label="移除${labels[id]}" ${disabled()}`)
      : ''
    const caption = f ? esc(f.name) : chart ? '拖入全年柱状图，或点击选择' : labels[id]
    const info = f
      ? `${icon('circle-check', 14)}${f.count} ${chart ? '条记录 · 12 个月' : '种 · ' + (f.data === 'saved' ? '已保存' : '已读取')}`
      : detail
    return `<div class="dropzone ${f ? 'filled' : ''}" data-slot="${id}">${input}
      ${action('file:' + id, `<span class="file-icon">${icon(!f ? 'upload' : chart ? 'chart-no-axes-column' : 'file-spreadsheet', 22)}</span><span><strong>${caption}</strong><small>${info}</small></span>`, 'pick-file', `aria-label="${f ? '更换' : '上传'}${labels[id]}" ${disabled()}`)}${clear}</div>`
  }
  function monthList() {
    return Array.from({ length: 12 }, (_, i) =>
      action('month:' + (i + 1), i + 1 + '月', '', `aria-pressed="${months.includes(i + 1)}" ${disabled()}`),
    ).join('')
  }
  function page() {
    const has = slots.some((k) => files[k])
    return `<div class="wrap planner">
      <section class="prep-sheet panel">
        <div class="prep-title"><h2>${icon('chart-no-axes-column')}eBird 柱状图</h2>${action('help', icon('info', 16) + '如何下载', 'text-link')}</div>
        ${drop('chart')}
        <label class="prep-field"><span>目的地</span><span class="place-box">${icon('map-pin', 18)}<input type="text" maxlength="22" id="place" value="${esc(place)}" placeholder="例如，海南" ${disabled()}></span></label>
        <div class="prep-field select-months"><span>出行月份</span><div class="month-list" role="group" aria-label="出行月份，可多选">${monthList()}</div></div>
        <div class="prep-title life-title"><h2>${icon('book-open-check')}个人生涯列表<small>选填</small></h2>
          <label class="skip-list"><input type="checkbox" id="skip-list" ${skip ? 'checked' : ''} ${disabled()}>本次跳过</label></div>
        ${
          skip
            ? '<p class="prep-note">本次包含当地所有当季鸟种，已保存的列表会保留。</p>'
            : `<div class="two-lists">${slots.map(drop).join('')}</div><p id="life-count" class="prep-note">${has ? '按中文名或学名合并去重。' : '可上传一份或两份，也可以直接跳过。'}</p>`
        }
        <div class="prep-title note-option">
          <label class="skip-list"><input type="checkbox" id="with-notes" ${withNotes ? 'checked' : ''} ${locked() || job.notes?.running ? 'disabled' : ''}>生成 AI 辨识要点</label>
          ${action('note-config', providerLabel() + icon('settings-2', 16), 'text-link')}
        </div>
        <p class="prep-note note-detail">仅补充缺少笔记的鸟种。勾选后会联网查询 eBird，使用订阅额度或 API 余额。</p>
        <div class="prep-private">${icon('lock-keyhole', 15)}文件只在本机处理，生成后会记住生涯列表。</div>
      </section>
      <section class="prep-card panel"><img class="marsh" alt="" src="marsh.svg">
        <div class="prep-state" id="estimate" aria-live="polite"></div>
      </section>
    </div>`
  }
  function waiting() {
    return job.running && !job.ready && job.id === area.id
  }
  function firstAvailable() {
    if (job.id !== chosen || !job.ready || !job.running || activeBird()?.photos.length) return
    const index = lessons[level]?.findIndex((b) => b.photos.length)
    if (index >= 0) {
      which = index
      photoIndex = 0
    }
  }
  function progressText() {
    if (job.stopping) return '正在停止，已下载的素材会保留…'
    if (!job.running) return job.message
    const counts = [`有图 ${job.photos} / ${job.total} 种`]
    if (job.audio) counts.push(`有声 ${job.sounds} / ${job.total} 种`)
    const stage = !job.ready
      ? '正在准备首张照片'
      : job.photos === job.total && (!job.audio || job.sounds === job.total)
        ? '正在补充素材'
        : '下载中'
    return stage + ' · ' + counts.join(' · ')
  }
  function audioLink() {
    return action(
      'audio',
      icon('audio-lines', 17) + (settings.audio ? '鸟鸣下载已配置' : '设置鸟鸣下载（可选）'),
      'text-link sound-config',
      disabled(),
    )
  }
  function paint() {
    const target = $('#estimate')
    const counts = estimate || lifeCounts
    if ($('#life-count') && counts && slots.some((k) => files[k])) {
      $('#life-count').textContent = `合并后 ${counts.count} 种，去除 ${counts.duplicates} 条重复记录。`
    }
    const status = $('#download')
    const show =
      job.running || (job.id === chosen && (job.failed || job.missing || job.stopped)) || disconnected
    status.hidden = tab === 'prepare' || !show || ['quiz', 'card', 'result'].includes(tab)
    if (!status.hidden) {
      const name = LIBRARY.courses.find((c) => c.id === job.id)?.name || '本机'
      status.innerHTML = `<div class="wrap">${icon('cloud-download', 17)}<span>${disconnected ? '连接中断，正在尝试重新连接…' : esc(name + ' · ' + progressText())}</span>${job.running ? btn('go:prepare', '查看进度', 'text-link') : action('retry', '重新下载', 'text-link')}</div>`
    }
    paintNotes()
    if (!target) return
    const active = !!(job.id && (generated === job.id || job.running))
    const name = active ? LIBRARY.courses.find((c) => c.id === job.id)?.name : place.trim()
    const title = name
      ? esc(name) +
        (active
          ? ''
          : months.length
            ? ' · ' + (months.length === 12 ? '全年' : months.join('、') + '月')
            : '')
      : '新的观鸟行程'
    const e = estimate
    const noteEstimate =
      !active && withNotes && e?.target
        ? e.missingNotes
          ? providerLabel() + ' 最多生成 ' + e.missingNotes + ' 种，其余复用已有笔记。'
          : '全部已有笔记，无需调用模型。'
        : ''
    const hint = !files.chart
      ? '请先上传 eBird 全年柱状图。'
      : !place.trim()
        ? '请填写目的地。'
        : !months.length
          ? '请选择出行月份。'
          : pending
            ? '正在匹配鸟种与生涯列表…'
            : ''
    const ready = active && job.ready
    const titleRow = `<div class="prep-location">${icon('map-pin', 17)}${title}</div>`
    const intro = `<h2>准备一份预习清单</h2><p>根据出行月份和当地报告频率排序，每关最多 5 种鸟。</p>`
    const breakdown = e
      ? `<h2 class="big-number"><b>${e.target}</b> 种待预习</h2>
      <p>当季有记录 ${e.total} 种，已排除 ${e.total - e.target} 种。</p>
      ${e.first.length ? `<div class="first-five"><strong>第一关</strong>${esc(e.first.join('、'))}</div>` : ''}
      ${e.review ? `<details><summary>另有 ${e.review} 条待核对，未纳入</summary>${esc(e.unclear.join('、'))}${e.review > 20 ? '…' : ''}</details>` : ''}
      ${!e.target ? '<p>所选月份的鸟种都已见过，可以换月份或跳过生涯列表。</p>' : ''}
      ${e.update && !active ? '<p>将更新同一目的地、同一月份的行程。</p>' : ''}`
      : active
        ? `<h2>${job.total} 种待预习</h2>`
        : intro
    const primary = active
      ? action('enter', ready ? '进入预习' : '正在准备…', 'primary full', ready ? '' : 'disabled')
      : action(
          'generate',
          icon('sparkles', 18) + (loading ? '正在生成…' : '生成预习内容'),
          'primary full',
          !e?.target || locked() || pending ? 'disabled' : '',
        )
    target.innerHTML =
      titleRow +
      breakdown +
      `<div class="prep-submit">${active ? `<p class="job-text">${esc(progressText())}</p>${job.running ? progress(job.processed, job.units, '下载进度') : ''}` : ''}
        ${problem ? `<p class="prep-error" role="alert">${esc(problem)} ${action('recheck', '重新检查', 'text-link')}</p>` : ''}
        ${noteEstimate ? '<p class="job-text">' + esc(noteEstimate) + '</p>' : ''}
        ${primary}
        ${
          active && !job.running
            ? `<div class="prep-more">${action('new', '新建行程', 'text-link')}${action('retry', '补充素材', 'text-link')}</div>`
            : `<small>${active ? (ready ? '可先预习，剩余素材会在后台下载。' : '首张照片下载后即可预习。') : esc(hint || '优先下载第一关的照片' + (settings.audio ? '与鸟鸣。' : '。'))}</small>`
        }
        ${job.running ? action('stop', job.stopping ? '正在停止…' : '停止下载', 'text-link sound-config', job.stopping ? 'disabled' : '') : audioLink()}
      </div>`
  }
  function afterRender() {
    paint()
  }
  function redraw() {
    if (tab === 'prepare') {
      view.innerHTML = page()
      paint()
    } else paint()
  }
  function changed(keepInput = false) {
    const id = ++revision
    clearTimeout(timer)
    generated = ''
    problem = ''
    estimate = null
    lifeCounts = null
    const body = payload()
    pending = !!(body.chart && body.name && months.length)
    if (keepInput) paint()
    else redraw()
    if (!pending && !body.center && !body.ebird) return
    timer = setTimeout(async () => {
      try {
        const isPreview = !!(body.chart && body.name && body.months.length)
        const result = await request(
          isPreview ? 'preview' : 'counts',
          isPreview ? body : { center: body.center, ebird: body.ebird },
        )
        if (id !== revision) return
        if (isPreview) estimate = result
        else lifeCounts = result
      } catch (e) {
        if (id === revision) problem = e.message
      } finally {
        if (id === revision) {
          pending = false
          paint()
        }
      }
    }, 280)
  }
  async function encode(file) {
    if (file.size > 8 * 1024 * 1024) throw Error('每份文件请控制在 8 MB 以内。')
    return new Promise((resolve, reject) => {
      const r = new FileReader()
      r.onload = () => resolve(r.result.split(',')[1])
      r.onerror = () => reject(Error('无法打开该文件。'))
      r.readAsDataURL(file)
    })
  }
  async function upload(slot, list) {
    if (locked() || !list?.length) return
    loading = true
    clearTimeout(timer)
    revision++
    pending = false
    problem = ''
    redraw()
    try {
      const chart = slot === 'chart'
      if (list.length > (chart ? 1 : 2))
        throw Error(chart ? '请选择一份全年柱状图。' : '一次最多选择两份生涯列表。')
      const next = {}
      for (const f of list) {
        const data = await encode(f)
        const info = await request('inspect', { kind: slot, file: data })
        let id = chart ? 'chart' : list.length === 1 ? slot : info.source
        if (next[id]) id = slots.find((k) => !next[k])
        next[id] = { data, name: f.name, ...info }
      }
      if (chart) {
        const guessed = next.chart.name
          .replace(/\.txt$/i, '')
          .replace(/eBird|bar[\s_-]*charts?|全年|直方图|柱状图|数据/gi, '')
          .replace(/^[-_\s]+|[-_\s]+$/g, '')
          .slice(0, 22)
        if (!place || files.chart) place = guessed
      }
      Object.assign(files, next)
      loading = false
      changed()
    } catch (e) {
      loading = false
      problem = e.message
      redraw()
    }
  }
  async function syncLibrary(select = '') {
    const data = await request('library')
    window.LIBRARY = data.library
    window.datasetVersion = data.version
    if (select) {
      setArea(select)
      restorePosition()
      filter = 'all'
      query = ''
      card = null
      round = null
    } else {
      for (const b of birds) Object.assign(b, data.library.details[b.sci] || {})
      if ($('#bird-notes')) $('#bird-notes').innerHTML = notes(currentBird())
    }
  }
  async function tick() {
    if (ticking) return
    ticking = true
    try {
      const next = await request('status')
      disconnected = false
      if (next.version && next.version !== window.datasetVersion && !loading) {
        await syncLibrary()
      }
      const wasWaiting = waiting(),
        old = job
      if (!loading) job = next
      if (wasWaiting && !waiting() && tab === 'home') {
        firstAvailable()
        render('home')
      } else if (tab === 'guide' && job.version !== old.version) {
        showGrid()
        paint()
      } else if (
        ['home', 'card'].includes(tab) &&
        !box.open &&
        player.paused &&
        job.version !== old.version &&
        !waiting()
      )
        render(tab, scrollY)
      else if (job.notes?.running !== old.notes?.running) {
        if (job.notes?.running) dismissedNotes = false
        redraw()
      } else if (old.running !== job.running) redraw()
      else if (
        job.running ||
        job.notes?.running ||
        job.done !== old.done ||
        $('#download')?.textContent.includes('连接中断')
      )
        paint()
    } catch {
      disconnected = true
      paint()
    } finally {
      ticking = false
      clearTimeout(pollTimer)
      pollTimer = setTimeout(tick, job.running ? (job.ready ? 1200 : 500) : job.notes?.running ? 1200 : 12000)
    }
  }
  async function generate() {
    if (!estimate?.target || locked() || pending) return
    loading = true
    problem = ''
    redraw()
    try {
      const res = await request('generate', { ...payload(), withNotes })
      if (withNotes) dismissedNotes = false
      withNotes = false
      job = res.job
      generated = res.result.id
      estimate = res.result
      await syncLibrary(generated)
      settings = await request('settings')
      if (tab !== 'prepare') {
        firstAvailable()
        render('home')
      } else header()
      tickSoon()
    } catch (e) {
      problem = e.message
    } finally {
      loading = false
      redraw()
    }
  }
  function tickSoon() {
    clearTimeout(pollTimer)
    pollTimer = setTimeout(tick, 700)
  }
  async function retry() {
    if (locked()) return
    job = await request('fetch', { id: box.open ? chosen : job.id || chosen })
    generated = job.id
    estimate = null
    redraw()
    tickSoon()
  }
  function providerLabel() {
    return settings.identification?.provider === 'api' ? '兼容 API' : '本机 Codex'
  }
  function paintNotes() {
    const el = $('#note-status'),
      n = job.notes
    el.hidden = !n || (!n.running && (!n.message || dismissedNotes)) || ['quiz', 'result'].includes(tab)
    if (el.hidden) return
    const name = LIBRARY.courses.find((c) => c.id === n.id)?.name || '本机'
    const message = n.running
      ? n.stopping
        ? '正在停止生成…'
        : `辨识要点 ${n.done} / ${n.total} 种 ${n.current || ''}`
      : n.message
    el.innerHTML = `<div class="wrap">${icon('sparkles', 16)}<span>${esc(name + ' · ' + message)}</span>
    ${n.running ? action('note-stop', '停止生成', 'text-link', n.stopping ? 'disabled' : '') : action('note-close', icon('x', 16), 'iconbtn', 'aria-label="关闭辨识进度"')}</div>`
  }
  function noteSettings(mode) {
    const c = settings.identification,
      n = job.notes
    const single = mode === 'note-bird' ? currentBird() : null
    const count = birds.filter((b) => !b.notes.length).length
    const existing = mode !== 'note-config' && !!chosen
    if (n?.running) {
      modal(
        'AI 辨识要点',
        `<div class="stack"><p>正在生成，已处理 ${n.done} / ${n.total} 种。停止后会保留已完成的笔记。</p>${action('note-stop', '停止生成', 'secondary')}</div>`,
      )
      return
    }
    modal(
      'AI 辨识要点',
      `<div class="stack note-form">
    <p>从 eBird 整理外形、易混种差异和生境，附原文链接。只向模型发送鸟名、学名和公开资料。已有笔记会保留。</p>
    <label>生成方式<select id="note-provider"><option value="codex">本机 Codex · ChatGPT 订阅</option><option value="api">OpenAI 兼容 API</option></select></label>
    <div id="note-cli"><p class="hint">需联网，使用本机已登录的 Codex CLI 和订阅额度。</p><button type="button" id="note-check" class="text-link">检查登录状态</button></div>
    <div class="stack" id="note-api">
      <label>Base URL<input id="note-base" value="${esc(c.base)}" autocomplete="off" placeholder="https://api.openai.com/v1"></label>
      <label>模型名称<input id="note-model" value="${esc(c.model)}" placeholder="填写服务商提供的模型 ID"></label>
      <label>API Key<input id="note-key" type="password" autocomplete="off" placeholder="${c.hasKey ? '已保存 · 地址不变可留空' : '粘贴密钥'}"></label>
      <p class="hint">使用 Chat Completions 接口，费用由服务商收取。密钥以明文保存在本机，不进入离线包。</p>
    </div>
    <p id="note-msg" role="status"></p>
    ${existing ? `<p class="hint">${esc(area.name)} · ${count ? '还有 ' + count + ' 种缺少笔记，每种最多调用一次模型。' : '所有鸟种都有笔记。'}</p>` : ''}
    ${single ? `<button class="primary" id="note-single">只生成「${esc(single.name)}」</button>` : ''}
    ${existing && count && (!single || count > 1) ? `<button class="${single ? 'secondary' : 'primary'}" id="note-all">补充本行程 ${count} 种</button>` : ''}
    <button class="${existing && count ? 'secondary' : 'primary'}" id="note-save">仅保存设置</button>
    ${c.hasKey ? '<button class="text-link" id="note-forget">移除本机 API 配置</button>' : ''}
    </div>`,
    )
    const provider = $('#note-provider'),
      msg = $('#note-msg')
    provider.value = c.provider
    provider.onchange = () => {
      $('#note-api').hidden = provider.value !== 'api'
      $('#note-cli').hidden = provider.value !== 'codex'
      msg.textContent = ''
    }
    provider.onchange()
    $('#note-check').onclick = async (e) => {
      const button = e.currentTarget
      button.disabled = true
      msg.textContent = '正在检查…'
      try {
        await request('notes/check', {})
        msg.textContent = '已检测到 Codex 和 ChatGPT 登录状态。'
      } catch (err) {
        msg.textContent = err.message
      } finally {
        button.disabled = false
      }
    }
    for (const button of $$('.note-form button:not(#note-check)'))
      button.onclick = async () => {
        const run = ['note-single', 'note-all'].includes(button.id),
          forget = button.id === 'note-forget'
        const fields = {
          provider: provider.value,
          base: $('#note-base').value,
          model: $('#note-model').value,
          key: $('#note-key').value,
        }
        const buttons = $$('.note-form button')
        buttons.forEach((b) => (b.disabled = true))
        try {
          settings.identification = await request('notes/settings', forget ? { forget: true } : fields)
          if (run) {
            job.notes = await request('notes/start', {
              id: chosen,
              sci: button.id === 'note-single' ? single.sci : '',
            })
            dismissedNotes = false
            tickSoon()
          }
          box.close()
          redraw()
          if (!run) say(forget ? '已移除 API 配置' : '已保存生成方式')
        } catch (err) {
          msg.textContent = err.message
        } finally {
          buttons.forEach((b) => (b.disabled = false))
        }
      }
  }
  function tools() {
    return (
      audioLink() +
      action('note-course', icon('sparkles', 17) + 'AI 辨识要点与设置', 'secondary') +
      (settings.desktop
        ? '<a href="/notices.txt" target="_blank" rel="noreferrer">数据来源与开源许可</a>' +
          action('quit', '退出羽习', 'quiet', disabled())
        : '')
    )
  }
  function audio() {
    modal(
      '鸟鸣下载',
      `<div class="stack"><p>照片可直接下载。鸟鸣来自 <a href="https://xeno-canto.org/account" rel="noreferrer" target="_blank">Xeno-canto</a>，需使用自己的 API 密钥。</p>
      <label>API 密钥<input id="xc-key" type="password" autocomplete="off" placeholder="${settings.audio ? '已配置，输入新密钥可替换' : '粘贴密钥'}"></label>
      <p class="hint">密钥以明文保存在本机应用数据目录，不会进入离线包。配置后可对已有行程点「补充素材」。</p>
      ${action('save-key', '保存到本机', 'primary')}${settings.customKey ? action('forget-key', '移除本机密钥', 'secondary') : ''}<p id="key-msg" role="alert"></p></div>`,
    )
  }
  async function init(r) {
    settings = await request('settings')
    job = r
    for (const id of slots)
      if (settings.saved[id])
        files[id] = { data: 'saved', name: labels[id] + ' · 上次列表', count: settings.saved[id] }
    if (job.running && job.id) {
      generated = job.id
      await syncLibrary(job.id)
      firstAvailable()
    } else if (slots.some((id) => files[id])) lifeCounts = await request('counts', payload())
    pollTimer = setTimeout(tick, r.running || r.notes?.running ? 1000 : 12000)
  }
  document.addEventListener('change', (e) => {
    if (e.target.dataset.file) upload(e.target.dataset.file, [...e.target.files])
    if (e.target.id === 'with-notes') {
      withNotes = e.target.checked
      paint()
    }
    if (e.target.id === 'skip-list') {
      skip = e.target.checked
      changed()
    }
  })
  document.addEventListener('input', (e) => {
    if (e.target.id === 'place') {
      place = e.target.value
      changed(true)
    }
  })
  for (const event of ['dragover', 'dragleave', 'drop'])
    document.addEventListener(event, (e) => {
      if (tab !== 'prepare') return
      e.preventDefault()
      const el = e.target.closest('.dropzone')
      if (!el) return
      el.classList.toggle('over', event === 'dragover')
      if (event === 'drop') upload(el.dataset.slot, [...e.dataTransfer.files])
    })
  document.addEventListener('click', async (e) => {
    const control = e.target.closest('[data-prep]')
    if (!control || control.disabled) return
    const [key, id] = control.dataset.prep.split(':')
    try {
      switch (key) {
        case 'file':
          $('[data-file="' + id + '"]').click()
          break
        case 'clear':
          delete files[id]
          changed()
          break
        case 'month':
          months = months.includes(+id)
            ? months.filter((m) => m !== +id)
            : [...months, +id].sort((a, b) => a - b)
          changed()
          $('[data-prep="month:' + id + '"]')?.focus({ preventScroll: true })
          break
        case 'generate':
          await generate()
          break
        case 'enter':
          setArea(job.id)
          restorePosition()
          firstAvailable()
          render('home')
          break
        case 'note-bird':
        case 'note-course':
        case 'note-config':
          noteSettings(key)
          break
        case 'note-stop':
          job.notes = await request('notes/stop', {})
          if (box.open) box.close()
          paint()
          tickSoon()
          break
        case 'note-close':
          dismissedNotes = true
          paintNotes()
          break
        case 'audio':
          audio()
          break
        case 'stop':
          job = await request('stop', {})
          paint()
          tickSoon()
          break
        case 'retry':
          await retry()
          break
        case 'recheck':
          changed()
          break
        case 'new':
          delete files.chart
          place = ''
          skip = false
          months = [month]
          changed()
          break
        case 'help':
          modal(
            '下载 eBird 柱状图',
            `<ol class="howto"><li>登录 <a href="https://ebird.org/GuideMe?cmd=changeLocation" target="_blank" rel="noreferrer">eBird</a>，选择地区或一个或多个热点。</li><li>保留 1–12 月，鸟名使用简体中文或学名。</li><li>在图表底部点「下载直方图数据」，将原始 TXT 拖到这里。</li></ol><p>多热点文件名可能只包含一个地点，请核对目的地。每月按清单数加权，各月等权，跳过没有清单的月份。</p>`,
          )
          break
        case 'forget-key':
        case 'save-key': {
          const value = key === 'forget-key' ? '' : $('#xc-key').value.trim()
          if (key === 'save-key' && !value) {
            $('#key-msg').textContent = '请先粘贴密钥。'
            return
          }
          settings = await request('settings', { key: value })
          box.close()
          paint()
          say(settings.audio ? '鸟鸣下载已配置' : '已移除密钥')
          break
        }
        case 'quit':
          await request('quit', {})
          box.close()
          document.body.innerHTML = '<div class="empty"><h2>羽习已退出</h2><p>可以关闭此页面了。</p></div>'
          break
      }
    } catch (err) {
      if ($('#key-msg')) $('#key-msg').textContent = err.message
      else say(err.message)
    }
  })
  return { navigation, page, afterRender, waiting, firstAvailable, init, tools, retry }
})()
