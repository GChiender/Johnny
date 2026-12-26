"use strict";
const test=require("node:test");
const assert=require("node:assert/strict");
const ui=require("../../johnny/web/insights.js");
const explain=ui.reviewNote || (()=>"");
test("发现能区分当时的澄清轮和最终答复",()=>{
  assert.match(ui.locationOf({title:"任务",asked:2,seq:7}),/澄清 #2.*答复 #7/);
});
test("没有反例且复核证据不足，标出还需几组",()=>{
  assert.match(explain({need:2,blocked:[],loss_blocks:[]}),/2/);
});
test("已触发停止项或出现反例，不再催补样本",()=>{
  const stats={need:2,blocked:["B-3"],loss_blocks:[]};
  assert.equal(explain(stats),"");
  assert.equal(explain({...stats,blocked:[],loss_blocks:["B-3"]}),"");
  assert.equal(explain({...stats,blocked:[],need:0}),"");
});
test("无条件候选也只能在有覆盖的条件里使用",()=>{
  assert.match(ui.formula({when:{},choose:"新流程",otherwise:"对照"}),/覆盖|已观测/);
});
