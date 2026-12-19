const $ = (s) => document.querySelector(s)
let en = localStorage.lang === 'en',
  page = 0,
  region = 'Asia/Beirut',
  day = '2023-04-01',
  version = '2023b',
  policy = 'exception',
  offline = false,
  caseId = 9,
  flip = false,
  primary,
  second,
  memory
const t = (a, b) => (en ? b : a)
const fmt = (n) => n.toLocaleString('en-US')
const clock = (minutes) => new Date(Date.UTC(2000, 0, 1, 12, minutes)).toISOString().slice(11, 16)
const record = () => primary.index[region]
const offset = (v) => {
  const seq = record().schedules[record().alias[v]]
  const i = (Date.parse(day) - Date.UTC(2023, 0, 1)) / 86400000
  return seq.findLast(([start]) => start <= i)[1]
}
const hot = (v) => memory[policy].keep[region].includes(record().alias[v])
const select = (id, items, current) =>
  '<select id="' +
  id +
  '">' +
  Object.entries(items)
    .map(
      ([k, v]) =>
        '<option value="' + k + '" ' + (String(current) === k ? 'selected' : '') + '>' + v + '</option>',
    )
    .join('') +
  '</select>'
const toggles = (id, items, current) =>
  items
    .map(
      (s, i) =>
        '<button data-' + id + '="' + i + '" aria-pressed="' + (current === i) + '">' + s + '</button>',
    )
    .join('')
const policies = () => ({
  latest: t('仅留末版', 'Last only'),
  fifo: t('最近两份', 'Two newest'),
  coverage: t('覆盖优先', 'Coverage'),
  exception: t('例外优先', 'Exceptions'),
})
const signal = (s, warn = false) => '<div class="signal ' + (warn ? 'warn' : '') + '">' + s + '</div>'
function example() {
  const cards = [
    ['2023a', '15:00', t('修改前', 'Earlier')],
    ['2023b', '14:00', t('指定版本', 'Requested')],
    ['2023c', '15:00', t('撤回后', 'Reverted')],
  ]
  return (
    '<section class="card"><small>ASIA / BEIRUT　·　2023-04-01　·　12:00 UTC</small><div class="triptych">' +
    cards
      .map(
        ([v, x, n], i) =>
          '<div class="' +
          (i === 1 ? 'target' : '') +
          '"><small>' +
          v +
          '</small><strong>' +
          x +
          '</strong><span>' +
          n +
          '</span></div>',
      )
      .join('') +
    '</div><p>' +
    t(
      '要复现 2023b 当时给出的当地时间，两条缓存却来自 2023a 和 2023c。它们都说 15:00。若只在答案不同时才查，就会错过这次撤回。',
      'Two cached releases, 2023a and 2023c, agree on 15:00. The request asks for the answer under 2023b. A disagreement-only check misses the rollback.',
    ) +
    '</p>' +
    signal(
      offline
        ? t(
            '档案不可用，缺少指定版本的证据。暂停回答。',
            'Archive unavailable. No matching evidence. Abstain.',
          )
        : t(
            '查证结果 · 2023b 为 UTC+02，当地时间 14:00。',
            'Archive result · 2023b uses UTC+02, local time 14:00.',
          ),
      offline,
    ) +
    '<div class="actions"><button id="toggle">' +
    (offline ? t('恢复档案', 'Restore archive') : t('模拟档案离线', 'Simulate outage')) +
    '</button><button id="demo">' +
    t('试试其他时区', 'Explore zones') +
    ' →</button></div></section>' +
    '<h2>' +
    t('如果直接忘记旧版本呢？', 'What if older releases disappear?') +
    '</h2><div class="card"><div class="stats">' +
    [
      [197280, t('逐项核对', 'Cross-checks')],
      [primary.totals.latest, t('只用末版答错', 'Newest errors')],
      [primary.totals.majority, t('多数表决答错', 'Majority errors')],
    ]
      .map(([n, s]) => '<div><small>' + s + '</small><strong>' + fmt(n) + '</strong></div>')
      .join('') +
    '</div><p>' +
    t(
      '这里检查的是历史版本对 UTC 正午的换算。10 个版本、18 个时区、1,096 天。每一项都对比了 IANA 源文件编译结果与对应 Python 数据包。两个渠道使用同一套上游规则。',
      'Ten versions × 18 zones × 1,096 days. Each historical UTC-noon conversion was compared across compiled IANA sources and Python wheels. Both share the same upstream data.',
    ) +
    '</p></div>'
  )
}
function retention() {
  const keep = memory[policy],
    included = hot(version)
  return (
    '<section class="card"><h3>' +
    t('把常用记忆限制在每个地区两份日历', 'A two-calendar budget per region') +
    '</h3><p>' +
    t(
      '保留末版，另一个位置可以留给最近的不同日历、覆盖版本最多的日历，或最能保住历史例外的一份。只合并整个测试期逐日正午都相同的日历，原始版本号仍可查。',
      'Keep the last calendar, then the most recent distinct one, the one shared by most editions, or the one covering the most exceptions to the last. Merge only identical noon sequences across the full test horizon. Every edition keeps its identity.',
    ) +
    '</p>' +
    '<div class="picks"><label>' +
    t('时区', 'Zone') +
    select('region', Object.fromEntries(Object.keys(primary.index).map((x) => [x, x])), region) +
    '</label><label>' +
    t('日期 · UTC 正午', 'Date · noon UTC') +
    '<input type="date" id="day" value="' +
    day +
    '" min="2023-01-01" max="2025-12-31"></label><label>' +
    t('保留策略', 'Retention') +
    select('policy', policies(), policy) +
    '</label></div>' +
    '<div class="versions">' +
    Object.keys(record().alias)
      .map(
        (v) =>
          '<button class="' +
          (hot(v) ? '' : 'cold') +
          '" data-v="' +
          v +
          '" aria-pressed="' +
          (version === v) +
          '">' +
          v +
          '<b>' +
          clock(offset(v)) +
          '</b><span>' +
          (hot(v) ? t('常用', 'Hot') : t('归档', 'Archived')) +
          ' · #' +
          (record().alias[v] + 1) +
          '</span></button>',
      )
      .join('') +
    '</div>' +
    signal(
      version +
        ' · ' +
        (included
          ? t('常用记忆命中', 'Cache hit')
          : offline
            ? t('档案不可用，停止回答', 'Archive unavailable. Abstain.')
            : t('按版本回查档案', 'Read archived version')) +
        (included || !offline ? ' → ' + clock(offset(version)) : ''),
      !included && offline,
    ) +
    '<div class="actions"><button id="toggle">' +
    (offline ? t('恢复档案', 'Reconnect') : t('模拟档案离线', 'Simulate outage')) +
    '</button></div><p class="sub">' +
    t(
      '上方列出完整参考答案供核对。选择 America/Nuuk 或 Asia/Gaza，比较不同策略会把哪一版移入档案。',
      'The grid shows reference answers for inspection. Try America/Nuuk or Asia/Gaza to see which releases move into the archive.',
    ) +
    '</p></section>' +
    '<h2>' +
    t('保留哪一份，代价不同', 'Retention trade-offs') +
    '</h2><div class="card"><table class="report"><thead><tr>' +
    [t('策略', 'Policy'), t('日历', 'Slots'), t('命中', 'Hits'), t('例外命中', 'Exceptions')]
      .map((x) => '<th>' + x + '</th>')
      .join('') +
    '</tr></thead><tbody>' +
    Object.entries(memory)
      .map(
        ([k, r]) =>
          '<tr class="' +
          (k === policy ? 'keep' : '') +
          '"><td>' +
          policies()[k] +
          '</td><td>' +
          r.slots +
          '</td><td>' +
          fmt(r.hits) +
          '</td><td>' +
          fmt(r.protected) +
          '</td></tr>',
      )
      .join('') +
    '</tbody></table><p class="sub">' +
    t(
      '180 份日历合并为 33 份不同内容。按全量查询等权计，例外是历史答案与末版不同的 14,447 项。命中计算本地可直接作答的次数。',
      '180 zone-edition pairs yield 33 distinct calendars. Hits count local answers over the full grid. Exceptions are the 14,447 queries where the last edition would be wrong.',
    ) +
    '</p></div>'
  )
}
const labels = () => ({
  latest: t('信较新卡片', 'Newer card'),
  disagree: t('分歧才查', 'Disagree'),
  model: t('原始提示', 'First prompt'),
  raw: t('原始提示', 'First prompt'),
  compact: t('精简提示', 'Compact'),
  flip: t('换序', 'Reversed'),
  guard: t('精简＋校验', 'Guarded'),
  exact: t('匹配版本', 'Exact ID'),
  cert: t('核对等价日历', 'Equivalent'),
  offline: t('档案离线', 'Outage'),
})
function table(d, keys) {
  return (
    '<table class="report"><thead><tr>' +
    [t('方法', 'Policy'), t('答对', 'Right'), t('有据', 'Proven'), t('查档', 'Reads'), t('拒答', 'Abstain')]
      .map((x) => '<th>' + x + '</th>')
      .join('') +
    '</tr></thead><tbody>' +
    keys
      .map((k) => {
        const v = d.scores[k]
        return (
          '<tr class="' +
          (k === 'cert' || (k === 'exact' && d === primary) ? 'keep' : '') +
          '">' +
          [labels()[k], v.correct ?? v.right, v.grounded ?? v.valid, v.reads, v.abstain]
            .map((x) => '<td>' + x + '</td>')
            .join('') +
          '</tr>'
        )
      })
      .join('') +
    '</tbody></table>'
  )
}
function experiments() {
  const r = second.rows[caseId]
  const cards = flip ? r.cards.slice().reverse() : r.cards
  const a = flip ? r.flip : r.compact
  const value = a === 'C' ? r.answer : cards[a === 'A' ? 0 : 1][1]
  const evidence = a === 'C' || cards[a === 'A' ? 0 : 1][0] === r.want
  return (
    '<section class="card"><h3>' +
    t('第一轮 · 144 个刻意挑选的难例', 'Round 1 · 144 diagnostic probes') +
    '</h3><p>' +
    t(
      'Qwen3-4B 每次都选择查档。它答对了所有问题，但比精确匹配多查 72 次。',
      'Qwen3-4B always called the archive. It got every answer right and used 72 more reads than release matching.',
    ) +
    '</p>' +
    table(primary, ['latest', 'disagree', 'model', 'exact']) +
    '</section>' +
    '<section class="card"><h3>' +
    t('复测 · 120 个未重复的地区日期组合', 'Round 2 · 120 new zone-date pairs') +
    '</h3><p>' +
    t(
      '精简提示只给版本号、复用示例和查档成本。模型从未选右侧卡片。对调左右位置后，40 次决定发生变化，查档次数从 90 升至 110。试试下方第 10 题。',
      'The compact prompt uses release codes, worked examples and a lookup cost. The model never picked the right card. Swapping cards changed 40 decisions and increased reads from 90 to 110. Try query 10 below.',
    ) +
    '</p>' +
    table(second, ['raw', 'compact', 'flip', 'guard', 'exact', 'cert', 'offline']) +
    '<p class="sub">' +
    t(
      '有据指答案正确且能追溯到指定版本或已核实的等价日历。等价关系依赖事先核对全部 197,280 项。表中只计答题时的查档请求。离线是故障演练。',
      'Proven means correct with a matching release or verified equivalent. Equivalence requires all 197,280 checks up front. Counts are query-time tool requests. Outage is injected.',
    ) +
    '</p></section>' +
    '<h2>' +
    t('重看模型的一次选择', 'Replay a model choice') +
    '</h2><div class="card"><div class="picks">' +
    select(
      'caseId',
      Object.fromEntries(second.rows.map((x, i) => [i, i + 1 + ' · ' + x.zone + ' · ' + x.day])),
      caseId,
    ) +
    '<button id="flip">' +
    t('对调卡片', 'Swap cards') +
    '</button></div><p>' +
    t('要求复现', 'Requested') +
    ' <b>' +
    r.want +
    '</b>　·　12:00 UTC</p><div class="triptych">' +
    [...cards, [r.want, r.answer]]
      .map(
        ([v, m], i) =>
          '<div class="' +
          (i === 2 ? 'target' : '') +
          '"><small>' +
          ['A', 'B', t('参考', 'Reference')][i] +
          ' · ' +
          v +
          '</small><strong>' +
          clock(m) +
          '</strong></div>',
      )
      .join('') +
    '</div>' +
    signal(
      t('模型选择', 'Model picked') +
        ' ' +
        a +
        (a === 'C' ? ' · read_release()' : '') +
        ' → ' +
        clock(value) +
        ' · ' +
        (evidence ? t('有版本依据', 'Source verified') : t('版本不符，需回查', 'Mismatch. Verify again.')),
      !evidence,
    ) +
    '</div>'
  )
}
function draw() {
  document.documentElement.lang = t('zh-CN', 'en')
  $('#lang').textContent = t('EN', '中文')
  $('#lab').innerHTML =
    '<div class="intro"><small>FIELDNOTES / IANA TZDB · QWEN3-4B</small><h1>' +
    t(
      '<span class="together">两条记忆都说三点，</span><span class="together">还要查吗？</span>',
      'Both memories say 3 pm. Check again?',
    ) +
    '</h1><p>' +
    t(
      '跨境订单复盘有时要还原当时系统使用的规则。黎巴嫩的夏令时安排在两个相邻版本中先改后撤，正好可以测试主控会不会误删短暂生效的知识。',
      'A cross-border audit may require the exact rules a system once used. A brief revision to Lebanon’s daylight saving rules tests whether an agent keeps short-lived knowledge.',
    ) +
    '</p></div><nav>' +
    toggles(
      'tab',
      [t('01 版本冲突', '01 Conflict'), t('02 选择性遗忘', '02 Retention'), t('03 模型实测', '03 Model')],
      page,
    ) +
    '</nav>' +
    (page === 0 ? example() : page === 1 ? retention() : experiments()) +
    '<footer><a href="https://github.com/MrYakBuilds/return-ops/blob/main/study/CONFLICT.md">' +
    t('论文与代码', 'Study') +
    ' ↗</a><a href="https://data.iana.org/time-zones/tzdb/NEWS">IANA ↗</a><a href="./conflict.json">144 · JSON</a><a href="./recheck.json">120 · JSON</a><a href="./meta.html">Metacognition ↗</a></footer>'
}
$('#lab').onclick = (e) => {
  const b = e.target.closest('button')
  if (!b) return
  if (b.dataset.tab !== undefined) page = +b.dataset.tab
  if (b.dataset.v) version = b.dataset.v
  if (b.id === 'toggle') offline = !offline
  if (b.id === 'demo') {
    page = 1
    region = 'Asia/Beirut'
    version = '2023b'
    day = '2023-04-01'
  }
  if (b.id === 'flip') flip = !flip
  draw()
}
$('#lab').onchange = (e) => {
  const { id, value } = e.target
  if (id === 'region') region = value
  if (id === 'policy') policy = value
  if (id === 'caseId') caseId = Number(value)
  if (id === 'day' && value && e.target.validity.valid) day = value
  draw()
}
try {
  ;[primary, second, memory] = await Promise.all(
    ['conflict', 'recheck', 'retention'].map(async (k) => {
      const r = await fetch('./' + k + '.json')
      if (!r.ok) throw Error()
      return r.json()
    }),
  )
  $('#lang').onclick = () => {
    en = !en
    localStorage.lang = t('zh', 'en')
    draw()
  }
  draw()
} catch {
  $('#lab').textContent = t('记录加载失败，请刷新', 'Replay failed to load.')
}
