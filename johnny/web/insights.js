"use strict";
// 仅负责显示与导出，不在浏览器内重新作出实验或记忆判定。
const Insights = (() => {
  const names = {
    open:"待补材料", leads:"可查线索", fact:"项目已记录", breach:"超出门槛", met:"符合门槛",
    conflict:"记录冲突", equivalent:"换算一致", expiring:"即将到期", expired:"已过期",
    supported:"离线复核通过", unconfirmed:"待独立复核", revoked:"已撤回", blocked:"已停止",
    refuted:"复核未通过", inadequate:"探索组不足", stable:"保留对照", pending:"等待计算", duplicate:"可能重复"
  };
  const status = value => Object.hasOwn(names,value) ? names[value] : "待核实";
  function spotlight(data) {
    if (!data || data.paused || data.dirty || data.error) return null;
    return data.items.filter(row=>!row.reaction).sort((a,b)=>b.priority-a.priority)[0] || null;
  }
  function progress(data) {
    if (data.paused) return "已暂停主动检查";
    if (data.error) return "本机检查异常，正在重试";
    if (data.pending) return "等待检查 " + data.pending + " 份观测";
    return data.dirty ? "资料变化，正在复核" : "本机关注中";
  }
  const number = n => Number.isFinite(n) ? String(Number(n.toPrecision(6))) : "—";
  const delta = n => (Number.isFinite(n) && n>0 ? "+" : "") + number(n);
  function formula(rule) {
    if (!rule) return "暂无足够证据选择新方案";
    const conditions = Object.entries(rule.when).map(([k,v])=> k+"为"+v);
    return conditions.length ? conditions.join("、")+"时选「"+rule.choose+"」，其余保留「"+rule.otherwise+"」" :
      "全部已覆盖条件选「" + rule.choose + "」";
  }
  const reviewNote = stats=> stats.need && !stats.blocked.length && !stats.loss_blocks.length ?
    "仍需至少 "+stats.need+" 个匹配组" : "";
  function locationOf(ev) {
    const factors = [ev.title];
    if (ev.page) factors.push("第 "+ev.page+" 页","第 "+ev.line+" 行");
    if (ev.source) factors.push(ev.source);
    if (ev.asked) factors.push("澄清 #"+ev.asked);
    if (ev.seq) factors.push("答复 #"+ev.seq);
    if (ev.via) factors.push("经 "+ev.via+" 关联");
    return factors.join(" · ");
  }
  function brief(data) {
    const copy = [data.question,status(data.status),data.summary];
    if (data.reason) copy.push(data.reason);
    for (const cite of [data.origin,...data.evidence].filter(Boolean)) {
      copy.push("",locationOf(cite),cite.quote);
      if (cite.evidence) copy.push(...cite.evidence);
      if (cite.version) copy.push("版本 "+cite.version);
    }
    if (data.omitted) copy.push("另有 "+data.omitted+" 条未展开。");
    if (data.truncated) copy.push("部分段落未纳入检索。");
    return [...copy,"",data.next].join("\n");
  }
  const aliasList = raw => raw.split(/[,，、]/).map(x=>x.trim()).filter(Boolean);
  const learnState = name => ({trial:"待验证",active:"已生效",conflict:"冲突，已暂停"})[name] || "未启用";
  return {spotlight,status,formula,delta,number,locationOf,brief,aliasList,learnState,progress,reviewNote};
})();
if (typeof module !== "undefined") module.exports = Insights;
