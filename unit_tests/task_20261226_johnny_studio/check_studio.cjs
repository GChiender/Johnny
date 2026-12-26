"use strict";
const test = require("node:test");
const assert = require("node:assert/strict");
const path = require("node:path");
const file = path.join(__dirname,"../../johnny/web/insights.js");
// v0.2 页面没有发现栏、证据导出、规则说明或试验判定。
const ui = require("node:fs").existsSync(file) ? require(file) : {
  spotlight:()=>null, status:()=>"", formula:()=>"", brief:()=>"", delta:()=>"",
  aliasList:()=>[], learnState:()=>"", progress:()=>""
};
const signal = {
  question:"相机延迟是否合规？",category:"metric",status:"breach",
  summary:"超过 23 ms",next:"复核第 4 组",reason:"指标冲突",
  priority:90, reaction:null, evidence:[
    {kind:"document",title:"原始数据",quote:"标定延迟 = 103 ms",page:3,line:2},
    {kind:"fact",title:"规格",source:"团队约定",quote:"≤ 80 ms"}
  ]
};
test("只推荐未读的最高优先级发现，且不改写原数组",()=>{
  const low = {...signal,priority:2};
  const read = {...signal,priority:99,reaction:"read"};
  const items = [low,read,signal];
  assert.equal(ui.spotlight({items}),signal);
  assert.equal(items[0],low);
});
test("暂停、重算和已读时不提示旧的内容",()=>{
  for (const extra of [{paused:true},{dirty:true},{error:true},{items:[{...signal,reaction:"useful"}]}]) {
    assert.equal(ui.spotlight({items:[signal],...extra}),null);
  }
});
test("撤回有醒目说明",()=>{
  assert.match(ui.status("revoked"),/撤回/);
  assert.notEqual(ui.status("supported"),ui.status("unconfirmed"));
  assert.doesNotMatch(ui.status("unknown-status"),/通过/);
});
test("差额的符号不掩盖负值，零值和缺测可区分",()=>{
  assert.equal(ui.delta(0),"0");
  assert.match(ui.delta(-0.02),/^-0\.02/);
  assert.match(ui.delta(0.001),/^\+0\.001/);
  assert.equal(ui.delta(null),"—");
  assert.equal(ui.delta(Infinity),"—");
});
test("条件方案展示全部约束以及不满足条件时的对照",()=>{
  const result = ui.formula({when:{"照明":"低","相机":"左"},choose:"乙",otherwise:"甲"});
  for(const data of ["照明","低","相机","左","甲","乙"]) assert.ok(result.includes(data));
});
test("全局方案和无候选区分",()=>{
  assert.match(ui.formula({when:{},choose:"乙",otherwise:"甲"}),/全部/);
  assert.match(ui.formula(null),/暂无/);
});
test("导出包括问题、状态、证据位置、原文及下一步",()=>{
  const copy = ui.brief(signal);
  for(const data of [signal.question,"超过 23 ms","原始数据","第 3 页","第 2 行","103 ms","团队约定",signal.next]) {
    assert.ok(copy.includes(data));
  }
});
test("二跳关联和截断范围随导出保留",()=>{
  const text = ui.brief({...signal,evidence:[{title:"乙",via:"T7",quote:"x",kind:"document",page:2,line:8}],omitted:3});
  assert.match(text,/T7/);
  assert.match(text,/3 条/);
});
test("多个中英文别名和首尾空白",()=>{
  assert.deepEqual(ui.aliasList(" x， 新机、YZ, ,甲 "), ["x","新机","YZ","甲"]);
  assert.deepEqual(ui.aliasList(""),[]);
});
test("学习中的项目用语不会显示成已验证",()=>{
  assert.match(ui.learnState("trial"),/待验证/);
  assert.match(ui.learnState("conflict"),/冲突/);
  assert.match(ui.learnState("active"),/生效/);
});
test("暂停与障碍、待复核条数均可见",()=>{
  assert.match(ui.progress({paused:true}),/暂停/);
  assert.match(ui.progress({error:true}),/异常/);
  assert.match(ui.progress({pending:2}),/2/);
});
