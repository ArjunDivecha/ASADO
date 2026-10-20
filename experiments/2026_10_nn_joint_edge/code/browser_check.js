async (page) => {
  const context = await page.context().browser().newContext();
  const p = await context.newPage();
  const base = 'http://127.0.0.1:62957/';
  const root = '/Users/arjundivecha/Dropbox/AAA Backup/A Working/ASADO/Data/work/experiments/nn_joint_edge/results/';
  const results = [];
  let passed = 0;
  const failures = [];
  const check = (name, ok) => { if (ok) passed++; else failures.push(name); };
  const errors = [];
  p.on('pageerror', err => errors.push(String(err)));
  try {
    const sr = await p.request.get(base + 'summary.json');
    const summary = await sr.json();
    const wealth = Object.fromEntries(summary.portfolios.map(row => [row.book, row.ending_wealth]));
    for (const [name, width, height] of [['desktop',1440,1000],['mobile',390,844],['narrow',320,800]]) {
      await p.setViewportSize({width,height});
      await p.goto(base + 'report.html', {waitUntil:'networkidle'});
      check(name+' title', (await p.title()).includes('Joint NN'));
      const dom = await p.evaluate(() => ({
        overflow: document.documentElement.scrollWidth > innerWidth + 1,
        tables: document.querySelectorAll('table').length,
        rows: document.querySelector('table tbody').rows.length,
        svg: [...document.querySelectorAll('svg')].map(s => ({
          lo: +s.dataset.yMin, hi: +s.dataset.yMax, relative:s.dataset.relative==='true',
          lines:[...s.querySelectorAll('polyline')].map(l => ({
            id:l.dataset.series,
            pts:l.getAttribute('points').trim().split(/\s+/).map(pt=>pt.split(',').map(Number))
          }))
        })),
        links:[...document.querySelectorAll('a')].map(a=>a.getAttribute('href'))
      }));
      check(name+' page width', !dom.overflow);
      check(name+' tables', dom.tables===2 && dom.rows===11);
      check(name+' plots', dom.svg.length===2);
      for (const [index, plot] of dom.svg.entries()) {
        check(name+' series count '+index, plot.lines.length===(plot.relative?4:5));
        for (const line of plot.lines) {
          const value = wealth[line.id] / (plot.relative ? wealth.existing_nn_strong8 : 1);
          const expected = 340 - (value-plot.lo)/(plot.hi-plot.lo)*310;
          const expectedStart = 340 - (1-plot.lo)/(plot.hi-plot.lo)*310;
          check(name+' path '+index+' '+line.id, line.pts.length===177 &&
            line.pts.every(pt=>pt.every(Number.isFinite)) &&
            Math.abs(line.pts.at(-1)[1]-expected)<.02 &&
            Math.abs(line.pts[0][1]-expectedStart)<.02 &&
            Math.max(...line.pts.map(pt=>pt[1]))-Math.min(...line.pts.map(pt=>pt[1]))>1);
        }
        await p.locator('svg').nth(index).screenshot({path:root+name+(index?'_relative.png':'_wealth.png')});
      }
      check(name+' table pan', await p.locator('.scroll').first().evaluate(el => {
        if (el.scrollWidth<=el.clientWidth) return true;
        el.scrollLeft=el.scrollWidth;const ok=el.scrollLeft>0;el.scrollLeft=0;return ok;
      }));
      const detail = p.locator('details').nth(1);
      await detail.locator('summary').click();
      check(name+' details open', await detail.getAttribute('open')!==null);
      await detail.locator('summary').click();
      check(name+' details closed', await detail.getAttribute('open')===null);
      for (const href of dom.links) check(name+' link '+href,(await p.request.get(base+href)).status()===200);
      await p.screenshot({path:root+name+'.png',fullPage:true});
      results.push({name,width,height,plots:dom.svg.length,links:dom.links.length,page_overflow:dom.overflow});
    }
    check('no page errors',errors.length===0);
    const sha = await p.evaluate(async () => {
      const bytes=await (await fetch('report.html')).arrayBuffer();
      const digest=await crypto.subtle.digest('SHA-256',bytes);
      return [...new Uint8Array(digest)].map(x=>x.toString(16).padStart(2,'0')).join('');
    });
    return {passed,failed:failures.length,failures,viewports:results,errors,report_sha256:sha};
  } finally { await context.close(); }
}
