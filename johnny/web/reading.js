"use strict";

// 仅在用户明确要求时保留当前文稿的副本。编辑使查询、片段和迟到的请求失效。
(() => {
  const blank = () => ({title:"", text:""});
  const tag = i => "ABC"[i];
  const samples = [
    {title:"桌面抓取 · 仿真实验（合成）",
     text:"1 Methods\nWe trained a visual policy on tabletop grasp demonstrations.\n\n2 Results\nIn simulation, the grasp success rate was 84% over 50 trials on seen objects. The baseline achieved 76%.\n\n3 Limitations\nA fixed camera and repeated objects restrict the evaluation."},
    {title:"遮挡条件 · 实机评估（合成）",
     text:"实验设置\n在另一组未见物体上，研究者对机械臂进行了离线日志复核。\n\n实验结果\n在相机部分遮挡时，抓取成功率为 65%（20 次实机试验）。未提供同条件下的基线。\n\n局限性\n相机延迟和遮挡程度未分别控制，无法分离两种影响。"}
  ];
  const questions = {
    read:["主要方法","成功率与基线","局限性"],
    compare:["数据集与划分","试次数与成功率","未见物体与泛化"],
    reproduce:["随机种子","训练集与测试集","检查点与评估指标"],
    robot:["仿真与实机","相机延迟","遮挡与失败","坐标系与时钟"]
  };
  let sources = [blank()], active = 0, mode = "read", revision = 0, importing = false;
  let result = null;
  const chosen = new Set();
  const occupied = () => sources.some(s => s.title || s.text);
  const status = (message="",problem=false) => {
    $("readStatus").textContent = message;
    $("readStatus").className = problem ? "error" : "";
  };

  function invalidate() {
    revision++;
    chosen.clear();
    result = null;
    status();
    $("readReport").hidden = $("readBasket").hidden = true;
    $("readColumns").replaceChildren();
    $("readSummary").textContent = "";
    $("readCautions").replaceChildren();
    $("clearReading").hidden = !occupied() && sources.length===1 && !$("paperQuestion").value;
  }

  function drawTabs() {
    $("paperTabs").replaceChildren(...sources.map((src,i) => {
      const label = tag(i)+" · "+(src.title.trim() || "文稿 "+(i+1));
      const tab = button(label, () => { active = i; edit(); });
      tab.setAttribute("aria-pressed",String(i===active));
      tab.title = label;
      return tab;
    }));
    $("addSource").hidden = sources.length>=3;
    $("removeSource").hidden = sources.length<2;
    const text = sources[active].text;
    $("paperCount").textContent = text ? text.split("\f").length + " 页 · " + Array.from(text).length.toLocaleString("zh-CN") + " 字符" : "";
  }

  function edit() {
    $("sourceBox").hidden = false;
    $("editSource").hidden = true;
    $("paperTitle").value = sources[active].title;
    $("paperText").value = sources[active].text;
    drawTabs();
  }

  function chooseMode(next) {
    mode = next;
    for (const control of many("[data-study]")) {
      control.setAttribute("aria-pressed",String(control.dataset.study===mode));
    }
    const options = questions[mode].map(q => button(q, () => {
      $("paperQuestion").value=q;
      invalidate();
      if (occupied()) $("readForm").requestSubmit();
      else $("paperText").focus();
    }));
    $("readPrompts").replaceChildren(...options);
    invalidate();
    if (mode==="compare" && sources.length<2) status("请添加第二篇文稿，或一次选择多份文件。");
  }

  function request() {
    return {
      sources:sources.map((s,i) => ({title:s.title.trim() || "文稿 "+(i+1),text:s.text})),
      mode, question:$("paperQuestion").value
    };
  }

  function basket() {
    const count = chosen.size;
    const papers = result.documents.filter(doc => doc.matches.some(m => chosen.has(m.id))).length;
    const valid = count>0 && (mode!=="compare" || papers>1);
    $("readBasket").classList.toggle("pinned",count>0);
    $("chosenCount").textContent = count===0 ? "勾选原文，最多 6 条" :
      !valid ? "对比请勾选至少两篇的原文" : "已选 " + count + " 条 · 来自 " + papers + " 篇";
    $("draftStudy").disabled = $("saveNote").disabled = !valid;
    for(const box of many("#readColumns input")) box.disabled = !box.checked && count>=6;
  }

  function quoteBlock(row,doc,index) {
    const box=el("article",undefined,"passage");
    const top=el("label");
    const flag=el("input");
    flag.type="checkbox";
    flag.setAttribute("aria-label","选取 "+doc.tag+" 第 "+row.page+" 页第 "+row.line+" 行");
    flag.onchange=() => {
      if (flag.checked) chosen.add(row.id);
      else chosen.delete(row.id);
      basket();
    };
    const locator = "第 "+row.page+" 页 · 第 "+row.line+" 行";
    const item=el("div");
    item.append(el("small",row.kind+"　"+locator),el("p",row.quote));
    if(row.missing_terms.length) {
      item.append(el("small","片段未直接提及　"+row.missing_terms.join("、"),"gaps"));
    }
    if(row.cues.length) {
      const cues=el("div",undefined,"observations");
      cues.append(...row.cues.map(v=>el("span",v)));
      item.append(cues);
    }
    top.append(flag,item);
    const around=el("details");
    around.append(el("summary",row.section ? "上下文 · "+row.section : "查看上下文"));
    around.ontoggle = () => {
      if (!around.open || around.childElementCount>1 || !box.isConnected) return;
      const pages = sources[index].text.replace(/\r\n?/g,"\n").split("\f");
      const page = pages[row.page-1] || "";
      const start = page.split("\n").slice(0,row.line-1).reduce((sum,s)=>sum+s.length+1,0);
      const pos = page.indexOf(row.quote,start);
      const context=el("p");
      if(pos<0) {
        context.textContent=page.split("\n").slice(Math.max(0,row.line-4),row.line+5).join("\n");
      } else {
        const after = pos+row.quote.length;
        context.append((pos>260 ? "…" : "") + page.slice(Math.max(0,pos-260),pos),
          el("mark",row.quote), page.slice(after,after+260) + (after+260<page.length?"…":""));
      }
      around.append(context);
    };
    box.append(top,around);
    return box;
  }

  function drawReport(report) {
    result=report;
    const columns=$("readColumns");
    const n=report.documents.reduce((total,d)=>total+d.matches.length,0);
    columns.dataset.count=report.documents.length;
    columns.replaceChildren(...report.documents.map((doc,i)=>{
      const area=el("div",undefined,"paperColumn");
      const title=el("h2");
      title.append(el("span",doc.tag),doc.title);
      area.append(title);
      if (doc.uncertain_pages.length) {
        area.append(el("p","第 "+doc.uncertain_pages.slice(0,12).join("、")+
          (doc.uncertain_pages.length>12?" 等":"")+" 页含失真字符（�）。请回原文核对公式与数值。","warning"));
      }
      if (doc.blank_pages.length) {
        area.append(el("p","第 "+doc.blank_pages.slice(0,12).join("、")+
          (doc.blank_pages.length>12?" 等":"")+" 页没有提取到文字。请检查扫描图及表格。","warning"));
      }
      for (const row of doc.matches) area.append(quoteBlock(row,doc,i));
      if (doc.gaps.length) area.append(el("p","尚待核对　"+doc.gaps.join("、"),"gaps"));
      return area;
    }));
    $("sourceBox").hidden = n>0;
    $("editSource").hidden = !n;
    $("readSummary").textContent = n ? "找到 "+n+" 条候选原文。"+report.guidance :
      "没有找到相关正文。可改用论文术语或留空检索，也可补充原文。";
    $("readCautions").replaceChildren(...report.cautions.map(text => el("p",text)));
    $("readReport").hidden=false;
    $("readBasket").hidden=!n;
    if(n) basket();
    status();
  }

  $("readForm").onsubmit = event => {
    event.preventDefault();
    if(importing) return;
    const missing = sources.findIndex(s=>!s.text.trim());
    if(missing>=0) {
      active=missing;
      edit();
      $("paperText").focus();
      return status("请在 "+tag(active)+" 中粘贴原文或选取文件。",true);
    }
    invalidate();
    const version = revision;
    status("正在本机查找原文…");
    api("reading",request()).then(report => {
      if(version!==revision) return;
      drawReport(report);
      if(!$("reading").hidden && innerWidth<=720 && report.documents.some(d=>d.matches.length)) {
        $("readForm").scrollIntoView({block:"start"});
      }
    }).catch(e=>{if(version===revision) status(e.message,true);});
  };

  async function readFile(file) {
    const title=file.name.replace(/\.[^.]+$/,"").slice(0,120);
    if (/^(?:credentials?|secrets?|passwords?|tokens?|oauth_creds|auth|\.env)$/i.test(title))
      throw new Error("请勿导入凭证或设置文件。");
    if (/\.pdf$/i.test(file.name)) {
      if (file.size>12*1024*1024) throw new Error("PDF 超过 12 MiB，请先拆分。");
      const upload = await fetch("/api/pdf",{method:"POST",headers:{"Content-Type":"application/pdf"},body:file});
      const doc = await upload.json();
      if (!upload.ok) throw new Error(doc.error || "读取 PDF 失败");
      return {title,text:doc.text};
    }
    if (!/\.(md|txt)$/i.test(file.name)) throw new Error("请选择 PDF、TXT 或 Markdown。");
    if(file.size>2400003) throw new Error("文稿过大，请按章节拆分。");
    let text;
    try { text = new TextDecoder("utf-8",{fatal:true}).decode(await file.arrayBuffer()); }
    catch { throw new Error("请先将文件保存成 UTF-8 编码。"); }
    if (!text.trim()) throw new Error("没有可读取的正文。");
    return {title,text};
  }

  async function importFiles(files) {
    if(importing || !files.length) return;
    const target = active;
    const replace = !sources[target].text.trim();
    if(sources.length+files.length-Number(replace)>3)
      return status("一次最多对照 3 篇，移除不需要的文稿后重试。",true);
    const original = revision;
    importing=true;
    $("chooseFile").disabled=true;
    try {
      const added=[];
      for(const file of files) {
        status("正在本机读取第 "+(added.length+1)+" 份文稿…");
        added.push(await readFile(file));
        if(revision!==original) return;
      }
      const next = sources.slice();
      if(replace) next.splice(target,1,...added);
      else next.push(...added);
      if(next.reduce((n,d)=>n+Array.from(d.text).length,0)>600000) throw new Error("文稿合计超过 60 万字符。");
      active=replace?target:sources.length;
      sources=next;
      invalidate();
      edit();
      status("已读取 "+added.length+" 份文稿。PDF 页码按文件顺序，行号按提取文字计算。");
    } catch(e) {
      if(revision===original) status(e.message+" 原文未改动。",true);
    } finally {
      importing=false;
      $("chooseFile").disabled=false;
    }
  }

  $("paperFiles").onchange = () => {
    const files=Array.from($("paperFiles").files);
    $("paperFiles").value="";
    importFiles(files);
  };
  $("chooseFile").onclick=()=>$("paperFiles").click();
  $("sourceBox").ondragover=e=>{
    if (e.dataTransfer.types.includes("Files")) { e.preventDefault(); $("sourceBox").classList.add("dragging"); }
  };
  $("sourceBox").ondragleave=()=>$("sourceBox").classList.remove("dragging");
  $("sourceBox").ondrop=e=>{
    if (!e.dataTransfer.files.length) return;
    e.preventDefault();
    $("sourceBox").classList.remove("dragging");
    importFiles(Array.from(e.dataTransfer.files));
  };
  $("paperText").oninput=$("paperTitle").oninput=()=>{
    sources[active]={title:$("paperTitle").value,text:$("paperText").value};
    invalidate();
    drawTabs();
  };
  $("paperQuestion").oninput=invalidate;
  for(const btn of many("[data-study]")) btn.onclick=()=>chooseMode(btn.dataset.study);
  $("addSource").onclick=()=>{
    if(sources.length>=3) return;
    sources.push(blank());
    active=sources.length-1;
    invalidate();
    edit();
    $("paperText").focus();
  };
  $("removeSource").onclick=()=>{
    if(sources.length<2 || (sources[active].text && !confirm("移除此文稿和当前选取的证据？"))) return;
    sources.splice(active,1);
    active=Math.min(sources.length-1,active);
    invalidate();
    edit();
  };
  $("editSource").onclick=edit;
  $("openReading").onclick=()=>{ view("reading"); if(!occupied()) $("paperText").focus(); };
  $("exampleReading").onclick=()=>{
    if(occupied() && !confirm("示例将替换页面内未保存的文稿和选择，继续？")) return;
    sources=samples.map(d=>({...d}));
    active=0;
    $("paperQuestion").value="成功率和基线可比吗？";
    edit();
    chooseMode("compare");
    $("readForm").requestSubmit();
  };
  $("clearReading").onclick=()=>{
    if(occupied() && !confirm("清空研读页的原文、问题和所选片段？已另存的任务不会改变。")) return;
    sources=[blank()];
    active=0;
    $("paperQuestion").value="";
    edit();
    chooseMode("read");
  };

  for(const control of [$("draftStudy"),$("saveNote")]) {
    control.onclick=async ()=>{
      const snapshot = Array.from(chosen);
      const version=revision;
      control.disabled=true;
      try {
        const res=await api("reading-draft",{...request(),selected:snapshot});
        if(version!==revision || snapshot.join()!==Array.from(chosen).join() || $("reading").hidden) return;
        if(control===$("saveNote")) {
          downloadText("Johnny-reading.md",res.markdown);
        } else {
          offerDraft(res.goal,"仅带入选中原文。请检查内容，尚未保存或发送。");
        }
      }catch (e){ if(version===revision) error(e); }
      finally { if(result) basket(); }
    };
  }
  $("keepPaper").onclick = () => busy($("keepPaper"), async () => {
    if (importing) return toast("正在解析，请稍后再保存。");
    const source = {...sources[active]};
    if (!source.title.trim() || !source.text.trim()) return toast("请先选取文稿，或填写标题和正文。");
    if (!confirm("将「"+source.title+"」的文字存入当前项目的本机资料库，并用于主动检查？可随时移除。")) return;
    await api("keep", source);
    await refresh();
    toast("已留存当前文稿，可在「主动研究」的资料库移除。");
  });
  edit();
  chooseMode("read");
})();
