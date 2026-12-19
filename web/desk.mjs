const $ = (s) => document.querySelector(s)
const base = 'https://github.com/MrYakBuilds/return-ops'
const ids = ['ledger', 'policy', 'desk']
let en = localStorage.lang === 'en',
  after = false,
  selection = 'RT-108',
  filter = 'all',
  data
const t = (zh, english) => (en ? english : zh)
const money = (value, unit) =>
  new Intl.NumberFormat('en', { style: 'currency', currency: unit, currencyDisplay: 'narrowSymbol' }).format(
    value / 100,
  )
const b = (what, key, label, active) =>
  '<button data-' + what + '="' + key + '" aria-pressed="' + active + '">' + label + '</button>'
const label = (name, value) => '<div><small>' + name + '</small><b>' + value + '</b></div>'
const state = (s) =>
  ({
    review: t('待审批', 'Review'),
    exceptions: t('异常', 'Exception'),
    approved: t('已预留', 'Reserved'),
    new: t('新建', 'New'),
  })[s]
const tag = (s) =>
  '<span class="tag ' +
  (s === 'exceptions' ? 'warn' : s === 'review' ? 'blue' : '') +
  '">' +
  state(s) +
  '</span>'
const esc = (x) => String(x).replaceAll('&', '&amp;').replaceAll('<', '&lt;').replaceAll('>', '&gt;')
const issue = (k) =>
  ({
    over_balance: t('申请额超过当前余额', 'Request exceeds available balance'),
    missing_proof: t('尚未收到照片', 'Missing photo'),
    policy_missing: t('缺少适用条款', 'No applicable policy'),
    policy_conflict: t('条款要求不一致', 'Policy conflict'),
    outside_window: t('超过申请期限', 'Outside return window'),
  })[k]
const row = (num, title, description) =>
  '<div class="track"><i>' + num + '</i><div><b>' + title + '</b><p>' + description + '</p></div></div>'
function overview(rules) {
  const cols = [
    t('订单', 'Order'),
    t('实付', 'Paid'),
    t('历史退款', 'Credited'),
    t('本次预留', 'Reserved'),
    t('可用', 'Available'),
    t('待处理', 'Pending'),
    t('待处理超额', 'Exposure'),
  ]
  return (
    '<div class="head"><p>' +
    t(
      '同一订单的申请合并计算。点击订单号检查工单，特别留意 OD-107 的两笔申请。',
      'Claims share a balance by order. Select an order to inspect it. OD-107 has two competing claims.',
    ) +
    '</p><button id="download">' +
    t('导出 CSV ↓', 'Export CSV ↓') +
    '</button></div><div class="table" tabindex="0"><table><thead><tr>' +
    cols.map((x) => '<th>' + x + '</th>').join('') +
    '</tr></thead><tbody>' +
    rules
      .map(
        (r) =>
          '<tr><td><button data-order="' +
          r.order +
          '">' +
          r.order +
          '</button> ' +
          r.currency +
          '</td>' +
          ['paid', 'credited', 'reserved', 'available', 'pending', 'exposure']
            .map(
              (k) =>
                '<td class="' +
                (k === 'exposure' && r[k] ? 'alert' : '') +
                '">' +
                money(r[k], r.currency) +
                '</td>',
            )
            .join('') +
          '</tr>',
      )
      .join('') +
    '</tbody></table></div>'
  )
}
function evidence(r) {
  const p = r.report.policy
  return (
    '<section><h3>' +
    t('条款依据', 'Policy sources') +
    ' · ' +
    r.order.market +
    ' / ' +
    r.order.category +
    ' / ' +
    r.case.reason +
    '</h3><p>' +
    t('申请日期 ', 'Filed ') +
    r.case.filed +
    ' · ' +
    t('签收后 ', 'Elapsed ') +
    r.report.partner.age +
    t(' 天', ' days') +
    '</p>' +
    (p.citations
      .map(
        (c) =>
          '<blockquote><b>' +
          c.ref +
          '</b>　' +
          c.start +
          ' → ' +
          (c.end || t('有效', 'Open')) +
          '<p>' +
          esc(c.text) +
          '</p><small>' +
          c.days +
          t(' 天', ' days') +
          ' · ' +
          c.requires.join(' + ') +
          '</small></blockquote>',
      )
      .join('') ||
      '<p>' +
        t(
          '找不到对应市场的规则，保留空结果，转交人工。',
          'No matching market. Return an empty result and refer for review.',
        ) +
        '</p>') +
    '</section>'
  )
}
function inspect(r, mode) {
  const x = r.report,
    f = x.finance,
    p = x.partner,
    e = x.proof
  const m = (v) => money(v, r.order.currency)
  const h =
    '<div class="status"><h2>' +
    r.case.case_id +
    ' <small>/ ' +
    r.order.order_id +
    '</small></h2>' +
    tag(r.state) +
    '</div>'
  const totals =
    '<div class="labels">' +
    label(t('申请额', 'Claim'), m(f.requested)) +
    label(t('复核时可用', 'At review'), m(f.available)) +
    label(t('超额', 'Shortfall'), m(f.shortfall)) +
    '</div>'
  const status =
    x.issues.map(issue).join(' · ') ||
    (r.state === 'approved'
      ? t('已人工审批并预留，未发起支付。', 'Approved and reserved. No payout.')
      : t('规则检查通过，等待人工审批。', 'Checks passed. Awaiting human approval.'))
  if (mode === 1)
    return (
      h +
      evidence(r) +
      '<p>' +
      t('条款检索结果', 'Retrieval result') +
      ' · ' +
      {
        missing: t('无匹配', 'Missing'),
        resolved: t('要求明确', 'Resolved'),
        conflict: t('冲突，保留全部证据', 'Conflict. Preserve all sources.'),
      }[x.policy.status] +
      '</p>'
    )
  const steps =
    row(
      '01',
      t('财务核对', 'Balance check'),
      t('实付 ', 'Paid ') +
        m(f.paid) +
        t('，已退 ', ' · Credited ') +
        m(f.credited) +
        t('，其他预留 ', ' · Reserved ') +
        m(f.paid - f.credited - f.available),
    ) +
    row(
      '02',
      t('条款检索', 'Policy retrieval'),
      p.status === 'resolved'
        ? p.age + t(' 天 / 限期 ', ' days / limit ') + p.allowed + t(' 天', ' days')
        : issue('policy_' + p.status),
    ) +
    row(
      '03',
      t('凭证核对', 'Evidence check'),
      !e.defined
        ? t('等待条款确认', 'Waiting for terms')
        : e.missing.length
          ? issue('missing_proof')
          : t('所需凭证已齐', 'Required evidence present'),
    ) +
    row('04', t('主控分流', 'Supervisor'), status)
  const audit = r.events
    .map(
      (v) =>
        '<span class="mono">v' +
        v.version +
        '　' +
        v.actor +
        '</span>　' +
        (v.detail.kind ? t('补交照片', 'Photo supplied') : state(v.action)),
    )
    .join('<br>')
  return (
    h +
    totals +
    steps +
    evidence(r) +
    '<section><h3>' +
    t('工单记录', 'Audit trail') +
    '</h3>' +
    audit +
    '</section>'
  )
}
function render() {
  const mode = Math.max(0, ids.indexOf(location.hash.slice(1)))
  document.documentElement.lang = t('zh-CN', 'en')
  $('#lang').textContent = t('EN', '中文')
  const items = after ? data.final : data.initial
  const ledger = after ? data.updated : data.ledger
  const metrics = [
    [t('订单', 'Orders'), ledger.length],
    [t('工单', 'Cases'), items.length],
    [t('异常工单', 'Exceptions'), items.filter((x) => x.state === 'exceptions').length],
    [t('人工预留', 'Reserved'), items.filter((x) => x.state === 'approved').length],
  ]
  const tabs = [t('01 对账', '01 Ledger'), t('02 条款', '02 Policy'), t('03 复核', '03 Review')]
  const shown = items.filter((x) => filter === 'all' || filter === x.state)
  const selected = shown.find((x) => x.case.case_id === selection) || shown[0]
  const queue = shown
    .map((x) =>
      b(
        'case',
        x.case.case_id,
        '<span><strong>' +
          x.case.case_id +
          ' · ' +
          money(x.case.amount, x.order.currency) +
          '</strong><small>' +
          x.order.order_id +
          ' / ' +
          x.order.market +
          '</small></span>' +
          tag(x.state),
        x === selected,
      ),
    )
    .join('')
  const intro = t(
    '同一订单有两笔退款，单看都合理。第一笔预留后，第二笔还够退吗？切换处理前后，追踪 RT-108 的余额。',
    'Two claims fit separately. Can both be honored? Switch snapshots and follow RT-108 after the first reservation.',
  )
  const hint =
    mode === 1
      ? t(
          '选择 RT-104 查看冲突条款，或对比 RT-103 和 RT-106 的有效期。',
          'Select RT-104 for conflicting terms. Compare RT-103 and RT-106 for a version change.',
        )
      : t(
          '选择 RT-102 查看补交照片的流程，或切换 RT-108 比较余额。',
          'Follow RT-102 for a missing photo, or RT-108 for a balance change.',
        )
  const controls = ['all', 'exceptions', 'review', 'approved']
    .map((s) => b('filter', s, s === 'all' ? t('全部', 'All') : state(s), filter === s))
    .join('')
  const pane =
    mode === 0
      ? overview(ledger)
      : '<div class="head"><p>' +
        hint +
        '</p><div class="tools">' +
        controls +
        '</div></div><div class="split"><div class="queue">' +
        queue +
        '</div><article aria-live="polite">' +
        (selected ? inspect(selected, mode) : t('此状态没有工单', 'No matching cases')) +
        '</article></div>'
  const top = $('.queue')?.scrollTop || 0
  $('#main').innerHTML =
    '<div class="intro"><div><small>' +
    t('模拟订单 / 离线回放', 'SYNTHETIC ORDERS / OFFLINE REPLAY') +
    '　2026.12</small><h1>Return Ops</h1><p>' +
    intro +
    '</p></div><div class="tools">' +
    b('phase', 0, t('处理前', 'Before'), !after) +
    b('phase', 1, t('处理后', 'After'), after) +
    '</div></div><div class="tiles">' +
    metrics.map(([k, v]) => '<div><small>' + k + '</small><strong>' + v + '</strong></div>').join('') +
    '</div><nav>' +
    tabs.map((x, i) => b('tab', i, x, mode === i)).join('') +
    '<a href="./team.html">' +
    t('04 模型实跑 ↗', '04 Model run ↗') +
    '</a></nav>' +
    pane +
    '<footer><p>' +
    t(
      '回放由 Python 后端生成。这里使用规则模式和虚构条款，不连接商店或支付服务。源码包含本地模型适配器和人工审批 API。',
      'Recorded from the Python backend with fictional policies in rules mode. No shop or payment connection. The source includes an optional local model adapter and a review API.',
    ) +
    '</p><a href="' +
    base +
    '/blob/main/ops/' +
    ids[mode] +
    '.py">' +
    t('查看实现', 'Source code') +
    ' ↗</a></footer>'
  if ($('.queue')) $('.queue').scrollTop = top
  const current = $('.queue [aria-pressed=true]')
  if (current) {
    const panel = $('.queue')
    const offset = current.getBoundingClientRect().top - panel.getBoundingClientRect().top
    if (offset < 0 || offset + current.clientHeight > panel.clientHeight)
      panel.scrollTop += offset - (panel.clientHeight - current.clientHeight) / 2
  }
  if ($('#download'))
    $('#download').onclick = () => {
      const keys = Object.keys(ledger[0])
      const csv = [keys.join(','), ...ledger.map((x) => keys.map((k) => x[k]).join(','))].join('\r\n')
      const a = document.createElement('a')
      a.download = 'demo-minor-units-' + (after ? 'after' : 'before') + '.csv'
      a.href = URL.createObjectURL(new Blob([csv], { type: 'text/csv' }))
      a.click()
      setTimeout(() => URL.revokeObjectURL(a.href), 1000)
    }
}
$('#main').onclick = (e) => {
  const button = e.target.closest('button')
  if (!button || button.id === 'download') return
  const d = button.dataset
  if (d.phase !== undefined) after = !!Number(d.phase)
  if (d.filter) filter = d.filter
  if (d.case) selection = d.case
  if (d.order) {
    selection = (after ? data.final : data.initial).filter((x) => x.order.order_id === d.order).at(-1)
      .case.case_id
    filter = 'all'
    location.hash = 'desk'
    return
  }
  if (d.tab !== undefined) {
    filter = 'all'
    location.hash = ids[d.tab]
  }
  const key = Object.keys(d)[0]
  render()
  const focus = document.querySelector('[data-' + key + '="' + d[key] + '"]')
  focus?.focus({ preventScroll: true })
}
$('#lang').onclick = () => {
  en = !en
  localStorage.lang = t('zh', 'en')
  if (data) render()
}
try {
  const r = await fetch('./replay.json')
  if (!r.ok) throw Error()
  data = await r.json()
  window.addEventListener('hashchange', render)
  render()
} catch {
  $('#main').textContent = t('回放加载失败，请刷新。', 'Could not load the replay. Please refresh.')
}
