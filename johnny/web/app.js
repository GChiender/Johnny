"use strict";
const $ = id => document.getElementById(id);
const many = selector => [...document.querySelectorAll(selector)];
const detail = $("detail");
const labels = {
  ready:"待处理", running:"处理中", waiting:"等你决定", paused:"已暂停",
  done:"已完成", failed:"处理失败", unknown:"待核实", cancelled:"已取消",
  created:"已保存", started:"已交给 Codex", reply:"你的补充", manual:"手动完成",
  cancel:"取消任务", pause:"暂停", resume:"恢复", complete:"标记完成", run:"交给 Codex"
};
let state, filter = "open", current, timer, toastTimer, previewVersion = 0;
let key = crypto.randomUUID(), lastState, lastAttention;
const stamps = new Intl.DateTimeFormat("zh-CN", {month:"short", day:"numeric", hour:"2-digit", minute:"2-digit", hour12:false});
const dateLabel = stamp => stamps.format(new Date(stamp * 1000));
const late = job => job.status === "ready" && job.due !== null && job.due * 1000 <= Date.now();
const closed = job => ["done","cancelled"].includes(job.status);
const attention = job => late(job) || ["failed","unknown","waiting"].includes(job.status);
const rank = job => late(job) ? 0 : attention(job) ? 1 : job.status === "running" ? 2 : job.status === "paused" ? 4 : 3;
const numberDate = d => new Date(d.getTime() - d.getTimezoneOffset() * 60000).toISOString().slice(0,16);

function el(tag, text, cls) {
  const node = document.createElement(tag);
  if (text !== undefined) node.textContent = text;
  if (cls) node.className = cls;
  return node;
}
function button(label, fn, cls) {
  const b = el("button", label, cls);
  b.type = "button";
  b.onclick = () => busy(b, fn);
  return b;
}
function toast(msg) {
  clearTimeout(toastTimer);
  $("toast").textContent = msg;
  $("toast").hidden = false;
  toastTimer = setTimeout(() => $("toast").hidden = true, 4600);
}
function error(e) {
  if (detail.open) $("dialogError").textContent = e.message;
  else toast(e.message);
}
async function busy(b, fn) {
  if (b.disabled) return;
  b.disabled = true;
  try { await fn(); }
  catch (e) { error(e); }
  finally { b.disabled = false; }
}
async function api(name, data) {
  const options = data === undefined ? {} : {
    method:"POST", headers:{"Content-Type":"application/json"}, body:JSON.stringify(data)
  };
  let res;
  try { res = await fetch("/api/" + name, options); }
  catch { throw new Error("连接中断，先核对任务记录，再决定是否重试。"); }
  const body = await res.json();
  if (!res.ok) throw new Error(body.error || "请求失败");
  return body;
}
function view(name) {
  for (const panel of many("section")) panel.hidden = panel.id !== name;
  for (const nav of many("[data-view]")) {
    if (nav.dataset.view === name) nav.setAttribute("aria-current","page");
    else nav.removeAttribute("aria-current");
  }
  if (name === "home") $("goal").focus();
  if (name === "skills") $("query").focus();
  if (name === "lab" && !$("labinput").value && state) loadLab().catch(error);
  window.scrollTo(0,0);
}
function flag(job) {
  return el("span", late(job) ? "已到期" : labels[job.status], "flag " + (late(job) ? "late" : job.status));
}
function jobRow(j,reason) {
  const b = button("", () => show(j.id), "job");
  const box = el("div");
  const summary = j.question || (j.due !== null ? dateLabel(j.due) + " 截止" : dateLabel(j.updated) + " 更新");
  box.append(el("strong", j.goal), el("small", summary));
  b.append(box, typeof reason === "string" ? el("span",reason,"flag") : flag(j));
  return b;
}
function renderJobs() {
  const all = state.jobs;
  const active = all.filter(j => !closed(j)).sort((a,b) =>
    rank(a)-rank(b) || (a.due ?? Infinity) - (b.due ?? Infinity));
  $("count").textContent = active.length || "";
  $("focus").hidden = active.length === 0;
  $("priority").replaceChildren(...active.slice(0,4).map(jobRow));
  $("recent").replaceChildren(...all.slice(0,6).map(j => button(j.goal, () => show(j.id))));
  document.querySelector(".rail").hidden = !all.length;
  const visible = filter === "closed" ? all.filter(closed) : filter === "attention" ? active.filter(attention) : active;
  const empty = filter === "attention" ? "目前没有需要你决定或核实的事。" :
    filter === "closed" ? "还没有结束的任务。" : "没有进行中的任务。可以先记下一个想法。";
  $("jobs").replaceChildren(...(visible.length ? visible.map(jobRow) : [el("p", empty, "empty")]));
}
function renderLibrary() {
  const items = [];
  const q = $("query").value.trim().toLowerCase();
  for (const [id, info] of Object.entries(state.skills)) {
    if (![id, info.title, info.step].join(" ").toLowerCase().includes(q)) continue;
    const core = ["johnny-assistant", "johnny-self-improving"].includes(id);
    const row = core ? el("div", "", "skill") : button("", async () => {
      const tag = "$" + id;
      if (!$("goal").value.includes(tag)) $("goal").value = tag + " " + $("goal").value;
      view("home");
      $("goal").dispatchEvent(new Event("input"));
    }, "skill");
    const box = el("div");
    box.append(el("strong",info.title), el("code", "$" + id), el("small",info.step));
    if (state.tools.includes(id.slice(7))) box.append(el("small","含离线工具，可在实验室试算"));
    row.append(box, el("span",core ? "随任务加载" : "使用"));
    items.push(row);
  }
  $("library").replaceChildren(...(items.length ? items : [el("p","没有匹配项，请换个词。","empty")]));
}
function renderLessons() {
  const rows = state.lessons.map(l => {
    const row = el("div", "", "record");
    const text = el("div");
    text.append(el("strong",l.text), el("small",l.kind === "preference" ? "你的偏好 · " + l.topic :
      "自评记录 · " + l.count + " 个任务 · " + (l.active ? "已启用" : "待观察")));
    row.append(text, button("撤销", async () => {
      if (!confirm("撤销这条记录？任务时间线将保留。")) return;
      await api("forget", {id:l.id});
      await refresh();
      toast("已撤销这条记录。");
    }));
    return row;
  });
  $("lessons").replaceChildren(...(rows.length ? rows : [el("p","还没有保存偏好。","empty")]));
}

function tick() {
  const now = new Date(), hour = now.getHours();
  const greeting = hour < 6 ? "夜深了" : hour < 12 ? "早上好" : hour < 18 ? "下午好" : "晚上好";
  $("date").textContent = now.toLocaleDateString("zh-CN",{month:"long",day:"numeric",weekday:"long"});
  $("greeting").textContent = greeting + "，想做点什么？";
  if (!state) return;
  const alerts = state.jobs.filter(attention);
  const ids = alerts.map(j => j.id).join();
  if (lastAttention !== ids) {
    if (lastAttention !== undefined && alerts.some(j => late(j) && !lastAttention.includes(j.id))) {
      toast("有任务到期，打开「任务」查看。");
    }
    lastAttention = ids;
    renderJobs();
  }
  document.title = (alerts.length ? "(" + alerts.length + ") " : "") + "Johnny · " + state.project;
}
let revision = 0;
async function refresh() {
  const mine = ++revision;
  try {
    const next = await api("state");
    if (mine !== revision) return;
    $("offline").hidden = true;
    const snapshot = JSON.stringify(next);
    if (snapshot !== lastState) {
      const before = current && state?.jobs.find(j => j.id === current);
      state = next;
      lastState = snapshot;
      $("project").textContent = state.project;
      $("mode").textContent = state.codex ? "本机 · 可调用 Codex" : "本机整理模式";
      $("ask").hidden = !state.codex;
      $("save").classList.toggle("primary", !state.codex);
      $("helper").textContent = state.codex ? "保存只留在本机。交给 Codex 会发送任务和相关上下文，使用订阅额度。" :
        "仅在本机保存。开启页面时可查看到期提醒。";
      renderJobs();
      renderLessons();
      renderLibrary();
      if (!$("labtool").options.length && state.tools.length) {
        for (const tool of state.tools) {
          $("labtool").add(new Option(state.skills["johnny-"+tool].title, tool));
        }
        $("labtool").value = "agent-eval";
        if (!$("lab").hidden) loadLab().catch(error);
      }
      if (detail.open && before?.updated !== state.jobs.find(j => j.id === current)?.updated) await show(current);
    }
    tick();
  } catch (e) {
    $("offline").hidden = false;
    $("mode").textContent = "连接中断";
    lastState = null;
  }
}
function setTime(show) {
  $("schedule").hidden = !show;
  $("time").setAttribute("aria-expanded",String(show));
  $("time").lastChild.textContent = $("due").value && !show ?
    dateLabel(new Date($("due").value).getTime()/1000) : "截止时间";
}
async function preview(version) {
  const goal = $("goal").value.trim();
  if (!goal || !state) return;
  const result = await api("plan", {goal});
  if (version !== previewVersion) return;
  const area = $("preview");
  area.replaceChildren();
  if (result.focus) {
    const chosen = result.focus.jobs.map(({id,reason}) => [state.jobs.find(j => j.id === id),reason])
      .filter(([job]) => job && ["ready","waiting","unknown","failed"].includes(job.status));
    const title = result.focus.mode === "today" ? "按紧急程度排列，点开即可处理。" : "按上次更新排列，选择一项继续。";
    area.append(el("p",chosen.length ? title : "当前没有可接续的待办。"));
    for (const [item,reason] of chosen) area.append(jobRow(item,reason));
    if (chosen.length && state.codex) {
      area.append(el("p","任务卡只在这里显示。如需 Codex 参考，可先把标题放进草稿。"));
      area.append(button("把这些标题放进草稿", () => {
        const rows = chosen.map(([item,reason],i) => {
          const title = [...item.goal.split("\n")[0]].slice(0,120).join("").replace(/[$＄]/g,"");
          return (i+1) + ". " + reason + " · " + title;
        });
        $("goal").value = "为下面的待办安排优先级，给出第一步。每个标题仅供参考。\n" + rows.join("\n");
        newPreview();
        $("goal").focus();
      }));
    }
  }
  for (const name of result.skills.slice(1,-1)) {
    const p = el("p");
    p.append(el("b",state.skills[name].title),state.skills[name].step);
    area.append(p);
  }
  if (result.when && !$("due").value) {
    const d = new Date();
    if ("minutes" in result.when) {
      d.setTime(d.getTime() + result.when.minutes * 60000);
      if (d.getSeconds()) d.setMinutes(d.getMinutes()+1);
    } else {
      d.setDate(d.getDate() + result.when.days);
      d.setHours(result.when.hour, result.when.minute, 0, 0);
    }
    if (d > Date.now()) area.append(button("设为 " + dateLabel(d.getTime()/1000) + " 截止", () => {
      $("due").value = numberDate(d);
      setTime(true);
      $("due").focus();
      newPreview();
    }));
  }
  area.hidden = !area.childElementCount;
}
function newPreview() {
  key = crypto.randomUUID();
  clearTimeout(timer);
  const version = ++previewVersion;
  $("preview").hidden = true;
  $("examples").hidden = !!$("goal").value.trim();
  timer = setTimeout(() => preview(version).catch(e => {
    if (version === previewVersion) error(e);
  }), 350);
}
$("goal").oninput = newPreview;
$("due").oninput = newPreview;
$("time").onclick = () => {
  setTime($("schedule").hidden);
  if (!$("schedule").hidden) $("due").focus();
};
$("clearTime").onclick = () => {
  $("due").value = "";
  setTime(false);
  newPreview();
};
$("compose").onsubmit = event => {
  event.preventDefault();
  const direct = event.submitter === $("ask");
  if ($("ask").disabled || $("save").disabled) return;
  $("ask").disabled = true;
  busy($("save"), async () => {
    const due = $("due").value;
    const submitted = key;
    const job = await api(direct ? "ask" : "add", {goal:$("goal").value, key, due:due ? new Date(due).toISOString() : null});
    if (submitted === key) {
      $("compose").reset();
      $("goal").rows = 3;
      setTime(false);
      newPreview();
    }
    await refresh();
    await show(job.id);
  }).finally(() => { $("ask").disabled = false; });
};
$("goal").onkeydown = event => {
  if (event.key === "Enter" && !event.isComposing && (event.metaKey || event.ctrlKey)) $("compose").requestSubmit();
};
$("remember").onsubmit = event => {
  event.preventDefault();
  busy(event.submitter, async () => {
    await api("remember",{topic:$("topic").value, text:$("preference").value});
    $("remember").reset();
    await refresh();
    toast("已在当前项目保存偏好。");
  });
};


async function show(id) {
  const previous = current;
  current = id;
  const job = await api("show",{id});
  if (current !== id) return;
  if (previous !== id) $("reply").reset();
  $("dialogError").textContent = "";
  $("subject").textContent = job.goal;
  $("status").replaceChildren(flag(job));
  $("deadline").textContent = job.due !== null ? dateLabel(job.due) + " 截止 · 浏览器本地时间" : "";
  $("tags").replaceChildren(...job.skills.map(k => el("span",state.skills[k]?.title || k)));
  const items = job.events.map(e => {
    const entry = el("article");
    entry.append(el("small",dateLabel(e.at) + " · " + (labels[e.kind] || e.kind)));
    if (e.text) entry.append(el("p",e.text));
    return entry;
  });
  if (job.evidence.length) items.push(el("p","依据\n" + job.evidence.join("\n")));
  $("activity").replaceChildren(...items);
  const commands = {
    ready:["run","complete","pause","cancel"], waiting:["pause","complete","cancel"],
    paused:["resume","complete","cancel"], failed:["resume","complete","cancel"],
    unknown:["resume","complete","cancel"], running:[], done:[], cancelled:[]
  };
  const choices = commands[job.status].filter(cmd => cmd !== "run" || state.codex);
  $("actions").replaceChildren(...choices.map((cmd,i) => button(labels[cmd], async () => {
    if (cmd === "cancel" && !confirm("取消此任务并保留历史？")) return;
    if (cmd === "run") await api("run",{id});
    else await api("change", {id,action:cmd});
    await refresh();
  },i === 0 ? "primary" : "")));
  $("reply").hidden = !["done","ready","waiting"].includes(job.status);
  $("execution").textContent = job.status === "ready" ?
    (state.codex ? "交给 Codex 会通过本机订阅发送目标、相关上下文和项目偏好，只读处理并消耗额度。" :
     "当前可在本机整理。要使用已登录的 Codex，请以 serve --codex 启动。") :
    job.status === "running" ? "正在后台处理，关闭对话框不影响执行。" :
    job.status === "done" ? "补充要求会重新打开任务。" : "";
  if (!detail.open) detail.showModal();
  $("activity").scrollTop = $("activity").scrollHeight;
}
$("close").onclick = () => detail.close();
detail.onclose = () => { current = null; };
$("reply").onsubmit = event => {
  event.preventDefault();
  busy(event.submitter, async () => {
    await api("reply",{id:current,text:$("follow").value});
    $("reply").reset();
    await refresh();
  });
};
for (const b of many("[data-view]")) b.onclick = () => view(b.dataset.view);
for (const b of many("[data-filter]")) b.onclick = () => {
  filter = b.dataset.filter;
  for (const option of many("[data-filter]")) option.setAttribute("aria-pressed",String(b === option));
  if (state) renderJobs();
};
for (const b of many(".examples button")) b.onclick = () => {
  $("goal").value = b.textContent;
  $("goal").focus();
  newPreview();
};
$("all").onclick = () => {
  document.querySelector('[data-filter="open"]').click();
  view("list");
};
$("query").oninput = () => { if (state) renderLibrary(); };
tick();
refresh();
setInterval(refresh, 6000);
document.addEventListener("visibilitychange", () => { if (!document.hidden) refresh(); });


const metric = n => n == null ? "数据不足" : (100*n).toFixed(1) + "%";
const labNotes = {
  "agent-eval": r => [
    ["至少成功一次",metric(r.pass_at_k)],["每次都成功",metric(r.pass_all_k)],
    ["试次通过率",metric(r.trial_rate)],["实际执行",r.executed + " 次"],["违规记录",r.violations+" 次"],
    "每项任务取 " + r.k + " 次尝试。前两项按任务等权计算。抽样不足时不报告总体估计。"],
  "agent-architect": r => [["契约检查",r.consistent ? "字段一致":"需修订"],["最慢工具路径",r.worst_case_s+" 秒"],
    ["逐次确认",r.requires_review.join("、") || "未声明"],"只核对声明，实际的授权和超时限制仍需在运行环境验证。"],
  "robot-agent": r => [["回放终态",r.state],["最后原因",r.reason],["事件数",r.timeline.length],
    "只检查模拟事件的时间与顺序，绝不下发设备命令。"],
  "ros2-audit": r => [["静态检查",r.consistent?"未见冲突":"需复核"],["问题数",r.issues.length],
    "检查话题、类型、显式可靠性、持久性与坐标树。运行图仍需单独核验。"],
  "sim2real": r => [["交接建议",r.decision==="hold" ? "暂缓":"交人工复核"],["有效配对",metric(r.coverage)],
    "逐条件检查退化、缺测、延迟与异常。此结果不授权上机。"],
  "paper-reader": r => [["论文标识",r.work],["报告的主张",r.reported],["读书卡",r.complete?"结构完整":"待补证据"],
    "仅核对输入记录。请回到原文检查表注、版本与适用边界。"],
  "literature-map": r => [["独立工作",r.unique_works],["重复实验行",r.duplicates],["可比组",r.comparable_groups],
    "同一工作按条件保留新版，不混排不同数据划分或单位。"],
  "frontier-radar": r => [["筛选记录",r.screened],["新增",r.new.length],["已有修订",r.updates.length],
    "窗口仅覆盖提供的本地清单，不代表已检索全部新论文。"],
  "experiment": r => [["计划运行",r.runs.length+" 组"],["预计总时长",r.total_minutes+" 分钟"],
    ["预算缺口",r.shortfall+" 分钟"],["跨组重叠",r.leaks.length+" 项"],"估算采用固定单次耗时，未实际启动训练。"],
  "reproduce": r => [["数值复核",({"incomplete":"缺少配对","outside-tolerance":"超出容差","within-tolerance":"容差内"})[r.outcome]],
    ["平均收益",r.mean_gain ?? "无数据"],["最大绝对差",r.max_abs_delta ?? "无数据"],["超差种子",r.outside.join("、") || "无"],
    "方向不同的误差可以互相抵消。请逐种子核实原始记录。"]
};
let labRevision = 0, lastTool, changed = false;
const drafts = new Map();
async function loadLab(reset=false) {
  const skill = $("labtool").value;
  const before = ++labRevision;
  $("draft").hidden = true;
  if (lastTool && changed) drafts.set(lastTool, $("labinput").value);
  if (reset) drafts.delete(skill);
  const sample = drafts.has(skill) ? drafts.get(skill) : JSON.stringify(await api("sample",{skill}),null,2);
  if (before !== labRevision) return;
  lastTool = skill;
  changed = drafts.has(skill);
  $("labinput").value = sample;
  $("labhint").textContent = state.skills["johnny-"+skill].step;
  await calculate();
}
async function calculate() {
  const skill = $("labtool").value, input = $("labinput").value;
  const before = ++labRevision;
  $("jsonReport").open = false;
  $("draft").hidden = true;
  $("laboutput").textContent = "";
  $("jsonReport").hidden = true;
  $("readout").textContent = "正在本机计算…";
  try {
    const r = await api("analyze",{skill,input});
    if (before !== labRevision) return;
    const stats = labNotes[skill](r);
    const note = el("p",stats.pop(),"subtle");
    $("readout").replaceChildren();
    for (const [label,value] of stats) {
      const line = el("div",undefined,"metric");
      line.append(el("span",label),el("b",String(value)));
      $("readout").append(line);
    }
    if (r.issues?.length) $("readout").append(el("p",r.issues.join(" · "),"warning"));
    $("readout").append(note);
    $("laboutput").textContent = JSON.stringify(r,null,2);
    $("jsonReport").hidden = false;
    $("draft").hidden = false;
    $("labtitle").textContent = changed ? "当前结果" : "样例结果";
  } catch (e) {
    if (before === labRevision) $("readout").replaceChildren(el("p",e.message,"error"));
  }
}
$("labinput").oninput = () => {
  ++labRevision;
  $("draft").hidden = true;
  changed = true;
  $("readout").textContent = "输入已更新，点击重新计算。";
  $("jsonReport").hidden = true;
};
$("draft").onclick = () => busy($("draft"), async () => {
  const version = labRevision;
  const result = await api("draft", {skill:$("labtool").value, input:$("labinput").value});
  if (version !== labRevision || $("lab").hidden) return;
  if ($("goal").value.trim() && !confirm("替换新任务里尚未保存的文字和截止时间？")) return;
  $("compose").reset();
  setTime(false);
  $("goal").value = result.goal;
  $("goal").rows = 5;
  newPreview();
  view("home");
  toast("已带入计算摘要。你可以编辑，尚未保存或发送。");
});
$("calculate").onclick = () => busy($("calculate"),calculate);
$("labtool").onchange = () => loadLab().catch(error);
$("resetLab").onclick = () => {
  if (!changed || confirm("放弃此工具的输入并还原样例？")) loadLab(true).catch(error);
};
