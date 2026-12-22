'use strict'
const $ = (q) => document.querySelector(q),
  $$ = (q) => [...document.querySelectorAll(q)]
const esc = (s) =>
  String(s ?? '').replace(
    /[<>&"']/g,
    (x) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[x],
  )
const icon = (name, size = 21, cls = '') =>
  '<svg aria-hidden="true" class="ic ' +
  cls +
  '" viewBox="0 0 24 24" width="' +
  size +
  '" height="' +
  size +
  '" stroke="currentColor" stroke-width="2.15" stroke-linecap="round" stroke-linejoin="round" fill="none">' +
  (icons[name] || '') +
  '</svg>'
window.LIBRARY ??= { courses: [], details: {} }
window.datasetVersion ??= ''
const view = $('#view'),
  box = $('#box'),
  player = $('#player'),
  bar = $('#bar')
const load = (key, def) => {
  try {
    return JSON.parse(localStorage.getItem(key)) || def
  } catch {
    return def
  }
}
let ntimer
function say(s) {
  $('#toast').textContent = s
  $('#toast').classList.add('show')
  clearTimeout(ntimer)
  ntimer = setTimeout(() => $('#toast').classList.remove('show'), 2600)
}
const save = (key, val) => {
  try {
    localStorage.setItem(key, JSON.stringify(val))
  } catch {
    say('无法保存进度，请检查浏览器储存权限')
  }
}
let stats = load('yu.stats', { birds: {}, days: [], places: {} }),
  chosen = load('yu.area', 'hn')
let area,
  birds,
  lessons,
  level,
  tab = 'home',
  mode = 'all',
  filter = 'all',
  query = '',
  card = null,
  round = null,
  originY = 0
let loopKind = ''
const get = (b) => stats.birds[b.sci] || {}
const put = (b, change) => {
  stats.birds[b.sci] = { ...get(b), ...change }
  save('yu.stats', stats)
}
const group = (a, n) => Array.from({ length: Math.ceil(a.length / n) }, (_, i) => a.slice(i * n, i * n + n))
const shuffle = (a) => {
  a = [...a]
  for (let i = a.length - 1; i > 0; i--) {
    const j = Math.floor(Math.random() * (i + 1))
    ;[a[i], a[j]] = [a[j], a[i]]
  }
  return a
}
function day(date = new Date()) {
  return [date.getFullYear(), date.getMonth() + 1, date.getDate()].join('-')
}
function practice() {
  if (!stats.days.includes(day())) stats.days.push(day())
  save('yu.stats', stats)
}
function streak() {
  const d = new Date()
  if (!stats.days.includes(day())) d.setDate(d.getDate() - 1)
  let n = 0
  while (stats.days.includes(day(d))) {
    n++
    d.setDate(d.getDate() - 1)
  }
  return n
}
function mastered(b) {
  return !!get(b).passed
}
function complete(l) {
  return l.every(mastered)
}
function current() {
  const n = lessons.findIndex((l) => !complete(l))
  return n < 0 ? 0 : n
}
function setArea(id) {
  area = LIBRARY.courses.find((c) => c.id === id) || LIBRARY.courses[0]
  if (!area) {
    area = { id: '', name: '尚无行程', birds: [] }
    birds = []
    lessons = []
    level = 0
    chosen = ''
    return
  }
  chosen = area.id
  save('yu.area', chosen)
  birds = area.birds.map((b, i) => ({ ...b, ...LIBRARY.details[b.sci], i }))
  lessons = group(birds, 5)
  level = current()
  if (
    Number.isInteger(stats.places[chosen]) &&
    lessons[stats.places[chosen]] &&
    !complete(lessons[stats.places[chosen]])
  )
    level = stats.places[chosen]
}
function remember() {
  stats.places[chosen] = level
  save('yu.stats', stats)
}
setArea(chosen)
function btn(a, label, c = '', extra = '') {
  return '<button class="' + c + '" data-action="' + a + '" ' + extra + '>' + label + '</button>'
}
const ib = (a, i, title, c = '') =>
  btn(a, icon(i), c + ' iconbtn', 'aria-label="' + esc(title) + '" title="' + esc(title) + '"')
const nav = [
  ['home', 'binoculars', '逐关学习'],
  ['guide', 'book-open', '鸟类图鉴'],
  ['train', 'target', '辨识练习'],
  ['review', 'rotate-ccw', '错题复习'],
]
const mistakes = () => birds.filter((b) => get(b).miss?.length)
function header() {
  const active =
    tab === 'card' || tab === 'quiz' || tab === 'result' ? card?.from || round?.from || 'home' : tab
  const prepare = tab === 'prepare'
  const desktop = localManager ? Prep.navigation(prepare) : ''
  bar.innerHTML =
    '<div class="top wrap">' +
    btn('go:home', '<img src="logo.svg" alt="">羽习', 'brand') +
    desktop +
    (prepare || !area.id
      ? ''
      : '<nav aria-label="学习导航">' +
        nav
          .map(([id, im, t]) =>
            btn(
              'go:' + id,
              icon(im) +
                '<span>' +
                t +
                '</span>' +
                (id === 'review' && mistakes().length ? '<b>' + mistakes().length + '</b>' : ''),
              id === active ? 'selected' : '',
              id === active ? 'aria-current="page"' : '',
            ),
          )
          .join('') +
        '</nav>') +
    '<div class="tools">' +
    btn(
      'storage',
      localManager
        ? icon('settings-2', 20) + '<span>数据与设置</span>'
        : icon('cloud-check', 20) + '<span>离线可用</span>',
      'offstat',
      'aria-label="数据与设置"',
    ) +
    (area.id
      ? btn(
          'area',
          icon('map-pin', 18) + '<span>' + esc(area.name) + '</span>' + icon('chevron-down', 17),
          'region',
        )
      : '') +
    '</div></div>'
}
function clean() {
  player.onloadedmetadata = null
  player.pause()
  playingEl = null
  loopKind = ''
  player.removeAttribute('src')
  player.loop = false
  player.load()
}
function render(next = tab, y = 0) {
  clean()
  if (box.open) box.close()
  tab = next
  document.body.classList.toggle('preparing', tab === 'prepare')
  header()
  document.body.classList.toggle('focus', ['card', 'quiz', 'result'].includes(tab))
  view.innerHTML =
    tab === 'prepare'
      ? Prep.page()
      : !area.id
        ? blank('还没有预习内容', '选择目的地和月份，生成你的第一份行程。', 'go:prepare', '去准备数据')
        : { home, guide, train, review, card: reader, quiz, result }[tab]()
  if (localManager) Prep.afterRender()
  window.scrollTo(0, y)
  if (tab === 'home' || tab === 'card') bindAudio()
  const strip = $('.specimens'),
    chosenTile = $('.chosen')
  if (strip && chosenTile)
    strip.scrollLeft =
      chosenTile.offsetLeft - strip.offsetLeft - (strip.clientWidth - chosenTile.clientWidth) / 2
  if (tab === 'guide' && area.id) showGrid()
}
function book(b, cls = '') {
  return ib(
    'mark:' + b.i,
    'bookmark',
    get(b).fav ? '取消收藏' : '收藏' + b.name,
    cls + ' mark ' + (get(b).fav ? 'on' : ''),
  )
}
function thumb(b, cl = '', idx = 0) {
  const p = b.photos[idx]
  return p
    ? '<img class="' + cl + '" loading="lazy" src="' + p.file + '" alt="' + esc(b.name) + '">'
    : '<span class="placeholder ' + cl + '">' + icon('bird', 30) + '</span>'
}
function birdRow(b) {
  return (
    '<div class="row">' +
    btn(
      'detail:' + b.i,
      thumb(b) +
        '<span><strong>' +
        esc(b.name) +
        '</strong><em>' +
        esc(b.sci) +
        '</em></span>' +
        (mastered(b) ? icon('circle-check', 20, 'green') : ''),
      'rowmain',
    ) +
    book(b) +
    '</div>'
  )
}
function progress(num, total, label = '学习进度') {
  return (
    '<div class="meter" role="progressbar" aria-label="' +
    esc(label) +
    '" aria-valuenow="' +
    num +
    '" aria-valuemin="0" aria-valuemax="' +
    total +
    '"><i style="width:' +
    (100 * num) / Math.max(1, total) +
    '%"></i></div>'
  )
}
function formatNo(n) {
  return String(n).padStart(2, '0')
}
let which = 0,
  photoIndex = 0
function activeBird() {
  return lessons[level]?.[which] || lessons[level]?.[0]
}
function setSpecies(i) {
  which = (i + lessons[level].length) % lessons[level].length
  photoIndex = 0
  save('yu.place.' + chosen, activeBird().sci)
  put(activeBird(), { read: true })
  practice()
  render('home', 0)
}
function restorePosition() {
  const b = load('yu.place.' + chosen, null)
  which = Math.max(0, lessons[level]?.findIndex((x) => x.sci === b) ?? 0)
  photoIndex = 0
}
function chooseLevel(i) {
  if (i < 0 || i >= lessons.length) return
  level = i
  remember()
  which = 0
  photoIndex = 0
  save('yu.place.' + chosen, activeBird().sci)
  render('home')
}
function allLessons() {
  modal(
    '选择关卡',
    '<p class="hint">按当地常见程度排序 · 每关最多 5 种鸟</p><div class="levelList">' +
      lessons
        .map((l, i) =>
          btn(
            'level:' + i,
            '<b>' +
              formatNo(i + 1) +
              '</b><span>' +
              l.map((b) => esc(b.name)).join('、') +
              '</span>' +
              icon(complete(l) ? 'circle-check' : 'chevron-right', 17),
            'line ' + (i === level ? 'picked' : ''),
          ),
        )
        .join('') +
      '</div>',
  )
  box.querySelector('.picked')?.scrollIntoView({ block: 'nearest' })
}
document.addEventListener(
  'load',
  (ev) => {
    const img = ev.target
    if (img.matches?.('.fieldimage,.photo img') && img.naturalHeight > img.naturalWidth)
      img.classList.add('portrait')
  },
  true,
)
function photoView(b) {
  const p = b.photos[photoIndex]
  if (!p) return '<div class="placeholder scene">' + icon('image', 42) + '照片待补充</div>'
  const count = b.photos.length
  return (
    '<div class="scene">' +
    btn(
      'zoom:home',
      thumb(b, 'fieldimage', photoIndex) + icon('maximize-2', 20, 'expand'),
      'enlarge',
      'aria-label="放大' + esc(b.name) + '照片"',
    ) +
    '<div class="sceneinfo">' +
    btn('sources', icon('camera', 16) + sex[p.sex], 'credit') +
    (count > 1
      ? '<div class="photonav">' +
        ib('picture:-1', 'chevron-left', '上一张照片') +
        '<span>' +
        (photoIndex + 1) +
        ' / ' +
        count +
        '</span>' +
        ib('picture:1', 'chevron-right', '下一张照片') +
        '</div>'
      : '') +
    '</div></div>'
  )
}
function wave(a) {
  if (!a?.wave?.length) return '<span class="mutedline"></span>'
  return (
    '<span class="wave" aria-hidden="true">' +
    a.wave.map((v) => '<b style="height:' + Math.max(7, v) + '%"></b>').join('') +
    '</span>'
  )
}
function fieldPlayer(b) {
  return (
    '<div class="soundboard">' +
    ['song', 'call']
      .map((kind) => {
        const a = b.sounds.find((v) => v.kind === kind),
          label = soundLabel[kind]
        return (
          '<div class="soundrow ' +
          (a ? '' : 'unavailable') +
          '">' +
          btn(
            'play:' + kind,
            '<span class="playicon">' +
              icon('play', 16, 'fill') +
              '</span><span class="soundtitle">' +
              label +
              ' <small>' +
              kind +
              '</small></span>',
            'aud',
            'aria-label="播放' + label + '" ' + (a ? '' : 'disabled'),
          ) +
          (a
            ? '<div class="track">' +
              wave(a) +
              '<input type="range" min="0" max="1000" value="0" aria-label="' +
              label +
              '播放位置" data-seek="' +
              kind +
              '"></div><span class="time">' +
              esc(a.length) +
              '</span>' +
              ib('repeat:' + kind, 'repeat-2', '循环播放' + label, 'loop ' + (loopKind === kind ? 'on' : ''))
            : '<span class="missing">' +
              (b.sci === 'Pterorhinus chinensis' ? '来源限制下载' : '暂无录音') +
              '</span>') +
          '</div>'
        )
      })
      .join('') +
    '</div>'
  )
}
function home() {
  if (localManager && Prep.waiting())
    return blank('正在准备第一关', '照片和录音正在下载，就绪后会自动显示。', 'go:prepare', '查看进度')
  if (!birds.length) return blank('这一站已全部看过', '新清单中没有未见鸟种。', 'area', '切换目的地')
  const b = activeBird(),
    l = lessons[level],
    done = birds.filter(mastered).length
  const tax = [b.order, b.family].filter(Boolean).map(esc).join('　/　')
  return (
    '<div class="wrap field">' +
    '<div class="coursebar"><div class="courselead"><h2>' +
    esc(area.name) +
    ' · 预习</h2>' +
    btn(
      'levels',
      '第 ' + formatNo(level + 1) + ' 关 <span>/ ' + lessons.length + '</span>' + icon('chevron-down', 16),
      'coursepick',
    ) +
    '</div>' +
    '<div class="courseend">' +
    btn(
      'days',
      '<span>已掌握 <b>' + done + '</b> / ' + birds.length + ' 种</span>' + progress(done, birds.length),
      'summary',
    ) +
    btn('start', icon('target', 19) + (complete(l) ? '再练一轮' : '开始闯关'), 'primary') +
    '</div></div>' +
    '<article class="fieldbody"><div id="photoView">' +
    photoView(b) +
    '</div>' +
    '<div class="species"><div class="identity"><div><h1>' +
    esc(b.name) +
    '</h1><em>' +
    esc(b.sci) +
    '</em></div><div class="birdnav">' +
    ib('choose:' + (which - 1), 'chevron-left', '上一种鸟', 'smallnav') +
    ib('choose:' + (which + 1), 'chevron-right', '下一种鸟', 'smallnav') +
    book(b) +
    '</div></div>' +
    '<div class="taxonomy">' +
    tax +
    '</div>' +
    fieldPlayer(b) +
    '<div id="bird-notes">' +
    notes(b) +
    '</div>' +
    '<div class="entrylinks">' +
    btn('sources', icon('info', 16) + '素材来源', 'quiet') +
    btn(
      'master',
      icon(mastered(b) ? 'circle-check' : 'check', 18) + (mastered(b) ? '已掌握' : '标为已掌握'),
      'quiet ' + (mastered(b) ? 'green' : ''),
    ) +
    '</div></div></article>' +
    '<section class="lineup"><div class="heading"><h2>本关鸟种 <small>' +
    formatNo(which + 1) +
    ' / ' +
    formatNo(l.length) +
    '</small></h2><div class="switchlevel">' +
    btn('step:-1', icon('chevron-left', 17) + '上一关', 'quiet', level ? '' : 'disabled') +
    btn('levels', icon('list', 18) + '全部关卡', 'quiet') +
    btn(
      'step:1',
      '下一关' + icon('chevron-right', 17),
      'quiet',
      level + 1 < lessons.length ? '' : 'disabled',
    ) +
    '</div></div>' +
    '<div class="specimens">' +
    l
      .map((x, i) =>
        btn(
          'choose:' + i,
          '<span class="mini">' +
            thumb(x) +
            (mastered(x) ? icon('circle-check', 20) : '') +
            '</span><span>' +
            esc(x.name) +
            '</span>',
          i === which ? 'chosen' : '',
          'aria-pressed="' + (i === which) + '"',
        ),
      )
      .join('') +
    '</div></section></div>'
  )
}
function bindAudio() {
  $$('.track input').forEach((input) => {
    input.oninput = () => {
      const btn = input.closest('.soundrow').querySelector('button')
      const fraction = Number(input.value) / 1000
      const seek = () => {
        if (Number.isFinite(player.duration)) player.currentTime = player.duration * fraction
      }
      if (playingEl !== btn) sound(input.dataset.seek, btn)
      if (Number.isFinite(player.duration)) seek()
      else
        player.onloadedmetadata = () => {
          if (playingEl === btn) seek()
          player.onloadedmetadata = null
        }
    }
  })
}

function heading(title, sub) {
  return '<div class="pagehead"><h1>' + title + '</h1><p>' + sub + '</p></div>'
}
function blank(title, sub, action, label) {
  return (
    '<div class="empty">' +
    icon('binoculars', 46) +
    '<h2>' +
    title +
    '</h2><p>' +
    sub +
    '</p>' +
    btn(action, label, 'primary') +
    '</div>'
  )
}
const filters = { all: '全部', fav: '我的收藏', new: '未掌握', passed: '已掌握' }
function guide() {
  return (
    '<div class="wrap page">' +
    heading('鸟类图鉴', esc(area.name) + ' · ' + birds.length + ' 种鸟，按当地常见程度排列') +
    '<div class="filters"><div class="switch">' +
    Object.entries(filters)
      .map(([a, t]) => btn('filter:' + a, t, a === filter ? 'picked' : ''))
      .join('') +
    '</div><label class="search">' +
    icon('search', 20) +
    '<input id="search" type="search" value="' +
    esc(query) +
    '" placeholder="搜索鸟名、学名或科名" aria-label="搜索鸟类"></label></div><div id="grid"></div></div>'
  )
}
function filtered() {
  return birds.filter(
    (b) =>
      (filter === 'all' ||
        (filter === 'fav' && get(b).fav) ||
        (filter === 'new' && !mastered(b)) ||
        (filter === 'passed' && mastered(b))) &&
      [b.name, b.sci, b.family, b.order, b.taxon]
        .join(' ')
        .toLowerCase()
        .includes(query.trim().toLowerCase()),
  )
}
function showGrid() {
  const arr = filtered()
  $('#grid').className = arr.length ? 'grid' : ''
  $('#grid').innerHTML = arr.length
    ? arr
        .map(
          (b) =>
            '<article class="tile">' +
            btn(
              'detail:' + b.i,
              thumb(b) +
                '<span><strong>' +
                esc(b.name) +
                (mastered(b) ? icon('circle-check', 18, 'green') : '') +
                '</strong><em>' +
                esc(b.sci) +
                '</em></span>',
              'tilemain',
            ) +
            book(b) +
            '</article>',
        )
        .join('')
    : blank('没有符合条件的鸟', '试试其他名称或筛选条件。', 'filter:reset', '显示全部')
}
function topFocus(title, index, total) {
  return (
    '<div class="focusline">' +
    ib('exit', 'x', '退出') +
    '<b>' +
    title +
    '</b>' +
    progress(index, total) +
    '<span>' +
    index +
    ' / ' +
    total +
    '</span></div>'
  )
}
const currentBird = () => (tab === 'home' ? activeBird() : card.arr[card.index])
const sex = { male: '雄鸟', female: '雌鸟', '': '性别未标注' }
const soundLabel = { song: '鸣唱', call: '叫声' }
function notes(b) {
  return b.notes.length
    ? (b.generated
        ? btn('sources', icon('sparkles', 15) + 'AI 整理 · 核对原文', 'text-link note-credit')
        : '') +
        '<dl>' +
        ['识别特征', '易混鸟种', '典型生境']
          .map((t, i) => (b.notes[i] ? '<div><dt>' + t + '</dt><dd>' + esc(b.notes[i]) + '</dd></div>' : ''))
          .join('') +
        '</dl>'
    : '<p>该鸟种暂无识别笔记。</p>' +
        (localManager
          ? '<button class="text-link" data-prep="note-bird">' +
            icon('sparkles', 16) +
            '生成辨识要点</button>'
          : '')
}
function reader() {
  const b = currentBird(),
    last = card.index === card.arr.length - 1
  return (
    '<div class="narrow">' +
    topFocus('鸟类图鉴', card.index + 1, card.arr.length) +
    '<article class="panel learn"><div class="title"><div><h1>' +
    esc(b.name) +
    '</h1><em>' +
    esc(b.sci) +
    '</em></div><span>' +
    esc(b.family) +
    '</span>' +
    book(b) +
    '</div>' +
    '<div class="pair">' +
    (b.photos
      .map((p, i) =>
        btn(
          'zoom:' + i,
          thumb(b, '', i) + '<span>' + sex[p.sex] + '</span>' + icon('maximize-2', 18),
          'photo',
        ),
      )
      .join('') || '<p>照片待补充</p>') +
    '</div>' +
    fieldPlayer(b) +
    '<div id="bird-notes">' +
    notes(b) +
    '</div>' +
    '<div class="learnfoot">' +
    btn('sources', icon('info', 17) + '素材与参考资料', 'quiet') +
    btn(
      'master',
      icon(mastered(b) ? 'circle-check' : 'check', 18) + (mastered(b) ? '已掌握' : '标为已掌握'),
      'quiet ' + (mastered(b) ? 'green' : ''),
    ) +
    '</div></article>' +
    '<div class="actions">' +
    btn('prev', '上一种', 'secondary', card.index ? '' : 'disabled') +
    btn('next', last ? '完成浏览' : '下一种', 'primary') +
    '</div></div>'
  )
}
function openCard(arr, index) {
  originY = scrollY
  round = null
  card = { arr, index, from: tab }
  practice()

  render('card')
}

function back() {
  const from = card?.from || round?.from || 'home'
  card = null
  round = null
  render(from, originY)
}
function sources() {
  const b = currentBird()
  const link = (url, t) =>
    /^https?:\/\//.test(url)
      ? '<a href="' + esc(url) + '" target="_blank" rel="noopener noreferrer">' + esc(t) + '</a>'
      : esc(t)
  return modal(
    '素材与参考资料',
    '<div class="refs">' +
      b.photos
        .map(
          (p) =>
            '<p>' +
            link(p.source, 'iNaturalist · ' + sex[p.sex]) +
            '<br>' +
            esc(p.author) +
            ' · ' +
            esc(p.loc) +
            '</p>',
        )
        .join('') +
      b.sounds
        .map(
          (a) =>
            '<p>' +
            link(a.source, 'Xeno-canto · XC' + a.id) +
            ' · ' +
            esc(a.type) +
            '<br>' +
            esc(a.author) +
            ' · ' +
            esc(a.loc) +
            ' · ' +
            link(a.license, a.license.split('licenses/').pop()) +
            '</p>',
        )
        .join('') +
      b.notes
        .slice(3)
        .map(
          (url) =>
            '<p>' + link(url, b.generated ? 'eBird 物种资料 · ' + b.name : '识别特征与生境参考') + '</p>',
        )
        .join('') +
      (b.generated ? '<p>辨识要点由 AI 根据公开资料整理，可能有误，请核对原文。</p>' : '') +
      (b.taxon ? '<p>按海南分布匹配 ' + esc(b.taxon) + '，沿用清单原学名。</p>' : '') +
      '<p>雌雄以观察记录的性别标注为准。录音类型沿用录音者标注，部分录音包含多种声音。</p></div>',
  )
}

const types = {
  photo: ['image', '看图识鸟', '看照片，选出它的名字'],
  voice: ['audio-lines', '听声识鸟', '听录音，选出鸟名'],
  pick: ['images', '看名选图', '哪张照片是它？'],
  soundpic: ['headphones', '听声选图', '听录音，找出对应照片'],
  all: ['sparkles', '综合挑战', '随机混合四种题型'],
}
const auditory = (t) => ['voice', 'soundpic'].includes(t)
const visualAnswers = (t) => ['pick', 'soundpic'].includes(t)
function available(b, t) {
  return (
    (!auditory(t) || b.sounds.length) &&
    (t === 'voice' || b.photos.length) &&
    (!visualAnswers(t) || birds.filter((x) => x.photos.length).length > 1)
  )
}
function score(m) {
  const a = birds.reduce(
    (acc, b) => {
      const v = get(b)[m] || [0, 0]
      return [acc[0] + v[0], acc[1] + v[1]]
    },
    [0, 0],
  )
  return a[1] ? Math.round((a[0] * 100) / a[1]) + '%' : '—'
}
function train() {
  return (
    '<div class="wrap page">' +
    heading('辨识练习', '每轮最多 10 题，答错的鸟会再次出现。') +
    '<div class="modes">' +
    Object.entries(types)
      .map(([k, [i, t, d]]) =>
        btn(
          'train:' + k,
          '<span class="picto">' +
            icon(i, 33) +
            '</span><span><strong>' +
            t +
            '</strong><small>' +
            d +
            '</small></span>' +
            icon('chevron-right'),
          'mode panel',
        ),
      )
      .join('') +
    '</div><section class="panel report"><h2>学习记录</h2>' +
    [
      ['图像正确率', score('eyes')],
      ['声音正确率', score('ears')],
      ['连续学习', streak() + ' 天'],
    ]
      .map(([a, b]) => '<div><strong>' + b + '</strong>' + a + '</div>')
      .join('') +
    '</section></div>'
  )
}
function review() {
  const a = mistakes(),
    saved = birds.filter((b) => get(b).fav)
  return (
    '<div class="wrap page">' +
    heading('错题复习', '按答错次数优先练习，在复习中答对相应题型后移出。') +
    '<div class="filters"><div class="switch">' +
    btn('review:all', '待巩固 ' + a.length, mode === 'all' ? 'picked' : '') +
    btn('review:fav', '收藏 ' + saved.length, mode === 'fav' ? 'picked' : '') +
    '</div>' +
    ((mode === 'all' ? a : saved).length
      ? btn('revise', icon('play', 17, 'fill') + '开始复习', 'primary')
      : '') +
    '</div>' +
    ((mode === 'all' ? a : saved).length
      ? '<div class="reviewlist">' +
        (mode === 'all' ? a : saved)
          .map(
            (b) =>
              '<div class="panel">' +
              birdRow(b) +
              '<p>' +
              (mode === 'all'
                ? get(b)
                    .miss.map((m) => types[m][1])
                    .join(' · ') +
                  '　答错 ' +
                  get(b).wrong +
                  ' 次'
                : mastered(b)
                  ? '已掌握'
                  : '尚未掌握') +
              '</p></div>',
          )
          .join('') +
        '</div>'
      : blank(
          mode === 'all' ? '暂时没有错题' : '还没有收藏',
          '随时可以从图鉴浏览鸟种，或开始一轮专项练习。',
          'go:train',
          '去练习',
        )) +
    '</div>'
  )
}
function question(b, t, pool) {
  if (visualAnswers(t) && pool.filter((x) => x.photos.length).length < 4) pool = birds
  const wrong = shuffle(pool).filter((x) => b.i !== x.i && (!visualAnswers(t) || x.photos.length))
  const related = (x) =>
    x.sci.split(' ')[0] === b.sci.split(' ')[0]
      ? 3
      : x.family && x.family === b.family
        ? 2
        : x.order && x.order === b.order
          ? 1
          : 0
  wrong.sort((x, y) => related(y) - related(x))
  const options = shuffle([b, ...wrong.slice(0, 3)])
  const audio = shuffle(b.sounds)[0]
  return { b, t, audio, options, photos: options.map((x) => shuffle(x.photos)[0]), answer: null }
}
function begin(pool, type = 'all', purpose = 'practice') {
  const lesson = purpose === 'lesson',
    reviewing = purpose === 'review',
    stage = purpose === 'stage'
  let q = [],
    src = shuffle(pool)
  if (reviewing) src.sort((a, b) => (get(b).wrong || 0) - (get(a).wrong || 0))
  const choices = lesson && pool.length >= 4 ? pool : birds
  for (const b of src) {
    let kinds = reviewing
      ? get(b).miss
      : type === 'all'
        ? shuffle(['photo', 'voice', 'pick', 'soundpic'])
        : [type]
    kinds = kinds.filter((k) => available(b, k))
    if (lesson) {
      const eyes = kinds.find((k) => !auditory(k)),
        ears = kinds.find(auditory)
      kinds = [eyes, ears].filter(Boolean)
    } else if (!reviewing) kinds = kinds.slice(0, 1)
    kinds.forEach((k) => q.push(question(b, k, choices)))
    if (!lesson && q.length >= (stage ? 15 : 10)) break
  }
  if (!q.length || birds.length < 2) return say('当前素材不足以生成这组题目')
  if (!reviewing) q = shuffle(q)
  if (!lesson) q = q.slice(0, stage ? 15 : 10)
  card = null
  round = {
    questions: q,
    total: q.length,
    pos: 0,
    correct: 0,
    purpose,
    type,
    pool,
    from: lesson || stage ? 'home' : reviewing || purpose === 'fav' ? 'review' : 'train',
  }
  render('quiz')
}
const now = () => round.questions[round.pos]
function quiz() {
  const { purpose, pos, questions } = round,
    q = now(),
    sound = auditory(q.t),
    pics = visualAnswers(q.t)
  let prompt = sound
    ? btn(
        'play:question',
        '<span class="playicon">' +
          icon('play', 25, 'fill') +
          '</span>' +
          wave(q.audio) +
          '<span class="time">' +
          q.audio.length +
          '</span><i></i>',
        'aud listen',
        'aria-label="播放题目录音"',
      )
    : pics
      ? '<h1 class="asked">' + esc(q.b.name) + '</h1>'
      : btn(
          'zoom:q',
          '<img src="' + q.photos[q.options.indexOf(q.b)].file + '" alt="待识别鸟类">' + icon('maximize-2'),
          'askphoto',
        )
  return (
    '<div class="narrow">' +
    topFocus(
      purpose === 'lesson' ? '第 ' + (level + 1) + ' 关' : purpose === 'stage' ? '阶段复习' : types[q.t][1],
      pos + 1,
      questions.length,
    ) +
    '<div class="panel test"><h2>' +
    types[q.t][2] +
    '</h2>' +
    prompt +
    '<div class="choices ' +
    (pics ? 'pics' : '') +
    '">' +
    q.options
      .map((b, i) =>
        btn(
          'answer:' + i,
          '<b>' +
            'ABCD'[i] +
            '</b>' +
            (pics ? '<img alt="选项 ' + 'ABCD'[i] + '" src="' + q.photos[i].file + '">' : esc(b.name)),
          'choice',
        ),
      )
      .join('') +
    '</div><div id="feedback" aria-live="polite"></div></div></div>'
  )
}
function answer(i) {
  const q = now()
  if (q.answer !== null) return
  q.answer = i
  const b = q.b,
    ok = q.options[i] === b,
    s = get(b),
    kind = auditory(q.t) ? 'ears' : 'eyes'
  const [right, total] = s[kind] || [0, 0]
  let miss = [...(s.miss || [])]
  if (ok) {
    if (round.pos < round.total) round.correct++
    if (round.purpose === 'review') miss = miss.filter((t) => t !== q.t)
  } else {
    if (!miss.includes(q.t)) miss.push(q.t)
    round.questions.push(
      question(b, q.t, round.purpose === 'lesson' && round.pool.length >= 4 ? round.pool : birds),
    )
  }
  put(b, { miss, wrong: (s.wrong || 0) + Number(!ok), [kind]: [right + Number(ok), total + 1] })
  practice()
  $$('.choice').forEach((el, j) => {
    el.disabled = true
    if (q.options[j] === b) el.classList.add('right')
    else if (j === i) el.classList.add('wrong')
    if (visualAnswers(q.t)) el.insertAdjacentHTML('beforeend', '<span>' + esc(q.options[j].name) + '</span>')
  })
  $('#feedback').innerHTML =
    '<div class="feedback ' +
    (ok ? 'good' : 'bad') +
    '"><div><strong>' +
    icon(ok ? 'circle-check' : 'circle-x') +
    (ok ? '答对了！' : '正确答案是 ') +
    esc(b.name) +
    '</strong><p>' +
    esc(b.notes[0] || b.sci) +
    '</p>' +
    (ok
      ? ''
      : '<p>你选的' +
        esc(q.options[i].name) +
        ' · ' +
        esc(q.options[i].notes[0] || q.options[i].sci) +
        '</p>') +
    '</div>' +
    btn('forward', round.pos + 1 === round.questions.length ? '查看结果' : '继续', 'primary') +
    '</div>'
  $('#feedback').scrollIntoView({ block: 'nearest', behavior: 'smooth' })
}
function forward() {
  if (++round.pos < round.questions.length) return render('quiz')
  if (round.purpose === 'lesson') {
    round.pool.forEach((b) => {
      if (round.questions.some((q) => q.b === b)) put(b, { passed: true })
    })
    remember()
  }
  render('result')
}
function result() {
  const lesson = round.purpose === 'lesson',
    next = level + 1 < lessons.length
  const stage = lesson && ((level + 1) % 4 === 0 || !next)
  return (
    '<div class="narrow"><div class="panel result"><div class="trophy">' +
    icon('trophy', 65) +
    '</div><h1>' +
    (lesson ? '第 ' + (level + 1) + ' 关完成！' : '练习完成！') +
    '</h1><p>首次答对 ' +
    round.correct +
    ' / ' +
    round.total +
    ' 题，正确率 ' +
    Math.round((round.correct * 100) / round.total) +
    '%</p><div class="actions">' +
    btn('exit', '返回', 'secondary') +
    (stage
      ? btn('stage', '阶段复习', 'primary')
      : lesson && next
        ? btn('advance', '学习下一关', 'primary')
        : round.purpose === 'review' && !mistakes().length
          ? ''
          : btn('again', '再练一轮', 'primary')) +
    '</div></div></div>'
  )
}
function modal(title, html, wide = false) {
  box.className = wide ? 'wide' : ''
  box.innerHTML =
    '<div class="heading"><h2 id="box-title">' +
    esc(title) +
    '</h2>' +
    ib('close', 'x', '关闭') +
    '</div>' +
    html
  if (!box.open) box.showModal()
}
function chooseArea() {
  modal(
    '目的地',
    LIBRARY.courses
      .map((c) =>
        btn(
          'destination:' + c.id,
          icon('map-pin') +
            '<b>' +
            esc(c.name) +
            '</b><span>' +
            c.birds.length +
            ' 种</span>' +
            (area.id === c.id ? icon('check', 19, 'green') : ''),
          'destination',
        ),
      )
      .join('') +
      '<p class="hint">各行程按所选月份的报告频率排序。跳过生涯列表时保留全部当季鸟种。</p>' +
      btn('storage', icon('database', 18) + '离线与数据管理', 'secondary full'),
  )
}
let playingEl = null
function sound(kind, el) {
  const file = kind === 'question' ? now().audio.file : currentBird().sounds.find((a) => a.kind === kind).file
  if (playingEl === el && !player.paused) return player.pause()
  if (playingEl !== el) {
    player.pause()
    updateAudio(false)
    if (playingEl) {
      const old = playingEl.closest('.soundrow')
      if (old) {
        old.querySelector('.track').style.setProperty('--played', '0%')
        old.querySelector('input').value = 0
        old.querySelector('.time').textContent =
          old.querySelector('.time').dataset.original || old.querySelector('.time').textContent
      }
    }
    playingEl = el
    player.src = file
  }
  player.loop = loopKind === kind
  if (tab === 'home' || tab === 'card') {
    put(currentBird(), { read: true })
    practice()
  }
  player.play().catch((e) => {
    if (e.name !== 'AbortError') say('录音播放失败，请检查离线包是否完整')
  })
}
function updateAudio(on) {
  if (!playingEl) return
  playingEl.classList.toggle('playing', on)
  playingEl.setAttribute('aria-pressed', String(on))
  playingEl.querySelector('.playicon').innerHTML = icon(
    on ? 'pause' : 'play',
    playingEl.classList.contains('listen') ? 25 : 16,
    'fill',
  )
}
player.onpause = () => updateAudio(false)
player.onplay = () => updateAudio(true)
player.ontimeupdate = () => {
  if (!playingEl || !Number.isFinite(player.duration)) return
  const f = player.currentTime / player.duration,
    row = playingEl.closest('.soundrow')
  if (row) {
    row.querySelector('.track').style.setProperty('--played', f * 100 + '%')
    row.querySelector('input').value = Math.round(f * 1000)
    const t = row.querySelector('.time')
    t.dataset.original ||= t.textContent
    t.textContent = player.ended
      ? t.dataset.original
      : Math.floor(player.currentTime / 60) + ':' + formatNo(Math.floor(player.currentTime) % 60)
  } else if (playingEl.querySelector('i')) playingEl.querySelector('i').style.width = f * 100 + '%'
}
document.addEventListener('input', (e) => {
  if (e.target.id === 'search') {
    query = e.target.value
    showGrid()
  }
})
document.addEventListener('keydown', (e) => {
  if (box.open || e.target.matches('input,button,textarea')) return
  if (tab === 'home' && birds.length && ['ArrowRight', 'ArrowLeft'].includes(e.key))
    setSpecies(which + (e.key === 'ArrowLeft' ? -1 : 1))
  if (tab === 'quiz') {
    const n = 'abcd'.indexOf(e.key.toLowerCase())
    if (n >= 0 && n < now().options.length) answer(n)
    if (e.key === 'Enter' && now().answer !== null) forward()
  }
  if (e.key === 'Escape' && ['card', 'quiz'].includes(tab)) back()
})
box.addEventListener('click', (e) => {
  if (e.target === box && e.clientX < box.getBoundingClientRect().left) box.close()
})
document.addEventListener('click', (e) => {
  const el = e.target.closest('button[data-action]')
  if (!el) return
  const [a, arg] = el.dataset.action.split(':'),
    n = Number(arg)
  switch (a) {
    case 'go':
      card = null
      round = null
      mode = 'all'
      if (localManager && arg === 'home' && tab === 'prepare') Prep.firstAvailable()
      render(arg)
      break
    case 'levels':
      allLessons()
      break
    case 'step':
      chooseLevel(level + n)
      break
    case 'level':
      chooseLevel(n)
      break
    case 'choose':
      setSpecies(n)
      break
    case 'picture': {
      const b = activeBird()
      photoIndex = (photoIndex + n + b.photos.length) % b.photos.length
      $('#photoView').innerHTML = photoView(b)
      break
    }
    case 'start':
      originY = 0
      practice()
      begin(lessons[level], 'all', 'lesson')
      break
    case 'detail': {
      const arr =
        tab === 'guide'
          ? filtered()
          : tab === 'review'
            ? mode === 'all'
              ? mistakes()
              : birds.filter((b) => get(b).fav)
            : lessons[level]
      openCard(arr, arr.indexOf(birds[n]))
      break
    }
    case 'mark': {
      const b = birds[n],
        fav = !get(b).fav
      put(b, { fav })
      el.classList.toggle('on', fav)
      el.title = fav ? '取消收藏' : '收藏' + b.name
      el.setAttribute('aria-label', el.title)
      say(fav ? '已添加到收藏' : '已取消收藏')
      if (filter === 'fav' && tab === 'guide') showGrid()
      if (tab === 'review' && mode === 'fav') render(tab, scrollY)
      break
    }
    case 'master': {
      const b = currentBird()
      put(b, { passed: !mastered(b) })
      practice()
      if (tab === 'home') return render('home', scrollY)
      el.classList.toggle('green', mastered(b))
      el.innerHTML =
        icon(mastered(b) ? 'circle-check' : 'check', 18) + (mastered(b) ? '已掌握' : '标为已掌握')
      break
    }
    case 'filter':
      filter = arg === 'reset' ? 'all' : arg
      if (arg === 'reset') query = ''
      render('guide', scrollY)
      break
    case 'prev':
    case 'next':
      if (a === 'next' && card.index === card.arr.length - 1) return back()
      card.index += a === 'prev' ? -1 : 1
      render('card')
      break
    case 'train':
      originY = scrollY
      begin(birds, arg)
      break
    case 'review':
      mode = arg
      render('review')
      break
    case 'revise':
      originY = scrollY
      begin(
        mode === 'all' ? mistakes() : birds.filter((b) => get(b).fav),
        'all',
        mode === 'all' ? 'review' : 'fav',
      )
      break
    case 'answer':
      answer(n)
      break
    case 'forward':
      forward()
      break
    case 'again':
      begin(round.purpose === 'review' ? mistakes() : round.pool, round.type, round.purpose)
      break
    case 'advance':
      round = null
      chooseLevel(level + 1)
      break
    case 'stage':
      begin(lessons.slice(Math.floor(level / 4) * 4, level + 1).flat(), 'all', 'stage')
      break
    case 'exit':
      back()
      break
    case 'sources':
      sources()
      break
    case 'zoom': {
      const pic =
        arg === 'q'
          ? now().photos[now().options.indexOf(now().b)]
          : currentBird().photos[arg === 'home' ? photoIndex : n]
      modal(
        arg === 'q' ? '查看照片' : currentBird().name,
        '<img class="zoom" src="' + pic.file + '" alt="放大照片">',
        true,
      )
      break
    }
    case 'play':
      sound(arg, el)
      break
    case 'repeat':
      loopKind = loopKind === arg ? '' : arg
      $$('.loop').forEach((k) => {
        const on = k.dataset.action === 'repeat:' + loopKind
        k.classList.toggle('on', on)
        k.setAttribute('aria-pressed', String(on))
      })
      player.loop = !!loopKind && playingEl?.dataset.action === 'play:' + arg
      say(loopKind ? '已开启' + soundLabel[arg] + '循环' : '已关闭循环')
      break
    case 'days':
      modal(
        '学习记录',
        '<p>已连续学习 ' +
          streak() +
          ' 天，累计打卡 ' +
          stats.days.length +
          ' 天。</p><p>图像正确率 ' +
          score('eyes') +
          '　声音正确率 ' +
          score('ears') +
          '</p>',
      )
      break
    case 'area':
      chooseArea()
      break
    case 'destination':
      card = null
      round = null
      setArea(arg)
      restorePosition()
      filter = 'all'
      query = ''
      render('home')
      break
    case 'close':
      box.close()
      break
    case 'storage':
      storage()
      break
    case 'export':
      downloadStats()
      break
    case 'import':
      $('#statsfile').click()
      break
    case 'areaform':
      courseForm()
      break
    case 'fetch':
      fetchMedia()
      break
  }
})

let localManager = false
const allMedia = () => Object.values(LIBRARY.details).flatMap((b) => b.photos.concat(b.sounds))
function storage() {
  const mb = allMedia().reduce((sum, i) => sum + i.bytes, 0) / 1048576
  const pics = birds.flatMap((b) => b.photos),
    sounds = birds.flatMap((b) => b.sounds)
  modal(
    '数据与设置',
    '<p>' +
      esc(area.name) +
      ' · ' +
      birds.length +
      ' 种鸟，' +
      pics.length +
      ' 张照片，' +
      sounds.length +
      ' 段录音。全部课程的素材共 ' +
      mb.toFixed(1) +
      ' MB，已保存在本地。</p>' +
      '<p class="hint">性别或声音类型不明确时保留原标注。缺失的录音不出题。仅供个人离线学习，作者和授权见鸟种详情。</p><div class="stack">' +
      (localManager
        ? Prep.tools() +
          btn('areaform', icon('file-spreadsheet') + '导入旧版 Excel 清单', 'secondary') +
          btn('fetch', icon('cloud-download') + '补充当前行程的素材', 'secondary') +
          '<a class="secondary" href="/api/pack" download style="text-align:center;text-decoration:none">导出手机离线包</a><p id="job"></p>'
        : '<p class="hint">如要更换地区或更新已见清单，请在电脑上打开「启动羽习.command」。</p>') +
      '<h2>个人进度</h2><p class="hint">进度仅保存在当前浏览器。换设备时可导出后再导入。</p><div class="actions" style="margin:0">' +
      btn('export', icon('download', 18) + '导出进度', 'secondary') +
      btn('import', icon('upload', 18) + '导入进度', 'secondary') +
      '</div></div><input type="file" accept=".json" hidden id="statsfile"><p id="status" role="status"></p>',
  )
  $('#statsfile').onchange = readStats
  if (localManager) watch()
}
function downloadStats() {
  const a = document.createElement('a')
  a.href = URL.createObjectURL(
    new Blob([JSON.stringify({ version: 1, stats })], { type: 'application/json' }),
  )
  a.download = '羽习进度-' + day() + '.json'
  a.click()
  setTimeout(() => URL.revokeObjectURL(a.href), 10000)
}
async function readStats(e) {
  try {
    const d = JSON.parse(await e.target.files[0].text())
    const s = d.stats
    if (
      d.version !== 1 ||
      !Array.isArray(s.days) ||
      !s.days.every((v) => typeof v === 'string') ||
      !s.birds ||
      !s.places
    )
      throw Error()
    for (const stat of Object.values(s.birds)) {
      if (
        !stat ||
        typeof stat !== 'object' ||
        !['eyes', 'ears'].every(
          (k) =>
            !stat[k] || (Array.isArray(stat[k]) && stat[k].length === 2 && stat[k].every(Number.isFinite)),
        ) ||
        (stat.miss && !stat.miss.every((v) => Object.hasOwn(types, v) && v !== 'all')) ||
        (stat.wrong !== undefined && !Number.isFinite(stat.wrong))
      )
        throw Error()
    }
    if (!Object.values(s.places).every(Number.isInteger)) throw Error()
    modal(
      '导入进度',
      '<p>文件包含 ' +
        s.days.length +
        ' 个学习日。导入会覆盖本设备的进度，建议先备份。</p>' +
        btn('export', '先导出当前进度', 'secondary full') +
        '<button id="replace" class="primary full">确认导入</button>',
    )
    $('#replace').onclick = () => {
      stats = s
      save('yu.stats', stats)
      setArea(chosen)
      render('home')
      say('进度已导入')
    }
  } catch {
    $('#status').textContent = '未能读取文件，请选择羽习导出的 JSON 进度文件。'
  }
}
async function request(path, data) {
  const opts = data
    ? { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(data) }
    : {}
  const res = await fetch('/api/' + path, { ...opts, cache: 'no-store' })
  const body = await res.json()
  if (!res.ok) throw Error(body.error || '操作失败')
  return body
}
let watcher
async function watch() {
  clearTimeout(watcher)
  const el = $('#job')
  if (!el || !box.open) return
  try {
    const r = await request('status')
    const exportLink = box.querySelector('a[download]')
    if (exportLink) exportLink.hidden = r.running
    if (r.total)
      el.textContent = r.running
        ? '有图 ' +
          r.photos +
          ' / ' +
          r.total +
          ' 种' +
          (r.audio ? ' · 有声 ' + r.sounds + ' / ' + r.total + ' 种' : '')
        : r.message
    if (r.running) watcher = setTimeout(watch, 1800)
    else if (r.total && r.version !== datasetVersion) {
      const b = btn('reload', '载入更新', 'secondary full')
      el.insertAdjacentHTML('beforeend', b)
      el.lastElementChild.onclick = () => location.reload()
    }
  } catch {
    el.textContent = '无法连接本地服务。'
  }
}
async function fetchMedia() {
  try {
    await Prep.retry()
    watch()
  } catch (e) {
    $('#job').textContent = e.message
  }
}
function courseForm() {
  modal(
    '清单管理',
    '<form id="regionForm" class="stack"><label>目的地名称<input name="region" maxlength="22" placeholder="例如，海南"></label><label>地区清单（.xlsx，可选）<input type="file" accept=".xlsx" name="area"></label><label>已见鸟种（.xlsx，可选）<input type="file" accept=".xlsx" name="seen"></label><p class="hint">读取首张工作表的中文名和学名。导入同名目的地会更新原课程。仅上传已见清单时，会替换已保存的生涯列表并重新筛选旧版课程。新鸟素材需联网下载，识别笔记仅内置海南这 110 种。</p><button class="primary" type="submit">保存到本机</button><p id="status" role="status"></p></form>',
  )
  $('#regionForm').onsubmit = async (ev) => {
    ev.preventDefault()
    const f = ev.target.elements
    try {
      async function payload(input) {
        const file = input.files[0]
        if (!file) return ''
        if (file.size > 8 * 1024 * 1024) throw Error('每份文件请控制在 8 MB 以内。')
        return new Promise((ok, no) => {
          const r = new FileReader()
          r.onload = () => ok(r.result.split(',')[1])
          r.onerror = no
          r.readAsDataURL(file)
        })
      }
      const result = await request('import', {
        name: f.region.value.trim(),
        area: await payload(f.area),
        seen: await payload(f.seen),
      })
      if (result.id) save('yu.area', result.id)
      location.reload()
    } catch (err) {
      $('#status').textContent = err.message
    }
  }
}
restorePosition()
async function startApp() {
  if (location.protocol === 'http:' && ['127.0.0.1', 'localhost'].includes(location.hostname)) {
    try {
      const r = await request('status')
      if (r.app === 'yuxi') {
        localManager = true
        document.body.classList.add('managed')
        await Prep.init(r)
      }
    } catch (e) {
      say('未能连接羽习本机服务，请重新启动。')
    }
  }
  render(localManager && !area.id ? 'prepare' : 'home')
}
startApp()
