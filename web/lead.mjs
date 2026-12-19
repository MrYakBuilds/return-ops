const $ = (s) => document.querySelector(s)
let d,
  models,
  en = localStorage.lang === 'en',
  page = 0,
  size = 1,
  variant = 2,
  index = 0,
  round = 0
const t = (a, b) => (en ? b : a)
const escape = (x) => String(x).replaceAll('&', '&amp;').replaceAll('<', '&lt;').replaceAll('>', '&gt;')
const routes = (k) =>
  ({ A: t('人工审批', 'Review'), B: t('财务', 'Finance'), C: t('条款', 'Policy'), D: t('补凭证', 'Proof') })[
    k
  ]
const modes = ['original', 'removed', 'balanced', 'explicit', 'selected']
const title = (i) =>
  [
    t('旧提示', 'Legacy'),
    t('移除示例', 'No demos'),
    t('均衡示例', 'Balanced'),
    t('明确优先级', 'Explicit'),
    t('选定版', 'Selected'),
  ][i]
const button = (key, i, current, label) =>
  '<button data-key="' +
  key +
  '" data-i="' +
  i +
  '" aria-pressed="' +
  (i === current) +
  '">' +
  label +
  '</button>'
const options = (key, list, current) =>
  '<div class="tools rounds">' + list.map((x, i) => button(key, i, current, x)).join('') + '</div>'
const oldScore = () => d.fixture.cases.filter((c) => c.recorded === c.target).length
const run = () => models[size][1]
const modelName = (i) => (i ? '14B' : '4B')
const phase = () => (page === 2 ? 'test' : 'cases')
const source = () => (page === 2 ? d.test : d.fixture.cases)
const fixed = () => d[phase() + '_fixed']
const bar = (text, x, n) =>
  '<div class="scoreline"><span>' +
  text +
  '</span><div class="trackbox"><i data-score="' +
  x +
  '" data-n="' +
  n +
  '"></i></div><strong>' +
  x +
  '/' +
  n +
  '</strong></div>'
function summary() {
  const k = phase(),
    n = source().length
  const columns = [t('汇总方式', 'Method'), '4B', '14B', t('误送审批', 'False clear')]
  const table = modes
    .map((mode, i) => {
      const [a, b] = models.map((x) => x[1].trials[mode][k])
      return (
        '<tr><td>' +
        title(i) +
        '</td><td>' +
        a.correct +
        '/' +
        n +
        '</td><td>' +
        b.correct +
        '/' +
        n +
        '</td><td>' +
        a.false_clear +
        ' / ' +
        b.false_clear +
        '</td></tr>'
      )
    })
    .join('')
  return (
    '<div class="scene"><h2>' +
    t('同样的三份判断，换谁来汇总？', 'Same votes, different coordinators') +
    '</h2><div>' +
    models.map((m, i) => bar(modelName(i) + ' · ' + title(2), m[1].trials.balanced[k].correct, n)).join('') +
    bar(t('固定优先级', 'Fixed rule'), fixed().correct, n) +
    '</div>' +
    '<div class="table"><table><thead><tr>' +
    columns.map((x) => '<th>' + x + '</th>').join('') +
    '</tr></thead><tbody>' +
    table +
    '</tbody></table></div>' +
    '<p class="caption">' +
    t(
      '模型列显示正确数，末列按 4B / 14B 列出不该送审却送往正常审批的数量。均衡示例同时改变了示例内容。',
      'Scores are counts of correct routes. Last column shows false clears for 4B / 14B. Balancing changes the example content too.',
    ) +
    '</p></div>'
  )
}
function inspect() {
  const r = source()[index],
    v = run().trials[modes[variant]][phase()].votes
  const menu = source()
    .map((x, i) =>
      button(
        'case',
        i,
        index,
        (x.id || 'P' + String(i + 1).padStart(2, '0')) +
          '<span class="' +
          (v[i] === x.target ? 'good' : 'bad') +
          '">' +
          routes(v[i]) +
          '</span>',
      ),
    )
    .join('')
  const votes = [t('财务', 'Finance'), t('条款', 'Policy'), t('凭证', 'Evidence')]
    .map(
      (label, i) =>
        '<div><small>' +
        label +
        '</small><b class="' +
        (r.bits[i] === '1' ? 'bad' : 'good') +
        '">' +
        (r.bits[i] === '1' ? t('拦截', 'Block') : t('通过', 'Clear')) +
        '</b></div>',
    )
    .join('')
  const expected = fixed().votes[index],
    actual = v[index]
  const routeBox = (label, c) =>
    '<div><small>' +
    label +
    '</small><b class="' +
    (r.target === c ? 'good' : 'bad') +
    '">' +
    routes(c) +
    '</b></div>'
  const comment =
    expected !== r.target
      ? t(
          '条款角色漏掉了 14 天和 21 天两条规则的冲突。N03 和 N07 的三票完全一样，目标却不同。只看投票，主控无法区分这两单。',
          'The policy agent missed conflicting 14-day and 21-day limits. N03 and N07 have identical votes but different targets. Votes alone cannot distinguish them.',
        )
      : actual !== expected
        ? t(
            '按这三票可得到正确去向，偏差发生在主控汇总时。',
            'The votes suffice. The coordinator introduced this error.',
          )
        : t('主控与固定优先级都匹配目标。', 'Both coordinators match the target.')
  return (
    '<h2>' +
    t('逐条核对', 'Inspect the handoff') +
    '</h2>' +
    options('size', ['4B', '14B'], size) +
    options(
      'mode',
      modes.map((m, i) => title(i)),
      variant,
    ) +
    '<p>' +
    t(
      '选择工单，查看模型收到的原文及去向。红色表示分错。',
      'Pick a case. Red entries are incorrect routes.',
    ) +
    '</p><div class="case-list">' +
    menu +
    '</div>' +
    '<div class="scene"><h3>' +
    (r.id || 'P' + String(index + 1).padStart(2, '0')) +
    ' · ' +
    modelName(size) +
    ' / ' +
    title(variant) +
    '</h3><div class="messages">' +
    votes +
    '</div><blockquote>' +
    escape(r.text) +
    '</blockquote><div class="flow">' +
    routeBox(t('主控', 'Lead'), actual) +
    routeBox(t('固定优先级', 'Fixed'), expected) +
    routeBox(t('目标', 'Target'), r.target) +
    '</div><p>' +
    comment +
    '</p>' +
    (r.recorded
      ? '<p>' + t('前次 4B 原始记录（FP16）→ ', 'Original 4B run (FP16) → ') + routes(r.recorded) + '</p>'
      : '') +
    '</div>'
  )
}
function edits() {
  const r = run(),
    a = r.iterations[round],
    before = a.parent ? r.iterations[a.parent - 1].gate : r.initial
  return (
    '<p>' +
    t(
      '每轮让模型复盘开发集错题并改写指令。只有在另 16 条消息上答对更多、且错误送审数不增加才保留。六次都回滚到 v0。4B 的复盘仅输出字母 D，14B 找到了凭证误分的问题，却在第二版把 A 写成了财务。',
      'Each model reviews its own fit errors. Keep an edit only if more validation routes are correct without adding false clears. All six rolled back to v0. The 4B critique returned just D. The 14B identified the evidence error but mislabeled A as finance in round two.',
    ) +
    '</p>' +
    options('size', ['4B', '14B'], size) +
    options(
      'round',
      r.iterations.map(
        (x, i) =>
          t('第 ', 'Round ') +
          (i + 1) +
          ' · ' +
          (x.result === 'keep' ? t('保留', 'Keep') : t('回滚', 'Rollback')),
      ),
      round,
    ) +
    '<div class="scene"><div class="status"><h2>v' +
    a.parent +
    ' → v' +
    a.revision +
    '</h2><span class="stamp">' +
    t('最终选版', 'Selected') +
    ' v' +
    r.selected +
    '</span></div>' +
    '<p>' +
    t('选版正确数', 'Gate score') +
    ' ' +
    before.correct +
    ' → ' +
    a.gate.correct +
    ' / 16　' +
    t('错误送审', 'False clears') +
    ' ' +
    before.false_clear +
    ' → ' +
    a.gate.false_clear +
    '</p>' +
    '<h3>' +
    t('模型复盘原文', 'Model feedback') +
    '</h3><blockquote>' +
    escape(a.lesson) +
    '</blockquote>' +
    '<h3>' +
    t('候选指令原文', 'Candidate instruction') +
    '</h3><blockquote>' +
    escape(a.instruction) +
    '</blockquote>' +
    '<p>' +
    t(
      '原始模型文本可能有误。是否采用只看选版结果。',
      'The model text can be wrong. The gate decides whether it is retained.',
    ) +
    '</p>' +
    '<details><summary>' +
    t('传给复盘角色的错题', 'Feedback examples') +
    ' · ' +
    a.errors.length +
    '</summary><pre>' +
    escape(JSON.stringify(a.errors, null, 2)) +
    '</pre></details></div>'
  )
}
function draw() {
  document.documentElement.lang = t('zh-CN', 'en')
  $('#lang').textContent = t('EN', '中文')
  $('#main').innerHTML =
    '<div class="intro"><div><small>RETURN OPS / ' +
    escape(d.gpu) +
    ' · ' +
    escape(d.precision) +
    '</small><h1>' +
    t('三票都通过，为什么还送财务？', 'Three clear votes. Why finance?') +
    '</h1><p>' +
    t(
      '上次 4B（FP16）在 16 张工单上只分对 ' +
        oldScore() +
        ' 张。它看到的四个示例只指向财务和条款。这次固定三票，用 NF4 重跑，两个模型用旧提示都对了 12 张，补齐四种去向的示例后都对了 15 张。点开 N07，看看最后一张为什么分错。',
      'The previous 4B lead (FP16) routed ' +
        oldScore() +
        ' of 16 correctly. All demos targeted finance or policy. With frozen votes and NF4, both models scored 12 with the old prompt and 15 with four balanced examples. Inspect N07 for the remaining error.',
    ) +
    '</p></div></div>' +
    '<nav>' +
    [t('01 原工单', '01 Cases'), t('02 自我修订', '02 Edits'), t('03 换序测试', '03 Formats')]
      .map((x, i) => button('page', i, page, x))
      .join('') +
    '</nav>' +
    (page === 1
      ? edits()
      : (page === 2
          ? '<p>' +
            t(
              '把 8 种投票组合各换 3 种新顺序或格式，测试主控能否读懂不同写法。全部消息由程序合成。',
              'Eight vote patterns in three held-out formats or orders. These synthetic messages test input robustness.',
            ) +
            '</p>'
          : '<p>' +
            t(
              '固定顺序为财务、条款、补凭证。全部通过就送人工审批。均衡示例是人工设计的对照，两个模型最终都保留了旧版。',
              'First block wins in the order finance, policy, evidence. All clear goes to human review. Balanced demos were hand-designed. Both models retained their old prompts.',
            ) +
            '</p>') +
        summary() +
        inspect()) +
    '<footer><p>' +
    t(
      '模拟工单，模型只决定建议去向。任何退款仍需人工审批。两种模型的训练版本不同，不能把全部差异归因于参数量。',
      'Synthetic cases. Models only suggest routes. Humans retain approval. Model training versions differ, so scale alone cannot explain the gap.',
    ) +
    '</p><a href="https://github.com/MrYakBuilds/return-ops/blob/main/study/LEAD.md">' +
    t('复现与数据', 'Protocol and results') +
    ' ↗</a><a href="./inquiry.html">' +
    t('下一步 · 主控查证', 'Next · Evidence audit') +
    ' ↗</a></footer>'
  document
    .querySelectorAll('[data-score]')
    .forEach((b) => (b.style.width = (100 * b.dataset.score) / b.dataset.n + '%'))
}
$('#main').onclick = (e) => {
  const b = e.target.closest('button')
  if (!b) return
  const k = b.dataset.key,
    i = Number(b.dataset.i)
  if (k === 'page') {
    page = i
    index = 0
  }
  if (k === 'size') size = i
  if (k === 'mode') variant = i
  if (k === 'case') index = i
  if (k === 'round') round = i
  draw()
  document.querySelector('[data-key="' + k + '"][data-i="' + i + '"]')?.focus({ preventScroll: true })
}
try {
  const r = await fetch('./coordinator.json')
  if (!r.ok) throw Error()
  d = await r.json()
  models = Object.entries(d.runs)
  if (models.length !== 2) throw Error('Incomplete replay')
  $('#lang').onclick = () => {
    en = !en
    localStorage.lang = t('zh', 'en')
    draw()
  }
  draw()
} catch {
  $('#main').textContent = t('回放加载失败，请刷新', 'Could not load the study. Refresh to retry.')
}
