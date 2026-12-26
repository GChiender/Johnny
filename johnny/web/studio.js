"use strict";
window.JohnnyStudio = (() => {
  let pane = "findingsPane", stamp = "", pulse, requestId = 0, docRevision = 0;
  let queryId = 0, editing = null, selected = null;
  const groupNames = {
    metric:"指标核算",question:"资料里的疑问",answer:"旧任务有线索",repair:"补查出处",duplicate:"重复任务",
    follow:"持续关注",caveat:"对照局限",expiry:"时效提醒",study:"实验复核",pattern:"反复出现的问题"
  };
  const tone = status => ["blocked","revoked","refuted","conflict","breach","expired"].includes(status) ?
    "warn" : ["met","supported","fact","equivalent"].includes(status) ? "good" : "";
  const controls = (...items) => {
    const area = el("div",undefined,"rowControls");
    area.append(...items);
    return area;
  };
  function empty(text) {
    return el("p", text, "quietBox");
  }
  function detailBlock(title) {
    const box = el("details",undefined,"evidence");
    box.append(el("summary",title));
    return box;
  }
  function saveText(text, name) {
    const a = el("a");
    a.href = URL.createObjectURL(new Blob([text],{type:"text/plain;charset=utf-8"}));
    a.download = name;
    a.click();
    setTimeout(()=>URL.revokeObjectURL(a.href),1500);
  }
  function gotoPane(name) {
    pane = name;
    if ($("studio").hidden) view("studio");
    else renderPane();
  }
  function renderPane() {
    for (const nav of many("[data-pane]")) {
      $(nav.dataset.pane).hidden = nav.dataset.pane !== pane;
      nav.setAttribute("aria-pressed",String(nav.dataset.pane===pane));
    }
    if (pane==="sourcePane") library().catch(error);
    if (pane==="trialPane") window.JohnnyTrials?.enter();
    if (pane==="findingsPane" && pulse) renderFeed();
  }
  function enter(name) {
    if (name==="studio") {
      renderPane();
      if (!pulse) update().catch(error);
    }
    if (name==="memory") window.JohnnyFacts?.enter();
  }
  async function refreshAll() {
    await refresh();
    await update();
  }
  async function update() {
    const mine = ++requestId;
    const data = await api("pulse",{hidden:$("hiddenFindings").checked});
    if (mine !== requestId) return;
    pulse = data;
    $("pulseState").textContent = Insights.progress(data) +
      (data.scanned && !data.dirty ? " · 上次核对 "+dateLabel(data.scanned) : "");
    $("pulseLamp").className = data.error ? "issue" : data.paused ? "paused" : "";
    $("togglePulse").textContent = data.paused ? "恢复检查" : "暂停";
    $("pulseNow").disabled = data.paused;
    $("newFindings").textContent = String(data.unread);
    $("newFindings").hidden = !data.unread || data.paused;
    const home = $("highlight"), lead = Insights.spotlight(data);
    home.hidden = !lead;
    home.replaceChildren();
    if (lead) {
      const open = button("",()=>{
        selected = lead.version;
        gotoPane("findingsPane");
        document.querySelector("#findingList article")?.focus();
      },"focusCard "+tone(lead.status));
      const label = el("span",groupNames[lead.category]+" · "+Insights.status(lead.status));
      open.append(label,el("strong",lead.question),el("span",lead.summary),el("b","查看发现 →"));
      home.append(open);
    }
    if (!$("studio").hidden && pane==="findingsPane") renderFeed();
  }
  function sync(summary) {
    const next = JSON.stringify(summary);
    if (next===stamp) return;
    const old = stamp;
    stamp = next;
    if (old && (JSON.parse(old).inputs!==summary.inputs || summary.dirty)) {
      queryId++;
      $("investigation").replaceChildren();
      window.JohnnyFacts?.changed(summary);
    }
    update().catch(e=>{stamp="";error(e);});
    if (!$("studio").hidden && pane==="trialPane") window.JohnnyTrials?.enter();
    if (!$("studio").hidden && pane==="sourcePane") library().catch(error);
  }
  function citation(ev) {
    const box = el("div",undefined,"citeRow");
    box.append(el("b",Insights.locationOf(ev)),el("p",ev.quote));
    for (const ref of ev.evidence || []) box.append(el("small",ref));
    if (ev.recorded) box.append(el("small","记录于 "+dateLabel(ev.recorded)));
    if (ev.expires) box.append(el("small","有效期至 "+dateLabel(ev.expires)));
    if (ev.job) box.append(button("回到原任务",()=>show(ev.job),"quietAction"));
    return box;
  }
  function card(data,expanded=false) {
    const panel = el("article",undefined,"finding "+tone(data.status));
    panel.tabIndex = -1;
    const head = el("div",undefined,"storyMeta");
    head.append(el("b",Insights.status(data.status)));
    head.append(el("span",groupNames[data.category]||"查证结果"));
    if (data.changed) head.append(el("time",dateLabel(data.changed)));
    panel.append(head,el("h3",data.question),el("p",data.summary,"answerText"));
    if (data.prior && data.prior!==data.status) {
      panel.append(el("small","上次为「"+Insights.status(data.prior)+"」，新资料改变了判断。"));
    }
    if (data.job) panel.append(button("核对原任务",()=>show(data.job),"quietAction"));
    if (data.study) panel.append(button("查看方案与反例",()=>{
      gotoPane("trialPane");
      return window.JohnnyTrials.open(data.study);
    },"quietAction"));
    const refs = data.evidence;
    const source = detailBlock(refs.length ? "查看 "+refs.length+" 条依据与下一步" : "为什么提醒我");
    source.dataset.key = data.version || "";
    source.open = expanded;
    if (data.reason) source.append(el("p",data.reason+(data.adjustment ? "。根据最近反馈调整排序 "+Insights.delta(data.adjustment) : "")+"。","caption"));
    if (data.origin) source.append(citation(data.origin));
    for (const item of refs) source.append(citation(item));
    if (data.omitted || data.truncated) source.append(el("small","仅展示部分证据，请回原文复查。"));
    source.append(el("p",data.next,"nextStep"));
    const links = controls(button("下载记录",()=>saveText(Insights.brief(data),"Johnny-发现.txt"),"quietAction"));
    if (data.version && !data.can_draft) links.append(el("small","含本机专用或未完整展示的材料，仅供本机查阅。"));
    if (data.version && data.can_draft) links.append(button("起草后续任务",async()=>{
      const result = await api("finding-task",{version:data.version});
      offerDraft(result.goal,"只生成了本机草稿。请检查引用材料，再决定是否交给模型。");
    },"quietAction"));
    source.append(links);
    panel.append(source);
    if (data.version) {
      const act = target=>async()=>{
        await api("react",{version:data.version,action:target});
        await refreshAll();
      };
      const bar = controls();
      bar.classList.add("feedbackBar");
      if (data.reaction) {
        bar.append(el("small",({read:"已读",useful:"已标为有用",mute:"已隐藏"})[data.reaction]),
          button("撤销",act("reset")));
      } else bar.append(button("有帮助",act("useful")),button("已读",act("read")),button("隐藏",act("mute")));
      panel.append(bar);
    }
    return panel;
  }
  function renderFeed() {
    const list = $("findingList");
    const retain = new Set(many("#findingList details[open]").map(x=>x.dataset.key));
    if (selected) retain.add(selected);
    selected = null;
    $("findingsCount").textContent = pulse.unread ? "有 "+pulse.unread+" 条新发现" : "项目动态";
    const partial = pulse.truncated || pulse.remaining;
    $("partialResults").hidden = !partial;
    $("partialResults").textContent = partial ? "已达到本轮显示上限，部分资料未列出。可在资料库定向查证。" : "";
    list.replaceChildren(...pulse.items.map(row=>card(row,retain.has(row.version))));
    if (!pulse.items.length) {
      const state = pulse.paused ? "已暂停。恢复后会检查这段时间的变化。" :
        pulse.dirty ? "正在核对最新资料，旧发现已收起。" :
        "还没有需要提醒你的变化。可以先加入组会纪要、试验报告，或尝试一份合成观测。";
      list.append(empty(state),controls(button("加入资料",()=>gotoPane("sourcePane"),"ghost"),
        button("看实验示例",()=>{gotoPane("trialPane");$("loadPair").click();},"quietAction")));
    }
    const watches = $("watchList");
    watches.replaceChildren();
    for (const interest of pulse.interests) {
      const row = el("div",undefined,"watchRow");
      row.append(el("p",interest.query),button("停止关注", async()=>{
        if (!confirm("停止关注「"+interest.query+"」？不会删除原始资料。")) return;
        await api("unfollow",{id:interest.id});
        await refreshAll();
      },"quietAction"));
      watches.append(row);
    }
  }
  $("hiddenFindings").onchange = ()=>update().catch(error);
  $("togglePulse").onclick = ()=>busy($("togglePulse"),async()=>{
    if (!pulse) return;
    await api("pulse-control",{paused:!pulse.paused,epoch:pulse.epoch});
    await refreshAll();
  });
  $("pulseNow").onclick = ()=>busy($("pulseNow"),async()=>{
    const info = await api("think",{});
    await refreshAll();
    toast(info.scanned || info.processed ? "已核对本轮变化。" : "目前没有新的变化。");
  });
  $("watchForm").onsubmit = e=>{
    e.preventDefault();
    const query = $("watchInput").value;
    busy(e.submitter,async()=>{
      await api("follow",{query});
      if ($("watchInput").value===query) $("watchInput").value="";
      await refreshAll();
      toast("已加入持续关注。");
    });
  };
  for (const button of many("[data-pane]")) button.onclick = ()=>gotoPane(button.dataset.pane);
  $("goReader").onclick = ()=>view("reading");
  $("askLibrary").oninput = ()=>{queryId++;$("investigation").replaceChildren();};
  $("investigateForm").onsubmit = e=>{
    e.preventDefault();
    const mine = ++queryId;
    const query = $("askLibrary").value;
    busy(e.submitter,async()=>{
      const result = await api("investigate",{query});
      if (mine===queryId) $("investigation").replaceChildren(card(result,true));
    });
  };
  function resetEditor() {
    $("sourceForm").reset();
    $("sourceWriter").open=false;
    $("sourceTitle").readOnly=false;
    $("sourceWriter").querySelector("summary").textContent="加入一段文字";
    editing=null;
  }
  $("sourceCancel").onclick=resetEditor;
  $("sourceForm").onsubmit = e=>{
    e.preventDefault();
    const title = $("sourceTitle").value, text = $("sourceContent").value, previous = editing;
    busy(e.submitter,async()=>{
      if (previous && !confirm("用新内容替换「"+title+"」的本地副本？旧稿会移除。")) return;
      await api("keep",{title,text,previous});
      if (text===$("sourceContent").value && title===$("sourceTitle").value && editing===previous) resetEditor();
      await refreshAll();
      await library();
      toast("已保存在当前项目，主动检查将跟进变化。");
    });
  };
  async function library() {
    const mine=++docRevision;
    const store=await api("library",{});
    if (mine!==docRevision) return;
    $("docCount").textContent = "已留存 "+store.items.length+" 份资料";
    const list = $("storedDocs");
    list.replaceChildren();
    if (!store.items.length) list.append(empty("还没有留存资料。可以加入文字，或从「论文研读」选择一份文稿。"));
    for (const item of store.items) {
      const box=el("div",undefined,"shelfRow"), info=el("div");
      info.append(el("b",item.title),el("small",item.pages+" 页 · "+item.chars.toLocaleString("zh-CN")+" 字符 · "+dateLabel(item.updated)));
      const edit = button("替换",()=>{
        if ($("sourceContent").value && !confirm("放弃未保存的正文？")) return;
        resetEditor();
        editing = item.version;
        $("sourceTitle").value = item.title;
        $("sourceTitle").readOnly = true;
        $("sourceWriter").open = true;
        $("sourceWriter").querySelector("summary").textContent="替换「"+item.title+"」的全文";
        $("sourceContent").focus();
      });
      const remove = button("移除",async()=>{
        if (!confirm("从本项目移除「"+item.title+"」的文字和相关发现？原文件不会被删除。")) return;
        await api("remove-source",{version:item.version});
        if (editing===item.version) resetEditor();
        await refreshAll();
        await library();
      });
      box.append(info,controls(edit,remove));
      list.append(box);
    }
  }
  if (state?.pulse) sync(state.pulse);
  return {enter,sync,gotoPane,refreshAll,empty,controls,detailBlock,citation,saveText,tone};
})();
