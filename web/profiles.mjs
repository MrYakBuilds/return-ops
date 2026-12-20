const $ = (s) => document.querySelector(s)
const sum = (x) => x.reduce((a, b) => a + b, 0),
  avg = (x) => sum(x) / x.length,
  idx = [0, 1, 2],
  min = (x) => x.indexOf(Math.min(...x))
let en = localStorage.lang === 'en',
  data,
  band = 2,
  lag = 1,
  limit = 0.08,
  step = 0,
  reveal = false
const t = (zh, eng) => (en ? eng : zh)
const names = () => t(['短期均值', '长期均值', '梯度提升树'], ['2-week', '8-week', 'Tree'])
function gap(g) {
  const e = g.errors
  return e.map((v) => (v - Math.min(...e)) / (avg(e) || 1))
}
function timeline(b) {
  let current, initial
  return data.weeks.slice(8).map((w, j) => {
    const end = j + 9 - lag
    const h = data.weeks.slice(0, end).map((v) => gap(v.groups[b]))
    const mean = (arr) => idx.map((i) => avg(arr.map((a) => a[i])))
    const old = mean(h.slice(-8, -3)),
      recent = mean(h.slice(-3))
    if (!j) current = initial = min(mean(h))
    const alerts = idx.map(
      (i) => recent[i] - old[i] > limit && h.slice(-3).filter((v) => v[i] > old[i] + limit).length >= 2,
    )
    const lead = min(recent),
      previous = current,
      gain = recent[current] - recent[lead]
    if ((alerts[current] || gain > limit) && gain > 0.01) current = lead
    return {
      j,
      date: w.date,
      group: w.groups[b],
      cut: data.weeks[end - 1].date,
      old,
      recent,
      alerts,
      previous,
      current,
      initial,
      lead,
      votes: data.votes[j * 3 + b],
    }
  })
}
const table = (head, rows, active) =>
  '<div class="table"><table><thead><tr>' +
  head.map((k) => '<th>' + k + '</th>').join('') +
  '</tr></thead><tbody>' +
  rows
    .map(
      (r, i) =>
        '<tr class="' +
        (active === i ? 'selected' : '') +
        '">' +
        r.map((v) => '<td>' + v + '</td>').join('') +
        '</tr>',
    )
    .join('') +
  '</tbody></table></div>'
const select = (id, labels, values, value) =>
  '<select id="' +
  id +
  '">' +
  labels
    .map(
      (x, i) =>
        '<option value="' +
        values[i] +
        '" ' +
        (values[i] === value ? 'selected' : '') +
        '>' +
        x +
        '</option>',
    )
    .join('') +
  '</select>'
function draw() {
  document.documentElement.lang = t('zh-CN', 'en')
  $('#lang').textContent = t('EN', '中文')
  const labels = names(),
    bands = t(
      ['低频 · 1–7 单', '中频 · 8–31 单', '高频 · 32 单以上'],
      ['Low · 1–7', 'Medium · 8–31', 'High · 32+'],
    )
  const tracks = idx.map(timeline),
    line = tracks[band],
    all = tracks.flat()
  const r = line[step],
    g = r.group,
    changed = r.current !== r.previous
  const swaps = line.filter((x) => x.current !== x.previous)
  const normal = lag === 1 && limit === 0.08
  const total = (rs, key) =>
    sum(
      rs.map((x) =>
        key === 'blend' ? x.group.blend : x.group.errors[typeof key === 'function' ? key(x) : key],
      ),
    ) / sum(rs.map((x) => x.group.n))
  const metric = (label, key) => [label, ...[line, all].map((a) => total(a, key).toFixed(4))]
  const outcome = (g.errors[r.previous] - g.errors[r.current]) / g.n
  const details = t(
    '相对差距越小越好。每周先减去当周同组最小误差，再除以三位专家的平均误差。这样可以减少全组同时遇到困难造成的干扰。',
    'Smaller gaps are better. Subtract the best error in that band each week and divide by the three experts’ mean error. This helps separate shared shocks from relative decline.',
  )
  const reason = changed
    ? r.alerts[r.previous]
      ? t('原专家持续落后，替代者近期表现更好。', 'Persistent decline with a better alternative.')
      : t('近期差距超过切换门槛。', 'A challenger cleared the switch threshold.')
    : r.lead === r.current
      ? t('原专家仍是近期误差最小的一位。', 'The incumbent still leads on recent results.')
      : t('候选专家的优势还不足以换人。', 'The challenger has too small an advantage.')
  $('#lab').innerHTML = `
 <section class="intro"><small>MR YAK　/　AGENT LAB　·　UCI ONLINE RETAIL II</small>
 <h1>${t('这周还该听谁的？', 'Who gets the next forecast?')}</h1>
 <p>${t('三位专家预测每款商品下周会收到多少笔订单。主控只能根据已回传的成绩安排分工。选择一周，先看当时的证据，再揭晓换人有没有用。', 'Three specialists predict next week’s order count per product. The lead uses only feedback already received. Pick a week and inspect the evidence before revealing the outcome.')}</p></section>
 <section class="controller"><div class="controls">
 <label>${t('前八周累计订单', 'Orders in prior 8 weeks')}${select('band', bands, idx, band)}</label>
 <label>${t('成绩回传', 'Feedback lag')}${select(
   'lag',
   [1, 2, 4].map((i) => i + t(' 周', i === 1 ? ' week' : ' weeks')),
   [1, 2, 4],
   lag,
 )}</label>
 <label>${t('相对差距门槛', 'Gap threshold')}${select('limit', ['0', '0.04', '0.08', '0.16'], [0, 0.04, 0.08, 0.16], limit)}</label></div>
 <div class="bar"><h2>${t('60 周分工', '60 assignments')}</h2><small>${t('白线标记换人', 'White ticks mark switches')} · ${swaps.length}</small></div>
 <div class="strip">${line.map((x) => `<button class="f${x.current}" data-week="${x.j}" data-switch="${Number(x.current !== x.previous)}" title="${x.date} · ${labels[x.current]}" aria-label="${x.date} · ${labels[x.current]}" aria-current="${step === x.j}"></button>`).join('')}</div>
 <input id="week" type="range" min="0" max="59" aria-label="${t('周次', 'Week')}" value="${step}">
 <div class="axis"><span>${line[0].date}</span><strong>${r.date}</strong><span>${line.at(-1).date}</span></div>
 <div class="legend">${labels.map((n, i) => `<span class="f${i}">${n} · ${line.filter((x) => x.current === i).length}</span>`).join('')}</div></section>
 <div class="bar"><h2>${t('本周', 'This week')} · ${labels[r.previous]}${changed ? ' → ' + labels[r.current] : t(' 留任', ' stays')}</h2><button id="next" ${swaps.length ? '' : 'disabled'}>${t('跳到下一次换人', 'Next switch')} ↗</button></div>
 <p class="insight">${reason} ${t('最新可用周报始于 ', 'Latest report starts ')}${r.cut}</p>
 ${table(
   t(['专家', '早期差距', '近三周差距', '退化警报'], ['Expert', 'Earlier', 'Recent', 'Alert']),
   idx.map((i) => [
     labels[i],
     r.old[i].toFixed(3),
     r.recent[i].toFixed(3),
     r.alerts[i] ? '<b class="hot">' + t('警报', 'Alert') + '</b>' : '—',
   ]),
   r.current,
 )}
 <p>${details}</p>
 <section class="card"><h3>${t('换个主控试试', 'Ask another lead')}</h3>
 <p>${normal ? t('Qwen3-4B 选了 ' + labels[r.votes[0]] + '。反转列表后，它选了 ' + labels[r.votes[1]] + '。', 'Qwen3-4B chose ' + labels[r.votes[0]] + '. With reversed order it chose ' + labels[r.votes[1]] + '.') : t('Qwen 只在默认参数下跑过。恢复默认可查看它的决定。', 'Qwen ran at default settings only. Reset to view its choices.')}</p>
 <div class="actions"><button id="reveal" aria-expanded="${reveal}">${reveal ? t('收起实际结果', 'Hide outcome') : t('揭晓实际结果', 'Reveal outcome')}</button><button id="reset">${t('恢复默认', 'Reset')}</button></div>
 ${reveal ? `<div id="outcome"><p>${g.n} ${t('款商品，共', 'products,')} ${g.actual} ${t('笔商品订单。', 'product orders.')}${changed ? t('换人后，每款商品的绝对误差' + (outcome > 0 ? '减少' : '增加') + Math.abs(outcome).toFixed(3) + ' 单。', ' Switching ' + (outcome > 0 ? 'saved ' : 'added ') + Math.abs(outcome).toFixed(3) + ' absolute errors per item.') : t('本周没有换人。', ' The incumbent stayed.')}</p>${table(labels, [g.errors.map((v) => (v / g.n).toFixed(3))], -1)}<small>${t('本周单品平均绝对误差，越小越好', 'This week’s MAE per item. Lower is better.')}</small></div>` : ''}</section>
 <h2>${t('60 周后，谁的误差更小？', 'Who missed by less over 60 weeks?')}</h2>
 <p>${t('按商品周加权的平均绝对误差。每款商品每周计一次，合计 171,826 次。', 'Mean absolute error across 171,826 product-weeks. Each product in each week counts once.')}</p>
 ${table(t(['策略', '所选组', '全部商品'], ['Policy', 'Band', 'Overall']), [metric(t('动态分工', 'Adaptive'), (x) => x.current), metric(t('冻结初始分工', 'Frozen'), (x) => x.initial), metric(t('总选近期第一', 'Recent best'), (x) => x.lead), ...labels.map((n, i) => metric(n, i)), metric(t('三者等权', 'Blend'), 'blend'), ...(normal ? [metric('Qwen3-4B', (x) => x.votes[0]), metric(t('Qwen 反序', 'Qwen reversed'), (x) => x.votes[1])] : [])], 0)}
 <p>${t('短期与长期专家分别用 2 周和 8 周订单均值，树模型用早期数据训练。变更回传时间只影响主控看到的专家成绩。订单历史照常更新。所有专家都做了预测，因此未接单的专家也能凭新表现重新获得机会。', 'The short and long experts average two and eight weeks. A tree was trained on earlier orders. Delayed feedback affects the lead’s scorecards only. All specialists keep making shadow predictions so they can earn assignments again.')}</p>
 <p class="insight">${t('默认设置下，动态分工比冻结分工少错约 0.95%。按周重采样得到的误差差值区间包含零，收益仍需验证。Qwen 的 180 次选择中有 18 次随候选顺序改变。','At default settings, adaptive routing lowered MAE by about 0.95%. The block bootstrap interval includes zero. Qwen changed 18 of 180 assignments when the list was reversed.')}</p>
 <footer><a href="https://github.com/MrYakBuilds/return-ops/blob/main/study/PROFILES.md">${t('研究结果和复现', 'Results and methods')} ↗</a><a href="https://archive.ics.uci.edu/dataset/502/online+retail+ii">D. Chen · UCI · CC BY 4.0 ↗</a><a href="./profiles.json">JSON</a></footer>`
}
function handle(e) {
  const { id, value } = e.target
  if (id === 'week') step = Number(value)
  else if (id === 'band') band = Number(value)
  else if (id === 'lag') lag = Number(value)
  else if (id === 'limit') limit = Number(value)
  else return
  reveal = false
  draw()
  $('#' + id).focus({ preventScroll: true })
}
$('#lab').onchange = handle
$('#lab').onclick = (e) => {
  const { id, dataset } = e.target
  if (id === 'reveal') reveal = !reveal
  else {
    reveal = false
    if (id === 'reset') {
      lag = 1
      limit = 0.08
    } else if (id === 'next') {
      const a = timeline(band).filter((x) => x.current !== x.previous)
      step = (a.find((x) => x.j > step) || a[0]).j
    } else if (dataset.week !== undefined) step = Number(dataset.week)
    else return
  }
  draw()
}
try {
  const res = await fetch('./profiles.json')
  data = await res.json()
  step = timeline(band).find((x) => x.current !== x.previous)?.j ?? 0
  $('#lang').onclick = () => {
    en = !en
    localStorage.lang = t('zh', 'en')
    draw()
  }
  draw()
} catch {
  $('#lab').textContent = t('加载失败，请刷新', 'Unable to load. Refresh and retry.')
}
