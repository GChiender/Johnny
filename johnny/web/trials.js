"use strict";
window.JohnnyTrials = (() => {
  const {controls,empty,detailBlock,refreshAll,tone,saveText} = window.JohnnyStudio;
  const {number,delta,status,formula} = Insights;
  let currentId = "", version = "", offset = 0, revision = 0, intent = 0, reading = 0;
  const preview = $("pairPreview"), area = $("studyReport"), input = $("pairData");

  function metrics(name, stats) {
    const row = el("div",undefined,"comparison");
    row.append(el("b",name));
    if (!stats.blocks) {
      row.append(el("span","尚无可用分组"));
      return row;
    }
    const info = el("div",undefined,"metricLine");
    for (const [label,value] of [["对照",number(stats.baseline)],["按方案",number(stats.value)],["改善量",delta(stats.gain)]]) {
      const cell = el("span");
      cell.append(el("small",label),el("strong",value));
      info.append(cell);
    }
    row.append(info,el("small","共 "+stats.blocks+" 组 · 命中 "+stats.affected+" 组 · 单组单条件最低改善 "+delta(stats.worst)));
    if (stats.unseen) row.append(el("small",stats.unseen+" 行条件组合未在探索组中出现，保留对照。"));
    if (Insights.reviewNote(stats)) row.append(el("small",Insights.reviewNote(stats)));
    for (const [label,list] of [["超过退化限制",stats.loss_blocks],["触发禁止项",stats.blocked]]) {
      if (list.length) row.append(el("p",label+" · "+list.slice(0,8).join("、")+(list.length>8?" 等 "+list.length+" 组":""),"warning"));
    }
    return row;
  }
  function render(report,temporary) {
    const box = el("article",undefined,"finding "+tone(report.status));
    const header = el("div",undefined,"storyMeta");
    header.append(el("b",status(report.status)),el("span",temporary?"试算 · 未保存":"已保存 · 仅离线"));
    const search = report.search;
    box.append(header,el("h3",report.title),el("p",report.question,"answerText"));
    if (report.candidate) {
      box.append(el("p",(report.solution?"通过复核的方案":"仅供核查的原假设")+" · "+formula(report.candidate),"nextStep"));
    }
    const how = report.direction==="max" ? "越高越好" : "越低越好";
    box.append(el("small",report.metric+" · "+how+" · 最小改善 "+number(report.min_gain)+" · 退化上限 "+number(report.max_loss)));
    if (report.batch) box.append(metrics("追加的留出组", report.batch));
    if (report.validation) box.append(metrics("全部留出组",report.validation));
    box.append(el("p",report.next,"answerText"));
    const why = detailBlock("查看探索过程与对照");
    why.append(el("p","只用探索组比较 "+search.tested+" 个假设，"+search.eligible+" 个达到筛选标准。先固定一个假设，再查看留出组。","caption"));
    if (search.best) why.append(metrics("选中的假设 · 探索组",search.best));
    if (search.global) why.append(metrics("若全部改用「"+search.global.choose+"」 · 探索组",search.global));
    why.append(el("small","探索记录指纹 · "+report.training_id));
    box.append(why);
    box.append(button("下载复核结果",()=>saveText(JSON.stringify(report,null,2),"Johnny-离线复核.json"),"quietAction"));
    return box;
  }
  function replay(item) {
    const block = detailBlock("在已观察的条件下离线复演");
    block.append(el("small","仅复演探索组和留出组都已覆盖的条件组合，其他情况保留对照。"));
    const form = el("form",undefined,"writeForm"), choice = new Map(), result = el("output");
    for (const [name,values] of Object.entries(item.factors)) {
      const label = el("label",name), select = el("select");
      for (const value of values) select.add(new Option(value,value));
      choice.set(name,select);
      select.onchange=()=>{ result.textContent=""; };
      label.append(select);
      form.append(label);
    }
    const run = el("button","查看选择","ghost");
    form.append(controls(run),result);
    form.onsubmit = event=>{
      event.preventDefault();
      const factors = Object.fromEntries([...choice].map(([k,v])=>[k,v.value]));
      busy(run,async()=>{
        const answer = await api("replay",{id:item.id,version:item.version,factors});
        if ([...choice].every(([k,v])=>factors[k]===v.value)) {
          result.textContent = (answer.covered?"原方案会选":"这组条件未同时覆盖，保留对照")+
            "「"+answer.option+"」。仅展示判断，没有执行操作。";
        }
      });
    };
    block.append(form);
    return block;
  }
  function extend(item) {
    const block = detailBlock("追加新留出组");
    const field=el("textarea");
    field.rows=5; field.spellcheck=false;
    field.placeholder='[{"stage":"test","block":"新组名","factors":{…},"scores":{…}}]';
    const label=el("label","只粘贴新的观测行数组。每行都要有原条件列和原评分列，组名不能与历史重复。");
    label.append(field);
    const add=button("提交新组复核",async()=>{
      const pending=await api("extend-text",{id:item.id,version:item.version,text:field.value});
      await showPending(pending);
    },"primary");
    const form=el("div",undefined,"writeForm");
    form.append(label,controls(add));
    block.append(form);
    return block;
  }
  async function open(id,focus=true) {
    const ticket=++intent;
    currentId=id;
    const item=await api("study",{id});
    if (ticket!==intent) return;
    version=item.version;
    const content=item.report ? render(item.report,false) : empty("「"+item.title+"」正在等待检查。服务暂停时，恢复后再处理。");
    if (state?.demo?.study===item.id && state.demo.version===item.version && item.status==="supported") {
      const example=el("div",undefined,"demoTry");
      example.append(el("b","平均分提高了，新的一组却退步了。"),
        el("p","加入低照度反例。原流程 72 分，双次核对 54 分。观察 Johnny 是否会撤回建议。","caption"),
        button("加入合成反例",async()=>{
          const next=await api("extend-text",{id:item.id,version:item.version,text:JSON.stringify(state.demo.counterexample)});
          await showPending(next);
        },"primary"));
      content.append(example);
    }
    if (item.status==="supported") content.append(replay(item));
    if (["supported","unconfirmed"].includes(item.status)) content.append(extend(item));
    if (item.history.length) {
      const history=detailBlock("历次复核 · "+item.history.length);
      for (const point of item.history.slice().reverse()) {
        history.append(el("p",[dateLabel(point.at),status(point.status),"改善 "+delta(point.gain),"退化超限 "+point.rejected+" 组"].join(" · "),"caption"));
      }
      content.append(history);
    }
    content.append(button("移除这项研究",async()=>{
      if (!confirm("删除「"+item.title+"」的本机观测和复核历史？")) return;
      await api("remove-study",{id:item.id,version:item.version});
      clear();
      await refreshAll();
      await list();
    },"quietAction danger"));
    area.replaceChildren(content);
    if (focus) {
      area.tabIndex=-1;
      area.focus({preventScroll:true});
      area.scrollIntoView({block:"start"});
    }
  }
  function clear() {
    ++intent;
    currentId=version="";
    area.replaceChildren();
  }
  async function list() {
    const ticket=++revision, data=await api("studies",{offset});
    if (ticket!==revision) return;
    if (offset && offset>=data.total) {
      offset=Math.max(0,offset-20);
      return list();
    }
    const rows=$("studyList"),pages=$("studyPages");
    pages.replaceChildren();
    for (const [name,step] of [["上一页",-20],["下一页",20]]) {
      if (offset+step>=0 && offset+step<data.total) pages.append(button(name,()=>{clear();offset+=step;return list();}));
    }
    rows.replaceChildren();
    if (!data.total) rows.append(empty("没有保存的研究。你可以先用合成数据试算。"));
    for (const study of data.items) {
      const row=el("div",undefined,"shelfRow"), meta=el("div");
      meta.append(el("b",study.title),el("small",status(study.status)+" · "+dateLabel(study.updated)));
      row.append(meta,button("查看",()=>open(study.id),"ghost"));
      rows.append(row);
    }
    if (!currentId) return;
    const known=data.items.find(x=>x.id===currentId);
    if (!known) clear();
    else if (known.version!==version) await open(currentId,false);
  }
  async function showPending(item) {
    offset=0; clear();
    await refreshAll();
    await list();
    await open(item.id);
  }
  const invalidate=()=>{ ++reading; preview.replaceChildren(); };
  input.oninput=invalidate;
  $("loadPair").onclick=()=>busy($("loadPair"),async()=>{
    if (input.value && !confirm("用合成示例替换输入框里的内容？")) return;
    invalidate();
    const ticket=reading;
    const sample=await api("observation-sample",{});
    if (reading!==ticket) return;
    $("trialEditor").open=true;
    $("pairFile").value="";
    input.value=JSON.stringify(sample,null,2);
    input.focus();
  });
  $("pairFile").onchange=async event=>{
    const file=event.target.files[0];
    if (!file) return;
    invalidate();
    const ticket=reading;
    try {
      if (file.size>3145728) throw new Error("文件超过 3 MiB，请分组核对。");
      const data=await file.text();
      if (ticket===reading) input.value=data;
    } catch (e) {error(e);}
    finally {event.target.value="";}
  };
  $("tryPair").onclick=()=>busy($("tryPair"),async()=>{
    invalidate();
    const ticket=reading;
    const report=await api("probe-text",{text:input.value});
    if (ticket!==reading) return;
    preview.replaceChildren(render(report,true));
    preview.scrollIntoView({block:"start"});
  });
  $("submitPair").onclick=()=>busy($("submitPair"),async()=>{
    const ticket=reading;
    const entry=await api("observe-text",{text:input.value});
    if (ticket===reading) {
      invalidate();
      input.value="";
      $("trialEditor").open=false;
    }
    await showPending(entry);
  });
  return {open,enter:()=>list().catch(error)};
})();
