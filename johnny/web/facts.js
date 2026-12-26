"use strict";
window.JohnnyFacts = (() => {
  const {empty,controls,detailBlock,refreshAll} = window.JohnnyStudio;
  let panel="factPane", previous=null, nextOffset=0;
  let listRev=0, resultRev=0, learnRev=0;
  const stamp = seconds=>new Date(seconds*1000).toLocaleString("zh-CN",{hour12:false});
  function activate(next) {
    panel=next;
    for (const button of many("[data-memory]")) {
      $(button.dataset.memory).hidden = panel !== button.dataset.memory;
      button.setAttribute("aria-pressed",String(panel===button.dataset.memory));
    }
    if (next==="factPane") shelf().catch(error);
    if (next==="learningPane") learn().catch(error);
  }
  function enter() { activate(panel); }
  for (const b of many("[data-memory]")) b.onclick=()=>activate(b.dataset.memory);
  function reset() {
    previous=null;
    $("factForm").reset();
    $("factWriter").open=false;
    $("factWriter").querySelector("summary").textContent="登记项目事实";
    $("factTitle").readOnly=false;
    $("saveFact").textContent="保存事实";
  }
  function edit(row) {
    if (($("factTitle").value || $("factText").value) && !confirm("放弃当前事实草稿，改为修订这项记录？")) return;
    reset();
    previous=row.version;
    $("factTitle").readOnly=true;
    $("factTitle").value=row.title;
    $("factText").value=row.text;
    $("factOrigin").value=row.source;
    $("factAliases").value=row.aliases.join("，");
    $("factExpiry").value=row.expires && !row.expired ? numberDate(new Date(row.expires*1000)) : "";
    $("factShare").checked=false;
    $("saveFact").textContent="保存新版本";
    $("factWriter").querySelector("summary").textContent="修订「"+row.title+"」· 请重新核对有效期和分享范围";
    $("factWriter").open=true;
    $("factText").focus();
  }
  function content(row, historical=false) {
    const box = el("div",undefined,"factRecord");
    const info = el("div",undefined,"storyMeta");
    const tag = historical ? "当时记录" : row.expired ? "已过期" : row.share ? "允许随相关任务带入" : "仅限本机";
    info.append(el("strong",row.title),el("span",tag,"accessLabel"));
    box.append(info,el("p",row.text));
    if (row.aliases.length) box.append(el("small","别名 · "+row.aliases.join("、")));
    box.append(el("small","来源 · "+row.source+" · "+stamp(row.recorded)));
    if (row.expires) box.append(el("small","有效期至 "+stamp(row.expires)));
    if (row.reason) box.append(el("small","命中 · "+row.reason));
    return box;
  }
  async function shelf() {
    const mine = ++listRev;
    const saved = await api("shelf",{offset:nextOffset});
    if (mine!==listRev) return;
    if (nextOffset && !saved.items.length) {
      nextOffset=Math.max(0,nextOffset-20);
      return shelf();
    }
    $("factCount").textContent="当前记录 · "+saved.total;
    const pages=$("factPages");
    pages.replaceChildren();
    if (nextOffset) pages.append(button("上一页",()=>{nextOffset-=20; return shelf();}));
    if (saved.total>nextOffset+20) pages.append(button("下一页",()=>{nextOffset+=20; return shelf();}));
    const list = $("factList");
    list.replaceChildren();
    if (!saved.items.length) list.append(empty("还没有登记事实。试试保存一次设备选型、基线版本或项目约定。"));
    for (const row of saved.items) {
      const item = content(row);
      const history = el("div",undefined,"recordHistory");
      history.hidden=true;
      const versions=button("查看历史",async()=>{
        if (!history.hidden) {
          history.hidden=true;
          versions.textContent="查看历史";
          return;
        }
        const data = await api("versions",{version:row.version});
        history.replaceChildren(...data.slice(1).map(r=>content(r,true)));
        if (data.length===1) history.append(empty("这条记录尚未修订过。"));
        history.hidden=false;
        versions.textContent="收起历史";
      });
      const remove = button("删除",async()=>{
        if (!confirm("删除「"+row.title+"」的全部版本和关联的检索样本？此操作无法撤销。")) return;
        await api("erase-fact",{version:row.version});
        if (previous===row.version) reset();
        await refreshAll();
        await shelf();
      });
      item.append(controls(button("修订",()=>edit(row)),versions,remove),history);
      list.append(item);
    }
  }
  $("cancelFact").onclick=reset;
  $("factForm").onsubmit=e=>{
    e.preventDefault();
    const form = ()=>({title:$("factTitle").value, text:$("factText").value, source:$("factOrigin").value,
      aliases:Insights.aliasList($("factAliases").value), share:$("factShare").checked, previous,
      expires:$("factExpiry").value ? JohnnyClock.parseLocal($("factExpiry").value).toISOString() : null});
    busy(e.submitter,async()=>{
      const body = form();
      await api("fact",body);
      nextOffset=0;
      if (JSON.stringify(body)===JSON.stringify(form())) reset();
      await refreshAll();
      await shelf();
      toast("已将带来源的事实保存在当前项目。");
    });
  };
  function preview(area, data) {
    const details = detailBlock("关联 "+data.facts.length+" 条事实 · "+data.episodes.length+" 条历史答复");
    for (const row of data.facts) details.append(content(row));
    for (const row of data.episodes) details.append(button(row.title+" · 核对历史答复",()=>show(row.job),"quietAction"));
    details.append(el("small","历史答复与项目用语只用于本地回查。是否随任务分享事实由你逐条选择。"));
    area.append(details);
  }
  function clearSearch() {
    ++resultRev;
    $("remembered").replaceChildren();
  }
  $("recallQuery").oninput=clearSearch;
  $("recallAt").oninput=clearSearch;
  $("memoryClear").onclick=()=>{
    $("recallForm").reset();
    clearSearch();
    $("recallQuery").focus();
  };
  $("recallForm").onsubmit=e=>{
    e.preventDefault();
    const mine = ++resultRev;
    busy(e.submitter,async()=>{
      const query = $("recallQuery").value;
      const at = $("recallAt").value ? JohnnyClock.parseLocal($("recallAt").value).toISOString() : null;
      const result = await api("recall",{query,at});
      if (mine!==resultRev) return;
      const area=$("remembered");
      area.replaceChildren(el("h2",(at ? "当时已知 · " : "匹配结果 · ") + stamp(result.at)));
      if (!result.facts.length && !result.episodes.length) area.append(empty("没有可回查的依据。可以换个说法或补充事实。"));
      for (const row of result.facts) area.append(content(row,result.historical));
      for (const row of result.episodes) {
        const box=el("div",undefined,"factRecord");
        box.append(el("b",row.title),el("p",row.excerpt),el("small",row.reason+" · "+stamp(row.recorded)));
        for (const ref of row.evidence) box.append(el("small",ref));
        box.append(button("查看当前任务",()=>show(row.job),"quietAction"));
        area.append(box);
      }
      if (!at && query.length<=120) area.append(button("标注这次要找的事实",()=>{
        $("teachQuery").value=query;
        activate("learningPane");
      },"quietAction"));
    });
  };
  async function learn() {
    const mine = ++learnRev;
    const lessons = await api("evolution",{});
    const records=[];
    let cursor=0;
    while (true) {
      const page=await api("shelf",{offset:cursor});
      if (mine!==learnRev) return;
      records.push(...page.items.filter(r=>!r.expired));
      cursor+=page.items.length;
      if (!page.items.length || cursor>=page.total) break;
    }
    const select=$("teachTarget"), saved=select.value;
    select.replaceChildren(new Option(records.length?"选择目标事实":"请先登记一条有效事实",""));
    for (const f of records) select.add(new Option(f.title,f.version));
    if (records.some(f=>f.version===saved)) select.value=saved;
    $("teachSave").disabled=!records.length;
    const samples=$("learnSamples"), rules=$("learnRules");
    const byId=new Map(lessons.samples.map(row=>[row.id,row.query]));
    $("sampleCount").textContent="查看和撤销 "+lessons.samples.length+" 次选择";
    samples.replaceChildren();
    rules.replaceChildren();
    if (!lessons.rules.length) rules.append(empty("还没有得到候选简称。重复同一句话不会增加证据。"));
    for (const r of lessons.rules) {
      const item=detailBlock(r.cue+" · "+Insights.learnState(r.state)+" · "+r.votes+" 次选择");
      item.append(el("p",r.state==="conflict" ? "同一称呼指向不同主题，已暂停联想。" : "关联事实 · "+r.title));
      for (const id of r.training) item.append(el("small","候选依据 · "+byId.get(id)));
      if (r.proof) item.append(el("small","后续检验 · "+byId.get(r.proof)));
      rules.append(item);
    }
    for (const row of lessons.samples) {
      const item = el("div",undefined,"shelfRow"), info = el("div");
      info.append(el("b",row.query),el("small",row.title+" · "+stamp(row.recorded)));
      item.append(info,button("撤回",async()=>{
        if (!confirm("撤回对「"+row.query+"」的选择？证据不足的联想将停用。")) return;
        await api("unlearn",{id:row.id});
        await refreshAll();
        await learn();
      }));
      samples.append(item);
    }
  }
  $("teachForm").onsubmit=e=>{
    e.preventDefault();
    const query=$("teachQuery").value, version=$("teachTarget").value;
    busy(e.submitter,async()=>{
      await api("teach",{query,version});
      if ($("teachQuery").value===query) $("teachQuery").value="";
      await refreshAll();
      await learn();
      toast("已记录选择。相同措辞只计一次。");
    });
  };
  function changed() {
    clearSearch();
    if (!$("memory").hidden) enter();
    else {
      listRev++;
      learnRev++;
      for (const id of ["factList","learnRules","learnSamples","teachTarget"]) $(id).replaceChildren();
    }
  }
  return {enter,activate,changed,preview};
})();
