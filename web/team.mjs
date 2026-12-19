const $ = (s) => document.querySelector(s)
let en = localStorage.lang === 'en',
  page = 0,
  ticket = 1,
  trial = 0,
  row = 0,
  step = 0
const t = (a, b) => (en ? b : a)
const safe = (x) => String(x).replaceAll('&', '&amp;').replaceAll('<', '&lt;').replaceAll('>', '&gt;')
const detail = (title, obj) =>
  '<details><summary>' + title + '</summary><pre>' + safe(JSON.stringify(obj, null, 2)) + '</pre></details>'
const btn = (k, i, active, text) =>
  '<button data-key="' +
  k +
  '" data-index="' +
  i +
  '" aria-pressed="' +
  (active === i) +
  '">' +
  text +
  '</button>'
const role = (k) =>
  ({
    finance: t('财务', 'Finance'),
    balance: t('财务', 'Finance'),
    terms: t('条款', 'Terms'),
    proof: t('凭证', 'Proof'),
    evidence: t('凭证', 'Proof'),
    lead: t('主控', 'Lead'),
  })[k]
const route = (k) =>
  ({
    A: t('送人工审批', 'Human approval'),
    B: t('财务复核', 'Finance'),
    C: t('条款复核', 'Policy'),
    D: t('补交凭证', 'Evidence'),
  })[k]
const action = (k) =>
  ({ pass: t('通过', 'Clear'), escalate: t('转人工', 'Refer'), inspect: t('请求工具', 'Inspect') })[k]
const pill = (txt, warn) => '<span class="tag ' + (warn ? 'warn' : '') + '">' + txt + '</span>'
const issue = (k) =>
  ({
    missing_proof: t('缺少破损照片', 'Missing damage photo'),
    outside_window: t('超过时限', 'Outside window'),
    policy_missing: t('条款缺失', 'No clause'),
    policy_conflict: t('条款冲突', 'Conflicting clauses'),
    over_balance: t('金额超限', 'Insufficient balance'),
  })[k] || k
const get = async (n) => {
  const r = await fetch(n + '.json')
  if (!r.ok) throw Error('replay missing')
  return r.json()
}
const roles = ['finance', 'terms', 'proof']
let first, second, desk, retries
function real() {
  const s = desk[ticket],
    fix = retries.find((x) => x.case === s.case),
    r = s.report
  const menu = desk
    .map((x, i) => btn('ticket', i, ticket, x.case + (retries.some((y) => y.case === x.case) ? ' *' : '')))
    .join('')
  const lanes = ['balance', 'terms', 'evidence']
    .map((key, i) => {
      const calls = s.calls.filter((x) => x.role === key)
      const comment = [
        t('申请 ', 'Asked ') +
          r.finance.requested +
          t(' 分，可用 ', ' minor units, available ') +
          r.finance.available,
        t('已过 ', 'Elapsed ') +
          r.partner.age +
          t(' 天，限期 ', ' days, limit ') +
          (r.partner.allowed ?? '—'),
        r.proof.defined
          ? r.proof.missing.length
            ? t('缺照片', 'No photo')
            : t('凭证齐全', 'Complete')
          : t('规则未确定', 'Unknown requirements'),
      ][i]
      return (
        '<article class="' +
        (fix?.role === key ? 'active' : '') +
        '"><small>0' +
        (i + 1) +
        ' / ' +
        role(key) +
        '</small><p>' +
        comment +
        '</p>' +
        calls.map((c) => pill(action(c.action), c.action !== 'pass')).join(' → ') +
        detail(t('模型输入与输出', 'Model input and output'), calls) +
        '</article>'
      )
    })
    .join('')
  const next = r.issues.length ? r.issues.map(issue).join(' · ') : t('送人工审批', 'Send for human approval')
  return (
    '<div class="head"><p>' +
    t(
      '九张模拟工单在 Return Ops 后端实跑。星号标记三个模型角色都放行、业务检查却拦下的工单。',
      'Nine synthetic cases ran through the actual desk. Stars mark unanimous model clears blocked by business checks.',
    ) +
    '</p></div><div class="tools rounds">' +
    menu +
    '</div><div class="scene"><h2>' +
    s.case +
    ' · ' +
    t('角色建议', 'Specialist advice') +
    '</h2><div class="lanes">' +
    lanes +
    '</div><div class="result"><b>' +
    t('系统分流 → ', 'System route → ') +
    next +
    '</b><p>' +
    t(
      '模型只能建议。主控在这里执行硬性约束，审批仍由人完成。',
      'These votes are advisory. The desk enforces hard constraints and retains human approval.',
    ) +
    '</p></div>' +
    (fix
      ? '<section><h3>' +
        t('拦截后复盘', 'Feedback after the block') +
        '</h3><p>' +
        t('模型复盘与修订原文', 'Model feedback and revised instruction') +
        '</p><blockquote>' +
        safe(fix.lesson) +
        '</blockquote><blockquote>' +
        safe(fix.instruction) +
        '</blockquote>' +
        (s.case === 'RT-106'
          ? '<p class="bad">' +
            t(
              '人工复核：age 在这里是签收后天数。模型误读为用户年龄，虽然重试改判，这条指令仍不能采用。',
              'Human review: age means days since delivery. The model mistook this for the customer’s age. Discard this instruction despite the changed vote.',
            ) +
            '</p>'
          : '') +
        '<div class="outcome">' +
        role(fix.role) +
        '　' +
        action('pass') +
        ' → <b>' +
        action(fix.retry) +
        '</b></div><p>' +
        t(
          '只重试这张已知错题。这个结果不能衡量新订单上的效果。',
          'Same-case retry after feedback. This cannot measure generalization.',
        ) +
        '</p></section>'
      : '') +
    detail(t('完整裁决记录', 'Full decision record'), s.report) +
    '</div>'
  )
}
function handoff(record) {
  return (
    '<div class="lanes">' +
    roles
      .map(
        (k, i) =>
          '<article><small>0' +
          (i + 1) +
          ' / ' +
          role(k) +
          '</small>' +
          pill(action(record[k].vote === 'A' ? 'pass' : 'escalate'), record[k].vote !== 'A') +
          detail(t('收到的材料', 'Input'), record[k]) +
          '</article>',
      )
      .join('') +
    '</div><div class="result"><b>' +
    t('主控收到的交接', 'What the lead received') +
    '</b><p>' +
    roles
      .map((k) => role(k) + ' ' + action(record.lead.input[k] === 'clear' ? 'pass' : 'escalate'))
      .join(' · ') +
    '</p><h3>→ ' +
    route(record.lead.vote) +
    '</h3>' +
    detail(t('交接原文', 'Handoff data'), record.lead) +
    '</div>'
  )
}

function evolution() {
  const d = trial === 0 ? first : second
  const r = d.rounds[step]
  const changes = r.role
    ? { [r.role]: { ...r.edit, lesson: r.lesson, cases: r.examples, examples: [] } }
    : r.changes
  const source = r.parent ? d.rounds[r.parent - 1].traces : d.baseline
  const gate = d.rows.filter((x) => x.split === 'gate')
  const tiles = gate
    .map((x) =>
      btn(
        'gate',
        gate.indexOf(x),
        row,
        x.id +
          '<span class="' +
          (r.traces[x.id].lead.vote === x.target ? 'good' : 'bad') +
          '">' +
          (r.traces[x.id].lead.vote === x.target ? '✓' : '×') +
          '</span>',
      ),
    )
    .join('')
  const item = gate[row]
  return (
    '<p>' +
    t(
      '每一轮都从上次保留的版本出发。复盘只看 12 张开发工单。只有选版集答对更多且错误放行没有增加，才保留新版本。',
      'Each round starts from the last retained version. Feedback uses 12 fit cases. Keep an edit only with more correct routes and no additional false clears on the gate.',
    ) +
    '</p>' +
    '<div class="rounds tools">' +
    d.rounds
      .map((x, i) =>
        btn(
          'step',
          i,
          step,
          t('第 ', 'Round ') +
            (i + 1) +
            ' · ' +
            (x.result === 'keep' ? t('保留', 'Keep') : t('回滚', 'Roll back')),
        ),
      )
      .join('') +
    '</div>' +
    '<div class="scene"><div class="status"><h2>v' +
    r.parent +
    ' → v' +
    r.version +
    '</h2>' +
    pill(r.result === 'keep' ? t('保留', 'Kept') : t('回滚', 'Rolled back'), r.result !== 'keep') +
    '</div>' +
    '<div class="outcome">' +
    t('选版集答对', 'Gate correct') +
    ' <b>' +
    r.before.correct +
    ' → ' +
    r.after.correct +
    ' / 12</b> · ' +
    t('错误放行', 'False clears') +
    ' ' +
    r.before.false_clear +
    ' → ' +
    r.after.false_clear +
    '</div>' +
    '<p>' +
    (trial
      ? t(
          '第二套方案增加金额与天数工具、明确的交接格式。第二轮再加入带正确标签的开发集示例。',
          'Protocol II adds balance and calendar tools plus an explicit handoff format. Round two adds corrected fit examples.',
        )
      : t(
          '第一套方案每轮挑选一个出错角色。模型写复盘和新指令，自行选择是否调用辅助工具。',
          'Protocol I revises one role at a time. The model writes a lesson, a new instruction and chooses whether to use a tool.',
        )) +
    '</p>' +
    Object.entries(changes)
      .map(
        ([name, c]) =>
          '<section><h3>' +
          role(name) +
          ' · ' +
          c.cases.join(' / ') +
          '</h3><small>' +
          t('模型复盘原文', 'MODEL FEEDBACK') +
          '</small><p>' +
          safe(c.lesson) +
          '</p><blockquote>' +
          safe(c.instruction) +
          '</blockquote>' +
          (name === 'finance' && trial === 0
            ? '<p class="bad">' +
              t(
                '人工复核：这条修改把已退款错误地加回余额，已回滚。',
                'Human check: the edit adds credits instead of subtracting them. Rolled back.',
              ) +
              '</p>'
            : '') +
          (c.examples.length ? detail(t('本轮携带的示例', 'Examples in context'), c.examples) : '') +
          '</section>',
      )
      .join('') +
    '</div>' +
    '<h3>' +
    t('逐张检查选版集', 'Inspect the gate') +
    '</h3><div class="case-list">' +
    tiles +
    '</div><p>' +
    item.id +
    ' · ' +
    t('目标', 'Target') +
    ' ' +
    route(item.target) +
    ' · ' +
    t('上一版', 'Parent') +
    ' ' +
    route(source[item.id].lead.vote) +
    '</p>' +
    handoff(r.traces[item.id])
  )
}
const aggregate = (x) => roles.map((k, i) => (x[k].vote === 'B' ? 'BCD'[i] : '')).find(Boolean) || 'A'
function testView() {
  const d = trial ? second : first,
    rows = d.rows.filter((x) => x.split === 'test')
  const a = d.test,
    item = rows[row],
    x = a.original[item.id],
    y = a.final[item.id]
  const scores = (split, id, i) => rows.filter((o) => a[split][o.id][id].vote === o.gold[i]).length
  const count = (key) => rows.filter((o) => aggregate(a[key][o.id]) === o.target).length
  const tiles = rows
    .map((v, i) =>
      btn(
        'test',
        i,
        row,
        v.id +
          '<span class="' +
          (a.final[v.id].lead.vote === v.target ? 'good' : 'bad') +
          '">' +
          route(a.final[v.id].lead.vote) +
          '</span>',
      ),
    )
    .join('')
  return (
    '<div class="scene"><h2>' +
    t('冻结后再测', 'After version selection') +
    ' · v' +
    d.selected +
    '</h2><div class="outcome">' +
    t('主控分流正确', 'Lead correct') +
    ' <b>' +
    a.before.correct +
    ' → ' +
    a.after.correct +
    ' / ' +
    rows.length +
    '</b>' +
    t('错误放行', 'False clears') +
    ' ' +
    a.before.false_clear +
    ' → ' +
    a.after.false_clear +
    '</div>' +
    '<p>' +
    t(
      '主控没有把任何一张留出工单送往正常审批。零错误放行也伴随着正常工单被错分。',
      'The lead never chose the normal approval queue on holdout. Zero false clears came with unnecessary escalations.',
    ) +
    '</p>' +
    '<div class="lanes">' +
    roles
      .map(
        (k, i) =>
          '<article><small>' +
          role(k) +
          '</small><div class="score">' +
          scores('original', k, i) +
          ' → ' +
          scores('final', k, i) +
          ' / ' +
          rows.length +
          '</div></article>',
      )
      .join('') +
    '</div>' +
    '<p>' +
    t(
      '事后对照：保留模型的三份判断，只把最后一步换成固定的财务、条款、凭证优先级。正确数为 ',
      'Post-hoc comparison: keep the three model decisions and apply a fixed priority order only at handoff. Correct routes: ',
    ) +
    count('original') +
    ' → ' +
    count('final') +
    ' / ' +
    rows.length +
    t('。这项对照没有参与选版。', '. This comparison did not select the version.') +
    '</p></div>' +
    '<div class="case-list">' +
    tiles +
    '</div><div class="scene"><h2>' +
    item.id +
    ' · ' +
    t('目标', 'Target') +
    ' ' +
    route(item.target) +
    '</h2><p>' +
    safe(item.message) +
    '</p><div class="outcome">' +
    t('主控', 'Lead') +
    ' ' +
    route(x.lead.vote) +
    ' → ' +
    route(y.lead.vote) +
    ' · ' +
    t('固定优先级', 'Priority') +
    ' ' +
    route(aggregate(y)) +
    '</div>' +
    handoff(y) +
    detail(t('对比初始版本', 'Inspect baseline'), x) +
    '</div>'
  )
}
function draw() {
  document.documentElement.lang = t('zh-CN', 'en')
  $('#lang').textContent = t('EN', '中文')
  const totals = [
    [t('模型', 'Model'), 'Qwen3 4B'],
    [t('原系统工单', 'Desk cases'), '9'],
    [t('改版尝试', 'Edit attempts'), '5'],
    [t('新题分流', 'New routes'), '5 / 16'],
  ]
  const header =
    '<div class="intro"><div><small>RETURN OPS / QWEN3-4B-INSTRUCT-2507 · TESLA T4</small><h1>' +
    t('三个角色都同意，仍然会错', 'When three agents agree and fail') +
    '</h1><p>' +
    t(
      '缺照片的工单为什么会通过？查看模型建议、业务拦截、失败复盘和提示词修改。这里展示真实模型处理模拟工单的记录，不会触发退款。',
      'Why did a case with no photo pass? Replay the votes, interventions and edits from real model inference on synthetic cases. No payments are triggered.',
    ) +
    '</p></div></div>' +
    '<div class="tiles">' +
    totals.map(([k, v]) => '<div><small>' + k + '</small><strong>' + v + '</strong></div>').join('') +
    '</div>' +
    '<nav>' +
    [t('01 工单联调', '01 Desk'), t('02 复盘改版', '02 Edits'), t('03 新题检验', '03 Holdout')]
      .map((x, i) => btn('page', i, page, x))
      .join('') +
    '<a href="./lead.html">' + t('04 主控对照 ↗', '04 Lead audit ↗') + '</a></nav>'
  const group =
    page === 0
      ? ''
      : '<div class="tools rounds">' +
        btn('trial', 0, trial, t('第一套 · 单角色修改', 'I · Single role')) +
        btn('trial', 1, trial, t('第二套 · 联合修正', 'II · Team repair')) +
        '</div>'
  $('#main').innerHTML =
    header +
    group +
    (page === 0 ? real() : page === 1 ? evolution() : testView()) +
    '<footer><p>' +
    t(
      '同一模型分角色运行。第一套测试 12 张，第二套另写 16 张，不能直接比较两组分数。仅调整提示词、工具和示例，不更新模型权重。',
      'One model, separate roles. The studies use different holdouts of 12 and 16. Compare versions within each study. Only prompts, tools and examples change.',
    ) +
    '</p><a href="https://github.com/MrYakBuilds/return-ops/tree/main/study">' +
    t('代码与实验记录', 'Code and runs') +
    ' ↗</a></footer>'
}
$('#main').onclick = (e) => {
  const b = e.target.closest('button')
  if (!b) return
  const k = b.dataset.key,
    i = Number(b.dataset.index)
  if (k === 'page') {
    page = i
    trial = 1
    step = 1
    row = page === 2 ? 3 : 0
  }
  if (k === 'ticket') ticket = i
  if (k === 'trial') {
    trial = i
    step = i ? 1 : 0
    row = 0
  }
  if (k === 'step') {
    step = i
    row = 0
  }
  if (k === 'test' || k === 'gate') row = i
  draw()
  document.querySelector('[data-key="' + k + '"][data-index="' + i + '"]')?.focus({ preventScroll: true })
}
try {
  ;[first, second, desk, retries] = await Promise.all(['team-run', 'repair', 'bridge', 'retry'].map(get))
  $('#lang').onclick = () => {
    en = !en
    localStorage.lang = t('zh', 'en')
    draw()
  }
  draw()
} catch (e) {
  $('#main').textContent = t('无法读取回放，请刷新。', 'Could not read the replay. Please refresh.')
  console.error(e)
}
