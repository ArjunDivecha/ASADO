async (page) => {
  const root='/Users/arjundivecha/Dropbox/AAA Backup/A Working/ASADO/Data/work/experiments/nn_adaptive_matched/results';
  const url='http://127.0.0.1:52859/report.html';
  const checks=[];const screenshots=[];let reportHash;
  const check=(name,ok)=>{if(!ok)throw new Error(name);checks.push(name);};
  for(const [name,width,height] of [['desktop',1440,1000],['mobile',390,844],['narrow',320,800]]) {
    const context=await page.context().browser().newContext({viewport:{width,height}});
    const p=await context.newPage();const errors=[];p.on('pageerror',e=>errors.push(e.message));
    try {
      await p.goto(url);
      await p.waitForFunction(()=>['fresh_wealth','fresh_relative','retained8_wealth','retained8_relative'].every(id=>document.getElementById(id)?._fullData?.length));
      const state=await p.evaluate(()=>({width:innerWidth,scroll:document.documentElement.scrollWidth,
        title:document.querySelector('h1').textContent,
        tables:[...document.querySelectorAll('table')].slice(0,2).map(t=>t.tBodies[0].rows.length),
        plots:[...document.querySelectorAll('.js-plotly-plot')].map(g=>({id:g.id,traces:g._fullData.length,
          finite:g._fullData.every(t=>Array.from(t.y).every(Number.isFinite)),lengths:g._fullData.map(t=>t.y.length),
          paths:[...g.querySelectorAll('.js-line')].filter(v=>(v.getAttribute('d')||'').length>30).length,
          width:g.getBoundingClientRect().width}))}));
      check(name+'_no_page_overflow',state.scroll<=state.width);
      check(name+'_title',state.title==='Corrected NN allocation comparison');
      check(name+'_matched_tables',state.tables.length===2&&state.tables.every(n=>n===18));
      check(name+'_plot_counts',JSON.stringify(state.plots.map(x=>x.traces))==='[11,9,11,9]');
      check(name+'_plot_data',state.plots.every(x=>x.finite&&x.lengths.every(n=>n===176)&&x.paths>=x.traces&&x.width>=270));
      check(name+'_no_js_errors',errors.length===0);
      const header=root+'/'+name+'.png';await p.screenshot({path:header});screenshots.push(header);
      for(const id of ['fresh_wealth','retained8_wealth']) {
        await p.locator('#'+id).scrollIntoViewIfNeeded();
        const path=root+'/'+name+'_'+id+'.png';await p.locator('#'+id).screenshot({path});screenshots.push(path);
      }
      if(name==='desktop') {
        const summary=await (await p.request.get('http://127.0.0.1:52859/summary.json')).json();
        const plotted=await p.evaluate(()=>['fresh','retained8'].map(arm=>({arm,values:document.getElementById(arm+'_wealth')._fullData.map(t=>Array.from(t.y).at(-1))})));
        const ids=['equal8','strong8','s1_softmax','s1_sparsemax','s1_entmax','s1_positive','s2_softmax','s2_sparsemax','s2_entmax','s2_positive','combined'];
        for(const arm of plotted)for(let i=0;i<ids.length;i++) {
          const saved=summary.pooled.find(row=>row.arm===arm.arm&&row.book===ids[i]);
          check('plotted_wealth_'+arm.arm+'_'+ids[i],Math.abs(arm.values[i]-saved.ending_wealth)<1e-10);
        }
        const links=await p.locator('a').evaluateAll(nodes=>nodes.map(n=>n.href));
        for(const href of links){const r=await p.request.get(href);check('download_'+new URL(href).pathname.split('/').at(-1),r.status()===200&&(await r.body()).length>0);}
        const legend=p.locator('#fresh_wealth .legendtoggle').first();
        await legend.click();await p.waitForFunction(()=>document.getElementById('fresh_wealth')._fullData[0].visible==='legendonly');check('legend_hide',true);
        await legend.click();await p.waitForFunction(()=>document.getElementById('fresh_wealth')._fullData[0].visible!=='legendonly');check('legend_restore',true);
        await p.locator('details summary').click();
        check('interval_details_open',await p.locator('details').getAttribute('open')!==null);
        check('all_interval_rows',await p.locator('details table tbody tr').count()===54);
        reportHash=await p.evaluate(async()=>{const bytes=await(await fetch(location.href)).arrayBuffer();return Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',bytes))).map(v=>v.toString(16).padStart(2,'0')).join('');});
      }
    } finally {await context.close();}
  }
  return {status:'awaiting_visual_review',passed:checks.length,checks,desktop:true,mobile:true,narrow:true,
    plots:true,links:true,visual_review:false,report_sha256:reportHash,screenshots};
}
