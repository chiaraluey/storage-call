window.WRITEUP = D => {
  const runs = D.runs, valid = runs.filter(r => r.grade.verdict !== 'invalid');
  const pass = runs.filter(r => r.grade.verdict === 'pass');
  const pct = (a, b) => b ? Math.round(100 * a / b) : 0;
  const hiddenFail = pass.filter(r => r.grade.survival < 1).length;
  const cnt = {}; runs.forEach(r => cnt[r.grade.verdict] = (cnt[r.grade.verdict] || 0) + 1);
  const chem = {}; valid.forEach(r => { const c = r.design.chemistry; chem[c] = (chem[c] || 0) + 1; });
  const fav = Object.entries(chem).sort((a, b) => b[1] - a[1]);
  const top = D.board[0];
  const h = D.tests.find(t => t.id === 'houston-4h'), hs = (h.oracle_grade.scenarios || []).slice(1);
  const hLose = hs.filter(s => !s.ok).length;
  const kind = Object.fromEntries(D.tests.map(t => [t.id, t.kind]));
  const over = runs.filter(r => kind[r.test] === 'market' && r.grade.predicted_usd > 0 && r.grade.actual_usd < 0).length;
  const row = b => `<tr><td>${b.model}</td><td>${(100 * b.score).toFixed(0)}</td><td>${b.nominal_pass}/${b.n}</td><td>${(100 * b.capture).toFixed(0)}%</td><td>${(100 * b.survival).toFixed(0)}%</td><td>${b.invalid}</td></tr>`;
  return `
<h2>What we found</h2>
<blockquote>${D.board.length} open models took ${runs.length} tests. ${pct(pass.length, runs.length)}% of their designs passed the brief, and ${pct(hiddenFail, pass.length)}% of those failed at least one hidden test.</blockquote>
<p>Verdicts across all runs: ${Object.entries(cnt).map(([k, v]) => `<b>${v}</b> ${k}`).join(', ')}.
Favourite chemistries: ${fav.map(([k, v]) => `${k} (${v})`).join(', ') || 'n/a'}.
${top ? `Best model: <b>${top.model}</b> with a score of ${(100 * top.score).toFixed(0)} out of 100.` : ''}</p>
<p>In <b>${over}</b> market runs the model predicted a profit and the simulator found a loss on the very year it was given.
Models rarely do the arithmetic: a 4-hour LFP battery at about $275/kWh installed needs a daily price spread of roughly
$90-100/MWh, every day, just to pay back. In 2023 the median Houston day had a 4-hour spread of about $36/MWh, and only 88 days reached $90.</p>

<h3>The trap is the market itself</h3>
<p>The perfect answer to the Houston brief is a 100 MW / 600 MWh LFP plant planned on real 2023 prices. Replay the same plant on
the other hidden scenarios and it loses money in <b>${hLose} of ${hs.length}</b>. 2021 had Winter Storm Uri; 2023 had the summer
scarcity spikes; 2024 was flat. A battery earns almost all of its money on a handful of days, so a design tuned to one
year is a bet on the weather. The best Dallas answer on 2024 prices is to build nothing.</p>

<h3>Leaderboard</h3>
<table><tr><th>Model</th><th>Score</th><th>Passed brief</th><th>Capture</th><th>Hidden survival</th><th>Invalid</th></tr>${D.board.map(row).join('')}</table>
<p><i>Capture</i> is the share of the best achievable result on the brief. <i>Hidden survival</i> is the share of hidden scenarios
a design still passes. Score = half each. An invalid design (does not fit the site, exceeds the chemistry's C-rate, iron-air in
a garage) scores zero.</p>

<h3>Method</h3>
<p>Each brief gives the job, the real price summary or weather site, and a datasheet with six chemistries: installed cost per kW
and kWh, round-trip efficiency, cycle and calendar life, C-rate, self-discharge, capacity at −20, 0, 25 and 45 °C, the lowest charging
temperature and footprint. The model replies with JSON. Market tests are dispatched hour by hour with a linear program against a
full year of ERCOT day-ahead prices, then aged, replaced and discounted over 20 years. Reliability tests run the battery at end of
life through real hourly weather, so cold hides capacity, blocks charging and cuts power. An exhaustive oracle finds the best design
for every scenario, so every score is exact.</p>

<h3>Limits</h3>
<ul>
<li>Market revenue is day-ahead arbitrage only, with perfect foresight. Ancillary services are left out.</li>
<li>Each hidden year is repeated for the full project life: a stress test, not a forecast.</li>
<li>Chemistry values are rounded public ranges (PNNL 2022, NREL ATB 2024, vendor sheets). Iron-air is pre-commercial.</li>
<li>Only small open models, one sample each at temperature 0, on a CPU. The harness takes any OpenAI-compatible API.</li>
</ul>`;
};
