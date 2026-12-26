// 用 Node 运行浏览器实际使用的本地日历代码。不要依赖机器当天日期。
"use strict";
const test = require("node:test");
const assert = require("node:assert/strict");
const {parseLocal, localMinute, suggest, label} = require("../../johnny/web/clock.js");

process.env.TZ = "Asia/Shanghai";
test("本地日期不会经 UTC 提前一天", () => {
  const now = new Date("2026-12-31T23:50+08:00");
  const d = suggest({date:"2027-01-01",hour:1,minute:5},now);
  assert.equal(d.toISOString(),"2026-12-31T17:05:00.000Z");
  assert.match(label(d,now),/2027年1月1日 01:05/);
  assert.equal(localMinute(d),"2027-01-01T01:05");
});
test("相对时长跨过午夜，向上取整至分钟", () => {
  const now = new Date("2026-12-31T23:35:12+08:00");
  assert.equal(localMinute(suggest({minutes:30},now)),"2027-01-01T00:06");
  assert.equal(now.getMinutes(),35);
});
test("整分钟不会额外延后", () => {
  const now = new Date("2026-02-20T18:35:00+08:00");
  assert.equal(localMinute(suggest({minutes:10},now)),"2026-02-20T18:45");
});
test("过去和不合法的候选不进入草稿", () => {
  const now = new Date("2026-12-31T23:59+08:00");
  assert.equal(suggest({days:0,hour:23,minute:59},now),null);
  assert.equal(suggest({date:"2026-04-01",hour:12,minute:0},now),null);
  assert.throws(() => parseLocal("2027-02-29T09:30"));
  assert.throws(() => parseLocal("2027-01-01"));
  assert.throws(() => parseLocal("2027-01-01T25:00"));
});
test("按当地日历跨夏令时，保留钟点", () => {
  process.env.TZ = "America/New_York";
  const now = new Date("2026-03-07T09:00-05:00");
  const next = suggest({days:1,hour:9,minute:0},now);
  assert.equal(localMinute(next),"2026-03-08T09:00");
  assert.equal(next - now,23 * 3600000);
  assert.equal(suggest({days:1,hour:2,minute:30},now),null);
  assert.throws(() => parseLocal("2026-03-08T02:30"));
});
test("秋季回拨不悄悄把相对提醒移到第一轮", () => {
  process.env.TZ = "America/New_York";
  const now = new Date("2026-11-01T01:15:00-04:00");
  assert.equal(suggest({minutes:60},now),null);
  assert.throws(() => parseLocal("2026-11-01T01:15"));
  assert.equal(localMinute(parseLocal("2026-11-01T03:15")),"2026-11-01T03:15");
});
test("打开页面后切换时区时，标签和草稿保持一致", () => {
  const prev = process.env.TZ;
  try {
    const now = new Date("2026-06-01T12:00Z");
    const due = new Date("2026-12-31T17:05Z");
    process.env.TZ = "Asia/Shanghai";
    assert.equal(label(due,now),"2027年1月1日 01:05");
    process.env.TZ = "America/New_York";
    assert.equal(label(due,now),"12月31日 12:05");
    assert.equal(localMinute(due),"2026-12-31T12:05");
  } finally {
    process.env.TZ = prev;
  }
});
test("非整点时区的午夜显示为当天零点", () => {
  const prev = process.env.TZ;
  try {
    process.env.TZ = "Asia/Kathmandu";
    const due = new Date("2026-07-05T18:15Z");
    assert.equal(localMinute(due),"2026-07-06T00:00");
    assert.equal(label(due,due),"7月6日 00:00");
  } finally {
    process.env.TZ = prev;
  }
});
