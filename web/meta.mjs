const stories = [
  [
    684898,
    '查证纠错',
    'Lookup helps',
    '要给 Mavic Air 买收纳盒，标有 Air 2 和 Air 2S 的这款合适吗？',
    'Does a case for Air 2 and Air 2S match a search for a Mavic Air case?',
  ],
  [
    2167696,
    '何时请专家',
    'Ask an expert',
    '搜索白色文件柜，结果是带锁三抽屉柜。试把暂缓代价调到 2。',
    'A white filing cabinet search returns a lockable three-drawer cabinet. Set deferral to 2.',
  ],
  [
    933716,
    '越查越错',
    'Lookup hurts',
    '搜索 5.3 夸脱空气炸锅，结果是同品牌 5.8 夸脱款。',
    'The shopper wants a 5.3-quart air fryer. The result is a 5.8-quart model from the same brand.',
  ],
  [
    1670962,
    '共同盲区',
    'Shared error',
    '搜索 R750，卖家提供的是适配这款手表的表带。',
    'The query is R750. The listing offers a replacement band for that watch.',
  ],
]
const $ = (s) => document.querySelector(s)
let en = localStorage.lang === 'en',
  data,
  rows,
  selected = 0
let prices = [2, 0.05, 0.2, 1]
const t = (a, b) => (en ? b : a)
const keys = ['draft', 'lookup', 'expert', 'hold']
const pct = (x) => (100 * x).toFixed(1) + '%'
const err = (r, a) => a !== 3 && r[keys[a]] >= 0.5 !== (r.gold === 'E')
function decide(r) {
  const side = Number(r.draft >= 0.5)
  const [margin, trust] = data.policy.cuts[side]
  const i = side * 4 + 2 * Number(Math.abs(r.draft - 0.5) >= margin) + Number(r.trust >= trust)
  const { errors, n } = data.policy.risks[i]
  const costs = [...errors, 0].map((v, j) => prices[0] * v + (j ? prices[j] : 0))
  return { errors, n, costs, choice: costs.indexOf(Math.min(...costs)) }
}
function table(head, body) {
  return (
    '<div class="table"><table><thead><tr>' +
    head.map((x) => '<th>' + x + '</th>').join('') +
    '</tr></thead><tbody>' +
    body
      .map(
        (row, i) =>
          '<tr class="' +
          (i ? '' : 'active') +
          '">' +
          row.map((v) => '<td>' + v + '</td>').join('') +
          '</tr>',
      )
      .join('') +
    '</tbody></table></div>'
  )
}
function draw() {
  document.documentElement.lang = t('zh-CN', 'en')
  $('#lang').textContent = t('EN', '中文')
  const labels = t(['直接答', '查详情', '请专家', '暂缓'], ['Direct', 'Look up', 'Specialist', 'Defer'])
  const actions = rows.map((r) => decide(r).choice)
  const counts = keys.map((_, i) => actions.filter((v) => v === i).length)
  const fixed = keys.map((_, i) => rows.filter((r) => err(r, i)).length)
  const mistakes = rows.filter((r, i) => err(r, actions[i])).length
  const random = counts.reduce((sum, c, i) => sum + (c * fixed[i]) / rows.length, 0)
  const expense = counts.reduce((s, c, i) => s + (i ? prices[i] * c : 0), 0)
  const total = expense + mistakes * prices[0]
  const answered = rows.length - counts[3]
  const base = rows.reduce((s, r) => s + r.tokens[0] + r.tokens[1], 0)
  const tokens = rows.reduce(
    (s, r, i) => s + ([1, 2].includes(actions[i]) ? r.tokens[actions[i] + 1] : 0),
    base,
  )
  const fields = t(
    ['一次误判', '查一次详情', '请一次专家', '暂缓一单'],
    ['One error', 'One lookup', 'One expert call', 'One deferral'],
  )
  const choices = [
    [0.5, 1, 2, 3, 4, 6, 8, 16],
    [0, 0.01, 0.025, 0.05, 0.1, 0.2, 0.5],
    [0.05, 0.1, 0.2, 0.3, 0.5, 1, 2],
    [0.1, 0.25, 0.5, 1, 2, 4, 10],
  ]
  const r = rows[selected],
    d = decide(r)
  const delta = (v) => (100 * v).toFixed(1)
  const lift = (i) => delta(d.errors[0] - d.errors[i])
  const hurdle = (i) => delta(prices[i] / prices[0])
  const shift = (i) => (lift(i) < 0 ? '上升 ' : '下降 ') + Math.abs(lift(i)).toFixed(1)
  const explain = t(
    '相对初判，查详情后的预计误判率' +
      shift(1) +
      ' 个百分点，请专家后预计' +
      shift(2) +
      ' 个百分点。按当前价格，两者各自要降低超过 ' +
      hurdle(1) +
      ' 和 ' +
      hurdle(2) +
      ' 个百分点才值得。',
    'Compared with the draft, lookup and the specialist reduce estimated errors by ' +
      lift(1) +
      ' and ' +
      lift(2) +
      ' percentage points. At these prices they need to beat ' +
      hurdle(1) +
      ' and ' +
      hurdle(2) +
      ' points respectively. A negative reduction means more errors.',
  )
  const verdict = (b) => (b ? t('精确匹配', 'Exact') : t('非精确匹配', 'Other'))
  const high = rows.filter((x) => x.trust >= 0.9)
  const over = high.filter((x) => err(x, 0)).length
  const rate = (e, n) => (n ? pct(e / n) : '—')
  const reference = (a, n) => [
    labels[a],
    n,
    fixed[a],
    rate(fixed[a], n),
    (fixed[a] * prices[0] + (a ? prices[a] * rows.length : 0)).toFixed(2),
  ]
  const format = (s) => s.toLocaleString('en-US')
  $('#lab').innerHTML = `
 <section class="intro"><small>MR YAK　/　AGENT LAB　·　AMAZON ESCI</small>
 <h1>${t('这一次，值得再查吗？', 'Is another check worth it?')}</h1>
 <p>${t('在 320 次商品匹配中，4B 模型有 ' + high.length + ' 次给自己的判断打了至少 90% 的分数，其中 ' + over + ' 次判断错误。把暂缓一单的代价从 1 调到 2，看看主控会把哪些问题交给专家。', 'The 4B model gave itself a score of at least 90% on ' + high.length + ' of 320 matches. It was wrong on ' + over + ' of those. Raise the cost of deferral from 1 to 2 to see which cases go to a specialist.')}</p></section>
 <section class="panel"><div><h2>${t('主控如何分配 320 单', 'Routing 320 decisions')}</h2>
 <div id="result" aria-live="polite">${mistakes} <small>${t('次误判 · 回答 ', 'errors · answered ')}${answered}/320</small></div>
 <div id="mix" aria-hidden="true"></div>
 <div class="keys">${labels.map((x, i) => `<span class="a${i}">${x} ${counts[i]}</span>`).join('')}</div>
 <p>${t('总损失', 'Total loss')} <strong id="total">${total.toFixed(2)}</strong> · ${t('预计输入', 'Projected input')} ${format(tokens)} tokens</p>
 <small>${t('按相对单位计价。暂缓只计等待代价，未计后续处理。', 'Relative units. Deferral includes waiting only. No follow-up is modeled.')}</small>
 </div><div class="controls">${fields.map((f, i) => `<label>${f}<select id="fee${i}">${choices[i].map((v) => `<option ${v === prices[i] ? 'selected' : ''}>${v}</option>`).join('')}</select></label>`).join('')}<button id="reset">${t('恢复默认', 'Reset costs')}</button></div></section>
 <h2>${t('同一批问题，换种做法', 'Same cases, different decisions')}</h2>
 ${table(t(['策略', '回答', '误判', '回答中误判率', '总损失'], ['Policy', 'Answered', 'Errors', 'Error rate', 'Loss']), [[t('主控', 'Router'), answered, mistakes, rate(mistakes, answered), total.toFixed(2)], ...keys.map((_, i) => reference(i, i === 3 ? 0 : 320)), [t('随机分配¹', 'Random¹'), answered, random.toFixed(1), rate(random, answered), (random * prices[0] + expense).toFixed(2)]])}
 <p>¹ ${t('保持四种动作次数不变，随机分配给商品，表中是期望值。总损失等于误判次数乘以误判代价，再加查证、专家和等待费用。初判与自评是主控的固定开销，计入 token，不计入相对损失。', 'Random assignment uses identical action counts and shows expected values. Loss adds error penalties to lookup, specialist and delay fees. Router input tokens include the draft and self-check. Their fixed cost is excluded from relative loss.')}</p>
 <p>${t('默认设置下，主控暂缓了 64 单，其中 48 单的初判确实有误。查详情在其余订单中纠正 4 单，改错 1 单。去掉自评重新分组后，多错 1 单，少查 67 次。', 'At default prices, 48 of 64 deferred drafts were wrong. Lookup fixed four and spoiled one of the remaining decisions. Refitting without self-scores added one error and saved 67 lookups.')}</p>
 <h2>${t('拆开看一单', 'Inspect a decision')}</h2>
 <div class="card"><div class="actions"><select aria-label="ESCI" id="case">${rows.map((x, i) => `<option value="${i}" ${i === selected ? 'selected' : ''}>#${x.id} · ${labels[actions[i]]}</option>`).join('')}</select>
 ${stories.map(([id, zh, eng]) => `<button data-id="${id}" aria-pressed="${r.id === id}">${t(zh, eng)}</button>`).join('')}</div>
 <h2>${t(...(stories.find((s) => s[0] === r.id)?.slice(3) || ['商品匹配 #' + r.id, 'Product match #' + r.id]))}</h2>
 <p>${t('初判', 'Draft')} · ${verdict(r.draft >= 0.5)}　${t('初判分数', 'Draft score')} ${pct(Math.max(r.draft, 1 - r.draft))}　${t('自评分数', 'Self-score')} ${pct(r.trust)}</p>
 <p>${t('主控参考同组的 ' + d.n + ' 条训练记录，估计每个动作的损失。边框标出它会选的动作。', 'The router estimates losses from ' + d.n + ' training examples in this group. The outline marks its choice.')}</p>
 <div class="runs">${labels.map((x, i) => `<div class="${i === d.choice ? 'chosen' : ''}"><strong>${x}</strong><small>${t('估计误判率', 'Est. error')} ${i === 3 ? '—' : pct(d.errors[i])}</small><b>${t('损失', 'Loss')} ${d.costs[i].toFixed(3)}</b><span class="${i === 3 ? '' : err(r, i) ? 'bad' : 'good'}">${i === 3 ? '—' : (err(r, i) ? '✕ ' : '✓ ') + verdict(r[keys[i]] >= 0.5)}</span></div>`).join('')}</div>
 <p>${explain}</p><p>${t('离线揭晓 · 标注', 'Offline reveal · label')} ${r.gold} · ${verdict(r.gold === 'E')}${t('。 ', '. ')}${t('每单都实际跑过三个判断。主控选择前看不到补查、专家结果或标注。', 'All three judgments were run offline. The router cannot see the lookup, specialist or label before choosing.')}</p></div>
 <h2>${t('模型知道自己何时会错吗？', 'Does the model know when it is wrong?')}</h2>
 ${table(
   t(['自评分数', '数量', '平均自评', '实际正确率'], ['Self-score', 'Cases', 'Mean score', 'Accuracy']),
   [
     [0.9, 2],
     [0.7, 0.9],
     [0.5, 0.7],
     [0, 0.5],
   ].map(([l, h], i) => {
     const group = rows.filter((x) => x.trust >= l && x.trust < h)
     return [
       ['≥ 90%', '70–<90%', '50–<70%', '< 50%'][i],
       group.length,
       rate(
         group.reduce((s, x) => s + x.trust, 0),
         group.length,
       ),
       rate(group.filter((x) => !err(x, 0)).length, group.length),
     ]
   }),
 )}
 <p>${t('自评分数来自 Qwen3-4B 对初判是否正确的二选一打分。补查时读取商品属性和卖点，专家角色用同一模型和独立提示核对相同详情。主控按初判方向、分数强弱和自评高低分组，用另外 320 条训练记录估计风险。搜索匹配标签来自 Amazon ESCI，价格为假设值。', 'Qwen3-4B scores whether its draft is correct using two choices. Lookup adds catalog fields and bullets. The same weights with a specialist prompt independently examine those details. Risks are grouped by draft decision, margin and self-score on 320 separate training cases. Labels come from Amazon ESCI. Prices are hypothetical.')}</p>
 <details><summary>${t('第一轮发生了什么？', 'What happened in the pilot?')}</summary><p>${t('另外 640 条样本上，Qwen3-0.6B 只看标题和补查详情时都选了精确匹配，却从未给自己的答案打到 18%。第二轮更换模型和样本，不能将两轮差异单独归因于模型大小。', 'On a separate 640 examples, Qwen3-0.6B always chose exact match with and without details, yet never rated its answer as high as 18%. Both model and sample changed, so this is not a controlled size comparison.')} <a href="./pilot.json">Pilot · JSON</a></p></details><footer><a href="https://github.com/MrYakBuilds/return-ops/blob/main/study/META.md">${t('方法、局限和复现', 'Methods and limitations')} ↗</a><a href="https://github.com/amazon-science/esci-data">Amazon ESCI ↗</a><a href="./meta.json">640 · JSON</a><a href="./profiles.html">Expert profiles ↗</a></footer>`
  const mix = $('#mix')
  for (const [i, n] of counts.entries()) {
    const el = document.createElement('span')
    el.className = 'a' + i
    el.style.flexGrow = String(n)
    mix.append(el)
  }
}
$('#lab').onchange = (e) => {
  const { id, value } = e.target
  if (id === 'case') selected = Number(value)
  else if (id.startsWith('fee')) prices[Number(id.slice(-1))] = Number(value)
  draw()
  $('#' + id)?.focus({ preventScroll: true })
}
$('#lab').onclick = (e) => {
  if (e.target.id === 'reset') prices = [2, 0.05, 0.2, 1]
  else if (e.target.dataset.id) selected = rows.findIndex((r) => r.id === Number(e.target.dataset.id))
  else return
  draw()
}
$('#lang').onclick = () => {
  if (!rows) return
  en = !en
  localStorage.lang = t('zh', 'en')
  draw()
}
try {
  const resp = await fetch('./meta.json')
  data = await resp.json()
  rows = data.rows.filter((r) => r.split === 'test')
  selected = rows.findIndex((r) => r.id === stories[0][0])
  draw()
} catch {
  $('#lab').textContent = t('加载失败，请刷新', 'Replay unavailable. Refresh to try again.')
}
