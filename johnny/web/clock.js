"use strict";
// datetime-local 不包含偏移。遇到跳时或重复钟点时，提示换一个明确时刻。
const JohnnyClock = (() => {
  const pad = n => String(n).padStart(2,"0");
  const day = d => String(d.getFullYear()).padStart(4,"0") + "-" + pad(d.getMonth()+1) + "-" + pad(d.getDate());
  const clock = d => pad(d.getHours()) + ":" + pad(d.getMinutes());
  const localMinute = d => day(d) + "T" + clock(d);

  function label(d, now = new Date()) {
    // 与日期输入框同时读取本地时间。跨时区后不沿用页面加载时的时区。
    const year = d.getFullYear() === now.getFullYear() ? "" : d.getFullYear() + "年";
    return year + (d.getMonth()+1) + "月" + d.getDate() + "日 " + clock(d);
  }

  function parseLocal(value) {
    const d = new Date(value);
    if (!/^\d{4}-\d\d-\d\dT\d\d:\d\d$/.test(value) || d.getFullYear() < 1 ||
        !Number.isFinite(d.getTime()) || localMinute(d) !== value) {
      throw new Error("本地时间不存在，请核对日期和时区。");
    }
    // 取第二天的偏移量差，检查这一分钟是否有第二个可行的 UTC 时刻。
    const later = new Date(d.getTime() + 86400000);
    const shift = later.getTimezoneOffset() - d.getTimezoneOffset();
    if (shift > 0 && localMinute(new Date(d.getTime() + shift*60000)) === value) {
      throw new Error("这个本地钟点会重复，请选择其他时间，或在命令行指定时区偏移。");
    }
    return d;
  }

  function suggest(when, now = new Date()) {
    let value;
    if ("minutes" in when) {
      const end = Math.ceil(now.getTime()/60000 + when.minutes) * 60000;
      value = localMinute(new Date(end));
    } else {
      const ref = new Date(now);
      if (!when.date) {
        ref.setHours(12,0,0,0);
        ref.setDate(ref.getDate()+when.days);
      }
      value = (when.date || day(ref)) + "T" + pad(when.hour) + ":" + pad(when.minute);
    }
    try {
      const candidate = parseLocal(value);
      return candidate > now ? candidate : null;
    } catch {
      return null;
    }
  }
  return {parseLocal,localMinute,suggest,label};
})();
if (typeof module !== "undefined") module.exports = JohnnyClock;
