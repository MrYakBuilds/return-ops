const $ = (s) => document.querySelector(s)
let en = localStorage.lang === 'en',
  key = 'zone',
  idx = 5,
  run,
  extra
const t = (a, b) => (en ? b : a)
const esc = (x) => String(x).replaceAll('&', '&amp;').replaceAll('<', '&lt;').replaceAll('>', '&gt;')
const num = (x) => x.toLocaleString('en-US')
const pct = (x) => (x * 100).toFixed(x > 0.9999 || x < 0.0001 ? 4 : 2) + '%'
const acc = (x) => pct(x.correct / x.n)
const part = () => run.streams[key]
const days = () => part().daily
const event = () => part().events[0]
const names = () => ({
  zone: t('拥堵区费 · 2025', 'Zone · 2025'),
  meter: t('计价附加费 · 2022', 'Meter · 2022'),
  control: t('稳定对照', 'Control'),
})
const actions = () => ({
  A: t('继续观察', 'Monitor'),
  B: t('申请复核', 'Request review'),
  C: t('等待确认', 'Wait'),
})
const labels = () => ({
  seed: t('初始拟合', 'Fit'),
  archive: t('旧账留出', 'Old holdout'),
  online: t('持续监测', 'Monitor'),
  test: t('新账留出', 'New holdout'),
})
const labels2 = () => ({
  frozen: t('冻结旧版', 'Frozen'),
  overwrite: t('直接覆盖', 'Overwrite'),
  replay: t('混合回放', 'Replay'),
  versioned: t('按日期取版', 'Versioned'),
})
const dayIndex = (stamp) => days().findIndex((x) => x.day === stamp)
const clearBox = () =>
  t(
    '稳定对照沿用 2025 年同期的改善附加费字段，看系统会不会误更新。',
    'The control tracks the improvement fee on the same 2025 files to check for spurious updates.',
  )
function update() {
  const list = days(),
    d = list[idx]
  const pos = (i) => (i * 600) / (list.length - 1)
  const line = (field) => list.map((v, i) => pos(i) + ',' + (188 - 176 * v[field])).join(' ')
  const path = (field, color, dash) =>
    `<polyline points="${line(field)}" fill="none" stroke="${color}" stroke-width="2.8" stroke-dasharray="${dash}" vector-effect="non-scaling-stroke"/>`
  const x = pos(idx)
  $('#plot').innerHTML =
    `<rect x="${pos(list.length - 28)}" y="0" width="${600 - pos(list.length - 28)}" height="200" fill="#ecf1ff"/>${[12, 100, 188].map((y) => '<path d="M0 ' + y + 'H600" stroke="#dae2e2"/>').join('')}${path('rate', '#00685a', 'none')}${path('forecast', '#3555da', '6 4')}<path d="M${x} 0V200" stroke="#4d5662"/>${['rate', 'forecast'].map((f, j) => `<circle cx="${x}" cy="${188 - 176 * d[f]}" r="5" fill="${j ? '#3555da' : '#00685a'}" stroke="white"/>`).join('')}`
  $('#when').value = idx
  $('#details').innerHTML = `<b>${d.day}　·　${labels()[d.phase]} / v${d.version}</b><div class="stats">${[
    [t('行程数', 'Trips'), num(d.n)],
    [t('实际占比', 'Observed'), pct(d.rate)],
    [t('预测占比', 'Forecast'), pct(d.forecast)],
  ]
    .map(([a, b]) => '<div><small>' + a + '</small><strong>' + b + '</strong></div>')
    .join(
      '',
    )}</div><p class="note">${t('偏差', 'Gap')} ${d.gap > 0 ? '+' : ''}${d.gap} pp　·　${d.action ? 'Qwen ' + actions()[d.action] : d.day === event()?.validation ? t('用当天数据验证候选版本', 'Validate challenger') : t('当天未调用模型', 'No model call')}</p>`
}
function timeline() {
  const item = event()
  if (!item)
    return (
      '<p>' +
      clearBox() +
      '</p><p>' +
      t('没有触发更新，保留 v0。', 'No updates. Version 0 retained.') +
      '</p>'
    )
  const list = [
    [item.start, t('首个偏差日', 'First deviation')],
    [item.alert, t('连续两天偏差', 'Two-day alert')],
    [item.validation, t('次日验证', 'Next-day check')],
    [part().bank[1].known, t('新版可用', 'New version ready')],
  ]
  return (
    '<div class="timeline">' +
    list
      .map(([stamp, label]) => `<button data-at="${dayIndex(stamp)}">${stamp}<b>${label} ↗</b></button>`)
      .join('') +
    '</div><p class="note">' +
    t('验证日 Brier 损失越小越好。', 'Lower Brier loss is better.') +
    ' ' +
    item.live.toFixed(4) +
    ' → ' +
    item.shadow.toFixed(4) +
    '</p>'
  )
}
function lookup() {
  const at = $('#at').value,
    known = $('#known').value
  const i = part().bank.findLastIndex((x) => x.effective <= at && x.known <= known)
  const v = part().bank[i]
  $('#recall').innerHTML = v
    ? `<strong>v${i} · ${t('该版适用起点', 'Effective from')} ${v.effective}</strong>${t('系统获知时间', 'Available from')} ${v.known}`
    : t('当时还没有可用版本。', 'No version was available yet.')
}
function options(selected) {
  return days()
    .map((x) => `<option value="${x.day}" ${x.day === selected ? 'selected' : ''}>${x.day}</option>`)
    .join('')
}
function comparisons() {
  const c = part().checks
  return `<table><thead><tr><th>${t('记忆方式', 'Memory')}</th><th>${t('旧账', 'Old')}</th><th>${t('新账', 'New')}</th></tr></thead><tbody>${Object.entries(
    c,
  )
    .map(
      ([k, v]) =>
        `<tr class="${k === 'versioned' ? 'keep' : ''}"><td>${labels2()[k]}</td><td>${acc(v.old)}</td><td>${acc(v.new)}</td></tr>`,
    )
    .join(
      '',
    )}</tbody></table><p class="note">${t('旧账取第 3、4 日，新账取最后 28 日。占比达到 50% 就预测该行程有目标费用。', 'Old uses days 3–4. New uses the final 28 days. A predicted probability of at least 50% yields a positive label.')}</p>`
}
function render() {
  document.documentElement.lang = t('zh-CN', 'en')
  $('#lang').textContent = t('EN', '中文')
  const list = days(),
    last = list.at(-1).day,
    item = event(),
    hold = part().checks.versioned
  const prompt = item ? t('复盘文字可能有错。', 'Model commentary can be wrong.') : ''
  const desc =
    key === 'control'
      ? clearBox()
      : key === 'meter'
        ? t(
            '预测每笔行程的改善附加费是否为 1 美元。2022 年 12 月 19 日新费率开始生效，车辆需先完成计价器校准。',
            'Predict whether the recorded improvement fee equals $1. The December 19, 2022 change depended on meter recalibration.',
          )
        : t(
            '预测每笔行程是否记录拥堵区费用。官方起始日是 2025 年 1 月 5 日，前一天已有少量正值。',
            'Predict a positive CBD charge. The official start was January 5, 2025. A small share appeared a day earlier.',
          )
  const explanation =
    key === 'meter'
      ? t(
          '模型把正偏差说成了低于预测。实际占比高于预测，不能依据这段文字自动改规则。',
          'The model reversed the sign. Observations exceeded forecasts. This note cannot authorize an update.',
        )
      : t(
          '这两个数是连续两天的正偏差。模型建议降低复杂度，本次数据没有验证这个解释。',
          'These are two positive daily gaps. The proposed complexity change is unsupported by this experiment.',
        )
  $('#lab').innerHTML =
    `<div class="intro"><small>FIELDNOTES / NYC TLC · QWEN3-4B</small><h1>${t('规则变了，旧账怎么算？', 'New rules. What happens to old trips?')}</h1><p>${t('把六个月的真实出租车记录按天回放。系统只看上车区域和历史收费结果。监测模型看不到规则日期，要从预测偏差里发现变化。', 'Replay six months of real yellow taxi records. Forecasts use pickup zone and past charges. The monitor sees only prediction gaps, without policy dates.')}</p></div>
 <nav>${Object.entries(names())
   .map(([k, n]) => `<button data-stream="${k}" aria-pressed="${k === key}">${n}</button>`)
   .join('')}</nav>
 <p>${desc}</p><div class="wrap"><section class="card"><div class="legend"><span>${t('实际', 'Observed')}</span><span class="guess">${t('预测', 'Forecast')}</span><small>0–100%</small></div>
 <svg id="plot" class="chart" viewBox="0 0 600 200" preserveAspectRatio="none" role="img" aria-label="${t('每日实际和预测占比', 'Daily observed and forecast shares')}"></svg>
 <div class="axis"><span>${list[0].day}</span><span>${t('浅蓝区为新账测试', 'Shaded test window')}</span><span>${last}</span></div>
 <input type="range" aria-label="${t('日期', 'Date')}" min="0" max="${list.length - 1}" id="when"><div id="details" aria-live="polite"></div>
 <div class="actions">${[
   [2, t('旧账', 'Old')],
   [idx - 1, '←'],
   [idx + 1, '→'],
   [list.length - 1, t('新账', 'New')],
 ]
   .map(([i, n], j) => `<button data-step="${j}" data-at="${i}">${n}</button>`)
   .join('')}</div></section>
 <section class="card"><h3>${t('何时更新？', 'When to update?')}</h3>${timeline()}</section></div>
 ${item ? `<details class="card"><summary>${t('查看 Qwen 的原始复盘', 'Inspect the Qwen note')}</summary><blockquote>${esc(item.note)}</blockquote><p id="alert">${prompt} ${explanation}</p></details>` : ''}
 <h2>${t('一次更新，四种记忆方式', 'Four ways to remember')}</h2>
 <div class="compare"><section class="card"><h3>${t('留出行程准确率', 'Held-out accuracy')}</h3><p class="note">${num(hold.old.n)} + ${num(hold.new.n)} ${t('笔行程', 'trips')}</p>${comparisons()}</section>
 <section class="card"><h3>${t('用两个日期查版本', 'Look up a snapshot')}</h3><p>${t('行程日期决定适用范围，查询日期限制能看到的版本。改变日期，重现当时所知。', 'Trip date controls applicability. The knowledge cutoff hides versions that did not yet exist.')}</p><div class="picks"><label>${t('行程日期', 'Trip date')}<select id="at">${options(item?.start || list[3].day)}</select></label><label>${t('截至哪天', 'Known by')}<select id="known">${options(last)}</select></label></div>
 <div id="recall" aria-live="polite"></div><div class="actions"><button id="then">${t('按当时所知', 'At trip time')}</button><button id="today">${t('事后复查', 'Retrospective')}</button></div></section></div>
 <h2>${t('反馈晚到，还能跟上吗？', 'What if feedback arrives late?')}</h2>
 <div class="card"><div class="stats">${Object.entries(extra[key].delays)
   .map(([lag, x]) => `<div><small>+${lag} ${t('天', 'days')}</small><strong>${acc(x)}</strong></div>`)
   .join(
     '',
   )}</div><p class="note">${t('这是额外的延迟压力测试。固定初版，把更新可用时间往后推，统计第 5 日到末日的行程。TLC 按月发布，逐日回放不代表实时接入。', 'Stress test from day five onward. Initial model fixed, update availability shifted later. TLC publishes monthly. This replay has no live feed.')}</p></div>
 <p>${t('日期分版保存的是区域预测参数。Qwen 的权重没有更新。本实验只预测已记录的收费标记，无法判断单笔收费是否合规。', 'Versions store zone forecasts. Qwen weights remain frozen. The experiment predicts recorded flags and cannot assess individual fare compliance.')}</p>
 <footer><a href="https://github.com/MrYakBuilds/return-ops/blob/main/study/MEMORY.md">${t('方法、论文与代码', 'Methods and papers')} ↗</a><a href="https://www.nyc.gov/site/tlc/about/tlc-trip-record-data.page">NYC TLC ↗</a><a href="./memory.json">JSON ↗</a><a href="./inquiry.html">${t('上次实验', 'Prior study')}</a><a href="./conflict.html">${t("下一步 · 选择性遗忘","Next · Selective forgetting")} ↗</a></footer>`
  $('#when').oninput = (e) => {
    idx = Number(e.target.value)
    update()
  }
  $('#plot').onclick = (e) => {
    const b = $('#plot').getBoundingClientRect()
    idx = Math.round(((list.length - 1) * (e.clientX - b.left)) / b.width)
    update()
  }
  $('#at').onchange = $('#known').onchange = lookup
  $('#then').onclick = () => {
    $('#known').value = $('#at').value
    lookup()
  }
  $('#today').onclick = () => {
    $('#known').value = last
    lookup()
  }
  lookup()
  update()
}
$('#lab').addEventListener('click', (e) => {
  const b = e.target.closest('button')
  if (!b) return
  if (b.dataset.stream) {
    key = b.dataset.stream
    idx = event() ? dayIndex(event().alert) : 5
    render()
  } else if (b.dataset.at !== undefined) {
    const step = Number(b.dataset.step)
    idx = Math.min(
      days().length - 1,
      Math.max(0, step === 1 ? idx - 1 : step === 2 ? idx + 1 : Number(b.dataset.at)),
    )
    update()
  }
})
try {
  ;[run, extra] = await Promise.all(
    ['memory', 'delays'].map(async (n) => {
      const r = await fetch('./' + n + '.json')
      if (!r.ok) throw Error()
      return r.json()
    }),
  )
  $('#lang').onclick = () => {
    en = !en
    localStorage.lang = t('zh', 'en')
    render()
  }
  render()
} catch {
  $('#lab').textContent = t('无法加载记录，请刷新。', 'Failed to load the replay.')
}
