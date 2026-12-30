const { chromium } = require('playwright');
(async () => {
  const b = await chromium.launch();
  const p = await b.newPage({ viewport: { width: 1300, height: 1000 } });
  const errs = [];
  p.on('pageerror', e => errs.push('PAGE ' + e.message));
  p.on('console', m => { if (m.type() === 'error' && !/Failed to load resource|favicon/.test(m.text())) errs.push('CONSOLE ' + m.text()); });
  await p.goto('http://localhost:8766/web/index.html');
  if (!(await p.isVisible('#abertura'))) errs.push('ABERTURA não apareceu');
  await p.click('#entrar');
  if (await p.locator('#album .capa').count() !== 2) errs.push('BIBLIOTECA sem os exemplos');
  await p.evaluate(() => { window.__renderDone = false; });
  await p.click('#album .capa');
  await p.waitForFunction(() => window.__renderDone && api.score.title === 'Frère Jacques', null, { timeout: 60000 }).catch(() => errs.push('BIBLIOTECA não abriu o exemplo'));
  if ((await p.evaluate(() => api.score.masterBars.length)) !== 8) errs.push('EXEMPLO deveria ter 8 compassos');
  await p.waitForTimeout(1500);
  if (await p.evaluate(() => document.documentElement.scrollWidth > innerWidth)) errs.push('TOCAR a página ficou mais larga que a tela');
  await p.click('#dk-barras button >> nth=4');
  if ((await p.textContent('#dk-pos')) !== 'Compasso 5 de 8') errs.push('PLAYER não saltou de compasso');
  if ((await p.textContent('#dk-titulo')) !== 'Frère Jacques') errs.push('PLAYER sem o título');
  await p.click('#t-study');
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
  await p.click('#t-treino');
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
  await p.click('#t-video');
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
  // Tom: subir 2 semitons muda o som e as casas; voltar ao original restaura.
  await p.evaluate(() => { window.__renderDone = false; api.tex('.\n3.5.4 3.2.4 1.2.4 (0.1 1.2 0.3).4 |'); });
  await p.waitForFunction(() => window.__renderDone && document.getElementById('tom').options.length === 12);
  const tom = async k => p.evaluate(async k => {
    const s = document.getElementById('tom'); s.value = k; s.onchange();
    await new Promise(r => setTimeout(r, 600));
    const bts = api.score.tracks[0].staves[0].bars[0].voices[0].beats;
    return { alturas: bts.map(b => b.notes.map(n => n.realValue).sort((a, b) => a - b).join(' ')).join(), casas: bts.map(b => b.notes.map(n => n.string + ':' + n.fret).sort().join(' ')).join(), ks: api.score.masterBars[0].keySignature };
  }, k);
  const t0 = await tom('0'), t2 = await tom('2'), t0b = await tom('0');
  const sobe = t0.alturas.split(',').map(x => x.split(' ').map(n => +n + 2).join(' ')).join();
  if (t2.alturas !== sobe) errs.push(`TOM +2 errado: ${t0.alturas} -> ${t2.alturas}`);
  if (t2.ks !== 2) errs.push('TOM +2 deveria ter armadura de Ré (2 sustenidos): ' + t2.ks);
  if (t0b.casas !== t0.casas || t0b.alturas !== t0.alturas) errs.push('TOM original não voltou');
  // Grade com vários instrumentos: o seletor troca o que aparece, sem erros.
  await p.click('#t-score');
  await p.evaluate(() => { window.__renderDone = false; api.tex('\\title "Grade"\n.\n\\track "Violão"\n\\staff{score tabs}\n\\tuning E4 B3 G3 D3 A2 E2\n0.1.4 1.1.4 3.1.4 0.1.4 |\n\\track "Baixo"\n\\staff{score tabs}\n\\tuning G2 D2 A1 E1\n3.3.2 3.4.2 |\n\\track "Solo"\n\\staff{score tabs}\n\\tuning E4 B3 G3 D3 A2 E2\n5.1.4 3.1.4 1.1.4 0.1.4 |'); });
  await p.waitForFunction(() => window.__renderDone && api.score.title === 'Grade', null, { timeout: 30000 }).catch(() => errs.push('GRADE não carregou'));
  await p.waitForTimeout(500);
  const opcoes = await p.$$eval('#faixa option', o => o.map(x => x.textContent));
  if (opcoes.join() !== 'Violão,Baixo,Solo,Todos os instrumentos') errs.push('GRADE opções: ' + opcoes.join());
  for (const [v, esperado] of [['1', 'Baixo'], ['2', 'Solo'], ['all', 'Violão,Baixo,Solo'], ['0', 'Violão']]) {
    await p.selectOption('#faixa', v);
    await p.waitForTimeout(700);
    const nomes = await p.evaluate(() => api.tracks.map(t => t.name).join());
    if (nomes !== esperado) errs.push(`GRADE mostrando ${nomes} em vez de ${esperado}`);
  }
  // Estudos por ritmo: todos carregam e cada compasso fecha certinho.
  const estudos = await p.$$eval('.ritmo b', els => els.map(e => e.textContent));
  if (estudos.length !== 17) errs.push('ESTUDOS deveria ter 17 ritmos: ' + estudos.length);
  for (const nome of estudos) for (const tipo of ['batida', 'dedilhado']) {
    const r = await p.evaluate(([nome, tipo]) => new Promise(ok => {
      window.__renderDone = false; let n = 0;
      api.tex(estudoTex(nome, tipo));
      const espera = () => {
        if (window.__renderDone && api.score.title === nome && api.score.subTitle.toLowerCase() === tipo)
          return ok(api.score.masterBars.length === 5 && api.score.tracks[0].staves[0].bars.every(b => b.voices[0].beats.reduce((s, x) => s + x.playbackDuration, 0) === b.masterBar.calculateDuration()));
        if (++n > 300) return ok('não carregou');
        setTimeout(espera, 100);
      };
      espera();
    }), [nome, tipo]);
    if (r !== true) errs.push(`ESTUDO ${nome} (${tipo}): ${r === false ? 'compasso não fecha' : r}`);
  }
  // No celular os controles principais precisam continuar à vista.
  await p.setViewportSize({ width: 390, height: 844 });
  await p.click('#t-score');
  await p.waitForTimeout(500);
  for (const id of ['play', 'stop']) if (!(await p.isVisible('#' + id))) errs.push('CELULAR sem o botão ' + id);
  console.log('instrumentos testados:', insts.length, '| erros:', errs.length ? errs : 'nenhum');
  await b.close();
  if (errs.length) process.exit(1);
})();
