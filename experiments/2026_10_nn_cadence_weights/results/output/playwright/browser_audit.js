async (page) => {
  const context = await page.context().browser().newContext({viewport: {width: 1440, height: 1000}});
  const p = await context.newPage();
  const checks = [], errors = [], geometries = [], links = [];
  const assert = (name, value) => { if (!value) throw Error(name); checks.push(name); };
  p.on('pageerror', e => errors.push(String(e)));
  p.on('console', m => { if (m.type() === 'error') errors.push(m.text()); });
  const root = '/Users/arjundivecha/Dropbox/AAA Backup/A Working/ASADO/Data/work/experiments/nn_cadence_weights/results/output/playwright/';
  try {
    await p.goto('http://127.0.0.1:62454/report.html');
    await p.waitForFunction(() => document.querySelector('#absolute').data?.length === 3);
    assert('40_complete_table_rows', await p.locator('.results-table').first().locator('tbody tr').count() === 40);
    const models = await p.locator('#model option').evaluateAll(xs => xs.map(x => x.value));
    const rules = await p.locator('#rule option').evaluateAll(xs => xs.map(x => x.value));
    for (const model of models) for (const rule of rules) {
      await p.locator('#model').selectOption(model);
      await p.locator('#rule').selectOption(rule);
      const ok = await p.evaluate(({model, rule}) => {
        const key = model+'/'+rule, row = rows.find(r => r.book === key), b = books[key];
        const a = document.querySelector('#absolute').data, r = document.querySelector('#relative').data;
        const end = b.returns.reduce((v, x) => v*(1+x), 100);
        return document.querySelector('#active').textContent === row.mean_ann_pct.toFixed(2)+'%' &&
          document.querySelector('#ir').textContent === row.ir.toFixed(2) &&
          Math.abs(a[0].y.at(-1)-end) < 1e-9 && a.length === 3 && r.length === 2 &&
          a.every(t => t.y.length === 261 && t.y.every(Number.isFinite) && t.y[0] === 100) &&
          r.every(t => t.y.length === 261 && t.y.every(Number.isFinite) && t.y[0] === 0);
      }, {model, rule});
      assert('selection_'+model+'/'+rule, ok);
    }
    await p.locator('#model').selectOption('soft_1m');
    await p.locator('#rule').selectOption('equal8');
    for (const [name,width,height] of [['desktop',1440,1000],['mobile',390,844]]) {
      await p.setViewportSize({width,height});
      await p.waitForFunction(() => ['absolute','relative'].every(id => {
        const e=document.getElementById(id);
        return Math.abs(e._fullLayout.width-e.getBoundingClientRect().width)<2;
      }));
      const geometry = await p.evaluate(() => ({
        viewport:innerWidth, body:document.documentElement.scrollWidth,
        metrics:[...document.querySelectorAll('.metrics strong')].every(e=>e.scrollWidth<=e.clientWidth+1),
        charts:['absolute','relative'].map(id=>{
          const e=document.getElementById(id),box=e.getBoundingClientRect();
          const legend=e.querySelector('.legend').getBoundingClientRect();
          const ticks=[...e.querySelectorAll('.xtick')].map(t=>t.getBoundingClientRect().bottom);
          return {id,width:box.width,layout:e._fullLayout.width,paths:e.querySelectorAll('path.js-line').length,
            legend_clear:legend.top>Math.max(...ticks)+2,legend_inside:legend.bottom<=box.bottom+1};
        })
      }));
      geometries.push({name,...geometry});
      assert(name+'_no_page_overflow',geometry.body<=geometry.viewport);
      assert(name+'_metrics_fit',geometry.metrics);
      assert(name+'_charts_framed',geometry.charts.every(x=>x.paths>=2&&x.legend_clear&&x.legend_inside));
      await p.evaluate(()=>scrollTo(0,0));
      await p.screenshot({path:root+name+'.png'});
      await p.locator('#absolute').scrollIntoViewIfNeeded();
      await p.screenshot({path:root+name+'_charts.png'});
      await p.locator('#relative').screenshot({path:root+name+'_relative.png'});
    }
    for (const summary of ['Cadence, stopping metric and weighting contrasts','Rank diagnostics']) {
      await p.getByText(summary,{exact:true}).click();
      assert('disclosure_'+summary,await p.getByText(summary,{exact:true}).evaluate(e=>e.parentElement.open));
    }
    assert('expanded_tables_no_page_overflow',await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
    const hrefs=await p.locator('.links a').evaluateAll(xs=>xs.map(x=>x.href));
    for (const href of hrefs) {
      const response=await p.request.get(href);const body=await response.body();
      assert('download_'+href.split('/').at(-1),response.ok()&&body.length>0);
      links.push({file:href.split('/').at(-1),status:response.status(),bytes:body.length});
    }
    assert('no_browser_errors',errors.length===0);
    return {passed:checks.length,failed:0,checks,geometries,links,errors};
  } finally { await context.close(); }
}
