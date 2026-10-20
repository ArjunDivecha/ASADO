async (page) => {
  const root = '/Users/arjundivecha/Dropbox/AAA Backup/A Working/ASADO/Data/work/experiments/nn_adaptive_selection/results';
  const url = 'http://127.0.0.1:61615/results/report.html';
  const checks = [];
  const screenshots = [];
  let reportHash;
  function check(name, ok) {
    if (!ok) throw new Error(name);
    checks.push(name);
  }
  for (const [name,width,height] of [['desktop',1440,1000],['mobile',390,844],['narrow',320,800]]) {
    const ctx = await page.context().browser().newContext({viewport:{width,height}});
    const p = await ctx.newPage();
    const errors = [];
    p.on('pageerror', e => errors.push(e.message));
    try {
      await p.goto(url);
      await p.waitForFunction(() => document.getElementById('wealth-chart')?._fullData?.length === 11 && document.getElementById('relative-chart')?._fullData?.length === 9);
      const state = await p.evaluate(() => ({
        width:innerWidth, scroll:document.documentElement.scrollWidth,
        title:document.querySelector('h1').textContent,
        tableRows:document.querySelector('table tbody').rows.length,
        plots:[...document.querySelectorAll('.js-plotly-plot')].map(g => ({
          traces:g._fullData.length, finite:g._fullData.every(t => Array.from(t.y).every(Number.isFinite)),
          lengths:g._fullData.map(t => t.y.length), paths:[...g.querySelectorAll('.js-line')].filter(x => (x.getAttribute('d')||'').length>30).length,
          width:g.getBoundingClientRect().width
        }))
      }));
      check(name+'_page_width',state.scroll<=state.width);
      check(name+'_table',state.tableRows===17);
      check(name+'_title',state.title==='Adaptive NN allocation and retraining');
      check(name+'_plots',state.plots.length===2 && state.plots.every(x=>x.finite && x.lengths.every(n=>n===176) && x.paths>=x.traces && x.width>=270));
      check(name+'_no_js_errors',errors.length===0);
      const shot=root+'/'+name+'.png';
      await p.screenshot({path:shot}); screenshots.push(shot);
      await p.locator('#wealth-chart').scrollIntoViewIfNeeded();
      const chartshot=root+'/'+name+'_plot.png';
      await p.locator('#wealth-chart').screenshot({path:chartshot}); screenshots.push(chartshot);
      if(name==='desktop') {
        const links=await p.locator('a').evaluateAll(nodes=>nodes.map(x=>x.href));
        for(const link of links) {
          const response=await p.request.get(link);
          check('link_'+new URL(link).pathname.split('/').at(-1),response.status()===200 && (await response.body()).length>0);
        }
        const legend=p.locator('#wealth-chart .legendtoggle').first();
        await legend.click();
        await p.waitForFunction(() => document.getElementById('wealth-chart')._fullData[0].visible==='legendonly');
        check('legend_hide',true);
        await legend.click();
        await p.waitForFunction(() => document.getElementById('wealth-chart')._fullData[0].visible!== 'legendonly');
        check('legend_restore',true);
        const plotted = await p.evaluate(() => document.getElementById('wealth-chart')._fullData.map(t=>({name:t.name,last:Array.from(t.y).at(-1)})));
        const summary=await (await p.request.get('http://127.0.0.1:61615/results/summary.json')).json();
        const controls=summary.pooled.filter(r=>['equal8','strong8'].includes(r.book));
        check('plotted_control_wealth',Math.abs(plotted[0].last-controls[0].ending_wealth)<1e-10 && Math.abs(plotted[1].last-controls[1].ending_wealth)<1e-10);
        reportHash=await p.evaluate(async () => {
          const bytes=await (await fetch(location.href)).arrayBuffer();
          const hash=await crypto.subtle.digest('SHA-256',bytes);
          return Array.from(new Uint8Array(hash)).map(v=>v.toString(16).padStart(2,'0')).join('');
        });
      }
    } finally { await ctx.close(); }
  }
  const evidence={status:'awaiting_visual_review',passed:checks.length,checks,desktop:true,mobile:true,plots:true,links:true,
    visual_review:false,report_sha256:reportHash,screenshots};
  return evidence;
}
