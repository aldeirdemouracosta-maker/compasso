const { chromium } = require('playwright');
(async () => {
  const b = await chromium.launch();
  const p = await b.newPage({ viewport: { width: 1300, height: 1000 } });
  const errs = [];
  p.on('pageerror', e => errs.push('PAGE ' + e.message));
  p.on('console', m => { if (m.type() === 'error' && !/Failed to load resource|favicon/.test(m.text())) errs.push('CONSOLE ' + m.text()); });
  await p.goto('http://localhost:8766/web/index.html');
  await p.click('#t-score');
  await p.waitForTimeout(1500);
  const load = async tex => {
    await p.evaluate(t => { window.__renderDone = false; api.tex(t); }, tex);
    await p.waitForFunction('window.__renderDone', null, { timeout: 60000 });
    await p.waitForTimeout(500);
  };
  await load('\\title "T"\\tempo 80\\tuning E4 B3 G3 D3 A2 E2\\ts 4 4\\staff{score tabs}\\instrument 25\n.\n0.1.4 3.2.4 0.3.4 2.3.4 |');
  await p.click('.toggle:has(#hands-on)');
  const insts = await p.$$eval('#g-inst option', o => o.map(x => x.value).filter(v => v && v !== 'auto'));
  for (const inst of insts) {
    await p.selectOption('#g-inst', inst);
    await p.waitForTimeout(300);
    for (const h of await p.$$('#g-vis, #g-lh, #g-rh, #g-smart, #g-compact, #g-pat')) {
      if (await h.isVisible().catch(() => false)) await h.click({ timeout: 1500 }).catch(() => {});
    }
  }
  // Treino de violão: acordes trocam junto com o compasso.
  await p.evaluate(() => { document.getElementById('tv-card').open = true; });
  const chord = () => p.textContent('#tv-chord');
  if (await chord() !== 'C') errs.push('TREINO primeiro acorde deveria ser C');
  await p.$eval('#tv-bpm', r => { r.value = 240; r.dispatchEvent(new Event('input')); });
  await p.evaluate(() => { window.__notes = 0; const o = AudioBufferSourceNode.prototype.start; AudioBufferSourceNode.prototype.start = function (t) { window.__notes++; return o.call(this, t); }; });
  await p.click('#tv-play');
  await p.waitForFunction(() => document.getElementById('tv-chord').textContent === 'G', null, { timeout: 8000 }).catch(() => errs.push('TREINO o acorde não trocou'));
  await p.click('#tv-play');
  if (!(await p.evaluate(() => window.__notes > 5))) errs.push('TREINO o acorde não soou');
  await p.selectOption('#tv-prog', 'custom');
  await p.fill('#tv-prog-custom', 'Bm xyz');
  if (await chord() !== 'Bm' || !(await p.textContent('#tv-prog-msg')).includes('xyz')) errs.push('TREINO acordes digitados');
  // Minha pasta de estudo: junta partitura e áudio de mesmo nome e abre.
  await p.evaluate(() => { document.getElementById('pa-card').open = true; });
  await p.setInputFiles('#pa-files', [
    { name: 'valsa.alphatex', mimeType: 'text/plain', buffer: Buffer.from('\\title "Pasta"\n.\n0.1.4 1.1.4 3.1.4 0.1.4 |') },
    { name: 'valsa.wav', mimeType: 'audio/wav', buffer: Buffer.alloc(44) },
    { name: 'leia.txt', mimeType: 'text/plain', buffer: Buffer.from('x') },
  ]);
  if (await p.locator('#pa-lista button').count() !== 1) errs.push('PASTA deveria listar 1 música');
  await p.evaluate(() => { window.__renderDone = false; });
  await p.click('#pa-lista button');
  await p.waitForFunction(() => window.__renderDone && api.score.title === 'Pasta', null, { timeout: 30000 }).catch(() => errs.push('PASTA não abriu a partitura'));
  if (!(await p.isVisible('#pa-audio'))) errs.push('PASTA sem o player de áudio');
  // Som do instrumento: o botão cala e devolve a faixa (o metrônomo não muda).
  const mudos = await p.evaluate(() => {
    const vistos = [], orig = api.changeTrackMute.bind(api);
    api.changeTrackMute = (t, m) => { vistos.push(m); orig(t, m); };
    const c = document.getElementById('som'); c.checked = false; c.onchange(); c.checked = true; c.onchange();
    return vistos.join();
  });
  if (mudos !== 'true,false') errs.push('SOM não calou e devolveu a faixa: ' + mudos);
  console.log('instrumentos testados:', insts.length, '| erros:', errs.length ? errs : 'nenhum');
  await b.close();
  if (errs.length) process.exit(1);
})();
