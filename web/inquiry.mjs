const $ = (s) => document.querySelector(s)
let en = localStorage.lang === 'en',
  page = 0,
  caseNo = 6,
  mode = 'selected',
  data,
  follow
const t = (a, b) => (en ? b : a)
const esc = (x) => String(x).replaceAll('&', '&amp;').replaceAll('<', '&lt;').replaceAll('>', '&gt;')
const name = (k) =>
  ({
    skip: t('只看三票', 'Votes'),
    base: t('模型自选', 'Model'),
    always: t('每单都查', 'Always'),
    count: t('按条数查', 'Count'),
    edit: t('模型复盘', 'Critique'),
    selected: page === 3 ? t('学习＋核算', 'Learn + calc') : t('选定策略', 'Selected'),
    relevant: t('按需全查', 'Eligible'),
    learned: t('学习＋14B', 'Learn + 14B'),
    rule: t('按需核算', 'Eligible + calc'),
  })[k] || k
const queue = (a) =>
  ({ A: t('人工审批', 'Review'), B: t('财务', 'Finance'), C: t('条款', 'Policy'), D: t('补凭证', 'Proof') })[
    a
  ]
const btn = (key, value, selected, label) =>
  `<button data-${key}="${value}" aria-pressed="${value === selected}">${label}</button>`
const pick = (k) => (k === 'selected' && page !== 3 ? data.selected : k)
const more = ['skip', 'base', 'edit', 'count', 'always', 'relevant', 'learned', 'selected', 'rule']
const methods = ['skip', 'base', 'count', 'always', 'selected']
function table(part, keys) {
  const heads = [
    t('方法', 'Route'),
    t('分对', 'Right'),
    t('查证', 'Reads'),
    t('纠正', 'Fixed'),
    t('改错', 'Harm'),
    t('误送审', 'Unsafe'),
  ]
  return (
    '<div class="table"><table><thead><tr>' +
    heads.map((x) => '<th>' + x + '</th>').join('') +
    '</tr></thead><tbody>' +
    keys
      .map((k) => {
        const v = part.results[pick(k)]
        return (
          '<tr class="' +
          (k === 'selected' || (k === data.selected && page === 2) ? 'pick' : '') +
          '">' +
          [name(k), v.correct + '/' + v.n, v.reads, v.rescued, v.harmed, v.false_clear]
            .map((x) => '<td>' + x + '</td>')
            .join('') +
          '</tr>'
        )
      })
      .join('') +
    '</tbody></table></div>'
  )
}
function review(d, i, m) {
  const r = d.rows[i],
    v = d.results[pick(m)],
    read = v.calls[i] === 'A',
    exact = page === 3 && ['rule', 'selected'].includes(m),
    flag = (exact ? d.verified : d.findings)[i] === 'A',
    target = r.target
  const titles = [t('财务', 'Finance'), t('条款', 'Terms'), t('凭证', 'Proof')]
  const logs =
    t('原始条款期限（天）', 'Original limits in days') +
    ' · ' +
    (r.terms.limits.join(' / ') || t('没有适用条款', 'None'))
  return `<div class="card ${v.routes[i] === target ? 'active' : ''}"><h3>${r.id} · ${name(m)}</h3>
<p>${titles.map((x, j) => x + (r.bits[j] === '1' ? ' ×' : ' ✓')).join('　')}</p>
<p>${t('签收', 'Delivered')} ${r.terms.delivered} → ${t('申请', 'Filed')} ${r.terms.filed}</p>
<p>${t('可见条款数', 'Clause count')} · ${r.terms.limits.length}</p>
<b>${read ? '↳ read_terms()' : t('跳过查证', 'Skipped')}</b>
${read ? `<p>${logs}</p><p>${exact ? t('程序核算', 'Calculation') : t('14B 复核', '14B review')} · ${flag ? t('条款异常', 'Flag') : t('未发现异常', 'Clear')}</p>` : `<details><summary>${t('揭示未读取的证据', 'Reveal unused evidence')}</summary>${logs}</details>`}
<p>${queue(d.results.skip.routes[i])} → <strong class="${v.routes[i] === target ? 'good' : 'bad'}">${queue(v.routes[i])}</strong>　${t('目标', 'Target')} · ${queue(target)}</p></div>`
}
function explore(part) {
  return (
    '<h2>' +
    t('逐单追踪', 'Trace a ticket') +
    '</h2><div class="tools"><select id="ticket" aria-label="Ticket">' +
    part.rows
      .map(
        (r, i) =>
          `<option value="${i}" ${caseNo === i ? 'selected' : ''}>${r.id} · ${part.results[pick(mode)].routes[i] === r.target ? '✓' : '×'}</option>`,
      )
      .join('') +
    '</select>' +
    (page === 3 ? more : methods)
      .slice(1)
      .map((k) => btn('mode', k, mode, name(k)))
      .join('') +
    '</div><div class="pair">' +
    review(part, caseNo, 'skip') +
    review(part, caseNo, mode) +
    '</div>'
  )
}
function study() {
  const v = data.test.results[data.selected]
  return `<div class="steps">${[
    [t('训练', 'Fit'), '40', t('比较查与不查的得失', 'Read vs. skip outcomes')],
    [t('验证', 'Validation'), '24', t('锁定策略', 'Locked') + ' · ' + data.selected],
    [t('测试', 'Test'), v.correct + '/48', v.reads + t(' 次查证', ' reads')],
  ]
    .map(([a, b, c]) => '<div><small>' + a + '</small><strong>' + b + '</strong>' + c + '</div>')
    .join('')}</div>
<h2>${t('新工单上的表现', 'New tickets')}</h2>${table(data.test, methods)}
<p class="note">${t('新工单按模板生成，主动注入漏判。纠正和改错都相对只看三票计算。误送审指有异常却送往正常人工审批。按条数查只在财务和条款都通过、适用条款数不等于一时查证。', 'Synthetic templates include injected misses. Fixes and harms compare with votes. Unsafe counts blocked cases sent to ordinary review. Count reads when finance and terms clear and clause count differs from one.')}</p>${explore(data.test)}`
}
function learn() {
  return (
    '<h2>' +
    t('一次查询值多少？', 'What is a read worth?') +
    '</h2><p>' +
    t(
      '每分对一单得 1 分，查一次扣 0.1 分。先让模型根据错例写建议，再用查与不查的实际分差训练一个含 8 个参数的查询模型。只在验证集总分更高，且漏判、改错和误送审都不增加时升级。',
      'A correct route earns 1. A read costs 0.1. The model writes advice from errors. A separate eight-parameter classifier learns from the payoff of reading versus skipping. Promotion requires higher validation utility without extra misses, harms or false clears.',
    ) +
    '</p><h2>' +
    t('14B 写下的建议', '14B recommendation') +
    '</h2><blockquote>' +
    esc(data.lesson) +
    '</blockquote>' +
    '<p>' +
    t(
      '模型建议只在有条款、签收天数短时查证。它在验证集多答对一张，却给漏掉空条款留下了风险。测试集误送审从 5 张增到 8 张，这个版本没有上线。',
      'The edit favors recent tickets with clauses and risks ignoring missing policies. It gained one validation case but false clears rose from five to eight on the test. The edit stayed offline.',
    ) +
    '</p>' +
    table(data.gate, ['base', ...data.changes.map((x) => x.candidate)]) +
    '<h2>' +
    t('版本选择', 'Selection') +
    '</h2>' +
    data.changes
      .map((x) => {
        const r = data.gate.results[x.candidate]
        return (
          '<p>' +
          name(x.parent) +
          ' → ' +
          name(x.candidate) +
          ' · ' +
          data.gate.results[x.parent].utility +
          ' → ' +
          r.utility +
          ' · <b class="' +
          (x.accepted ? 'good' : 'bad') +
          '">' +
          (x.accepted ? t('保留', 'Keep') : t('回滚', 'Rollback')) +
          '</b></p>'
        )
      })
      .join('') +
    '<details><summary>' +
    t('训练反馈与查询模型参数', 'Feedback and learned weights') +
    '</summary><pre>' +
    esc(JSON.stringify({ examples: data.feedback.slice(0, 8), weights: data.weights }, null, 2)) +
    '</pre></details>'
  )
}
function shouldRead(version, bits, age, n) {
  const x = [1, ...bits.split('').map(Number), Math.min(age / 14, 3), +(n === 0), +(n === 1), +(n >= 2)]
  const weights = follow.plan.weights[version]
  return weights.reduce((sum, w, i) => sum + w * x[i], 0) > 0
}
function simulate() {
  const age = Number($('#age').value),
    count = Number($('#count').value),
    bits = $('#votes').value
  $('#days').textContent = age
  $('#choice').textContent = shouldRead($('#epoch').value, bits, age, count)
    ? t('查原始条款', 'Read terms')
    : t('跳过查证', 'Skip lookup')
}
function playground() {
  const votes = ['000', '001', '010', '100']
  const desc = [
    t('全通过', 'All clear'),
    t('缺凭证', 'Proof missing'),
    t('条款拦截', 'Policy hold'),
    t('财务拦截', 'Finance hold'),
  ]
  return (
    '<section class="card"><h3>' +
    t('试试学到的查询策略', 'Try the learned policy') +
    '</h3><p>' +
    t(
      '在浏览器中运行已保存的 8 个参数。试着改变条款数量、签收天数和拦截角色。这里只预测查不查，不会请求在线模型。',
      'Run the eight saved coefficients in your browser. Change the vote, age or clause count. This predicts a lookup only. No model service is contacted.',
    ) +
    '</p><div class="tools"><label>' +
    t('训练轮数', 'Epoch') +
    ' <select id="epoch">' +
    [10, 100, 500]
      .map((n) => '<option value="epoch' + n + '" ' + (n === 100 ? 'selected' : '') + '>' + n + '</option>')
      .join('') +
    '</select></label><label>' +
    t('投票', 'Votes') +
    ' <select id="votes">' +
    votes
      .map((v, i) => '<option value="' + v + '" ' + (i === 1 ? 'selected' : '') + '>' + desc[i] + '</option>')
      .join('') +
    '</select></label><label>' +
    t('条款数', 'Clauses') +
    ' <select id="count"><option>0</option><option>1</option><option selected>2</option><option>3</option></select></label></div><label>' +
    t('签收天数', 'Elapsed days') +
    ' <b id="days">3</b><input type="range" min="1" max="36" value="3" id="age"></label><p class="chip" id="choice" aria-live="polite"></p></section>'
  )
}
function transfer() {
  const d = follow.test,
    r = d.results
  return (
    '<h2>' +
    t('第二轮 · 换一批工单复测', 'Round two · New distribution') +
    '</h2><p>' +
    t(
      '上轮自改版在验证集上变好，在测试集上却从 36/48 降到 32/48。我增加了独立的日期和期限核算，沿用训练集和验证集选出查询模型，再生成 96 张新工单，加入三条条款同时适用的情况。',
      'The edit improved validation but fell from 36/48 to 32/48 on the first test. I added date and limit checks, reused fit and validation for selection, then tested on 96 new tickets including triple clauses.',
    ) +
    '</p><h2>' +
    t('同一查询模型，换谁核对期限？', 'Same lookup policy. Who checks the limits?') +
    '</h2><div class="steps">' +
    ['learned', 'selected', 'rule']
      .map(
        (k) =>
          '<div><small>' +
          name(k) +
          '</small><strong>' +
          r[k].correct +
          '/96</strong>' +
          r[k].reads +
          t(' 次查证', ' reads') +
          '</div>',
      )
      .join('') +
    '</div>' +
    table(d, more) +
    '<p class="note">' +
    t(
      '学习指从首轮 14B 的查证得失中训练查询模型。核算指由程序检查空条款、期限冲突与逾期。按需核算只查财务、条款都未拦截的工单。模拟数据的答案也按这套业务定义生成，程序核算有先天优势。',
      'Learn uses an eight-parameter lookup model fitted on first-round 14B outcomes. Calculation checks missing, conflicting or expired limits. Eligible checks only when finance and policy are clear. Labels follow these same definitions, giving calculation a built-in advantage.',
    ) +
    '</p>' +
    playground() +
    explore(d) +
    '<a href="./transfer.json">JSON · 96 ↗</a>'
  )
}
function render() {
  document.documentElement.lang = t('zh-CN', 'en')
  $('#lang').textContent = t('EN', '中文')
  $('#main').innerHTML = `<div class="intro"><div><small>RETURN OPS / QWEN3-14B · NF4 · T4</small>
<h1>${t('三票相同，主控该查哪一单？', 'Same votes. Which ticket needs a lookup?')}</h1>
<p>${t('N03 和 N07 都被分去补凭证。主控先看到三票、签收天数和适用条款数量。只有选择查证，才能看到原始期限。', 'N03 and N07 both went to proof collection. The coordinator sees votes, elapsed days and clause count. It sees actual limits only on a read.')}</p></div></div>
<nav>${[t('01 旧案', '01 Replay'), t('02 新题', '02 Test'), t('03 学习', '03 Learn'), t('04 复测', '04 Retest')].map((label, i) => btn('page', i, page, label)).join('')}</nav>
${page === 0 ? '<div class="pair">' + [2, 6].map((i) => review(data.archive, i, 'selected')).join('') + '</div><p>' + t('N07 的条款角色漏掉了 14 天和 21 天的冲突。下表回放上次 16 张模拟工单，沿用模型当时的投票。', 'On N07 the specialist missed conflicting 14- and 21-day limits. These 16 synthetic tickets use votes saved from the previous model run.') + '</p><h2>' + t('16 张旧工单', '16 archived tickets') + '</h2>' + table(data.archive, methods) + explore(data.archive) : page === 1 ? study() : page === 2 ? learn() : transfer()}
<footer><p>${t('离线实验对每单都跑了全查对照，表中查证数按各策略实际选择计。14B 权重冻结，人工保留审批权。', 'Offline control reads every case. Read counts reflect each policy’s selections. Frozen 14B weights. Human approval required.')}</p>
<a href="https://github.com/MrYakBuilds/return-ops/blob/main/study/INQUIRY.md">${t('实验报告', 'Study')} ↗</a> <a href="./inquiry.json">JSON ↗</a> <a href="./memory.html">${t("下一步 · 长期记忆","Next · Long-term memory")} ↗</a></footer>`
  if (page === 3) simulate()
}
$('#main').onclick = (e) => {
  const b = e.target.closest('button')
  if (!b) return
  if (b.dataset.page !== undefined) {
    page = Number(b.dataset.page)
    caseNo = page === 0 ? 6 : 0
    mode = 'selected'
  }
  if (b.dataset.mode) mode = b.dataset.mode
  render()
}
$('#main').oninput = (e) => {
  if (['age', 'epoch', 'count', 'votes'].includes(e.target.id)) simulate()
}
$('#main').onchange = (e) => {
  if (e.target.id === 'ticket') {
    caseNo = Number(e.target.value)
    render()
    $('#ticket').focus({ preventScroll: true })
  }
}
try {
  const response = await fetch('./inquiry.json')
  if (!response.ok) throw Error()
  data = await response.json()
  follow = await (await fetch('./transfer.json')).json()
  for (const [i, r] of follow.test.rows.entries()) {
    const v = r.terms
    const predicted = shouldRead(
      'epoch100',
      r.bits,
      (Date.parse(v.filed) - Date.parse(v.delivered)) / 86400000,
      v.limits.length,
    )
    if (predicted !== (follow.test.results.selected.calls[i] === 'A')) throw Error('Replay mismatch')
  }
  $('#lang').onclick = () => {
    en = !en
    localStorage.lang = t('zh', 'en')
    render()
  }
  render()
} catch {
  $('#main').textContent = t('回放加载失败，请刷新', 'Could not load the replay. Please refresh.')
}
