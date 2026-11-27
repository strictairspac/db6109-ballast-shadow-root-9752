import { api } from "../api/workbench.js";
import { errorText, field } from "./common/fields.js";
import { empty } from "./common/panel.js";
import { table } from "./common/table.js";
import { submit } from "../hooks/submit.js";
import { el } from "../utils/dom.js";
import { time } from "../utils/format.js";

const STATUS = { applied: "已冲销", rejected: "退回" };

export function describe(change) {
  if ("fine_delta" in change || "coarse_delta" in change) {
    const fine = change.fine_delta ?? -(change.coarse_delta ?? 0);
    return `${change.recipe} 增减量 ${fine >= 0 ? "+" : ""}${fine} 基点`;
  }
  return `${change.recipe} 定值 细料 ${change.fine_bp} / 粗料 ${change.coarse_bp}`;
}

function reversalForm(issuances) {
  const form = el("form", {class: "stack", id: "reversal-form"},
    field("待冲销签发", el("select", {name: "issuance", required: true},
      issuances.filter(item => !item.reversed).map(item =>
        el("option", {value: item.id}, `#${item.id} 第 ${item.seq} 次签发 · ${item.changes.map(describe).join("；")}`))),
      "只冲销一笔；其余签发按生效顺序重算。"),
    field("冲销原因", el("input", {name: "reason", required: true, minlength: 3, maxlength: 320})),
    errorText(), el("button", {type: "submit"}, "冲销并重算"));
  submit(form, async values => {
    // Rejected recomputes are recorded too; the refreshed panel reports the
    // earliest out-of-range batch and that the root was not switched.
    await api.reverse(Number(values.get("issuance")), {reason: values.get("reason")});
    window.dispatchEvent(new Event("rootchange"));
  });
  return form;
}

function issueForm() {
  const form = el("form", {class: "stack", id: "issue-form"},
    field("改动 JSON", el("textarea", {name: "changes", required: true, rows: 6, spellcheck: "false"},
      '[\n  {"recipe": "BR-051", "fine_delta": 100, "coarse_delta": -100}\n]'),
      "定值用 fine_bp/coarse_bp；增减量照原数用 fine_delta/coarse_delta。"),
    errorText(), el("button", {type: "submit"}, "签发"));
  submit(form, async values => {
    let changes;
    try {
      changes = JSON.parse(values.get("changes"));
    } catch {
      throw new Error("改动 JSON 无法解析，请检查括号、引号和逗号");
    }
    await api.issue({changes});
    window.dispatchEvent(new Event("rootchange"));
  });
  return form;
}

export function rootPanel(config, user, snapshot) {
  const operator = user.role === "operator";
  const latest = [...snapshot.reversals].sort((a, b) => b.id - a.id)[0];
  const notice = latest && latest.status === "rejected" ?
    el("p", {role: "alert", class: "feedback", "data-testid": "reversal-rejected"},
      `最近一次冲销退回：最早越界批次 #${latest.earliest.id}（第 ${latest.earliest.seq} 次签发），生效根保持 R${snapshot.revision}。`) : null;
  return el("section", {class: "panel root-panel", id: "root-panel"},
    el("h2", {}, "冲销与生效根"),
    el("p", {}, `生效根 R${snapshot.revision} · 最近切换 ${time(snapshot.updated_at)}`),
    notice,
    el("h3", {}, "当前生效配比"),
    snapshot.recipes.length ? table(["配方", "细料", "粗料", "合计"], snapshot.recipes.map(item =>
      [item.recipe, item.fine_bp, item.coarse_bp, item.fine_bp + item.coarse_bp]), "生效配方") : empty("尚未签发。"),
    operator ? el("div", {class: "split"},
      el("div", {}, el("h3", {}, "冲销签发"),
        snapshot.issuances.some(item => !item.reversed) ? reversalForm(snapshot.issuances) : empty("没有可冲销的签发。")),
      el("div", {}, el("h3", {}, "新增签发"), issueForm())) : null,
    el("h3", {}, "签发记录"),
    snapshot.issuances.length ? table(["签发", "顺序", "改动", "签发人", "时间", "状态"], snapshot.issuances.map(item => [
      `#${item.id}`, item.seq, item.changes.map(describe).join("；"), item.actor, time(item.created_at),
      item.reversed ? el("span", {class: "status state-failed"}, "已冲销") : "生效",
    ]), "签发记录") : empty("暂无签发记录。"),
    el("h3", {}, "冲销记录"),
    snapshot.reversals.length ? table(["冲销", "原签发", "结论", "最早越界", "说明", "生效根次", "操作人", "时间"],
      snapshot.reversals.map(item => [
        `#${item.id}`, `#${item.target_id}`,
        el("span", {class: `status ${item.status === "applied" ? "state-done" : "state-failed"}`}, STATUS[item.status] || item.status),
        item.earliest ? `#${item.earliest.id}（第 ${item.earliest.seq} 次）` : "—",
        item.reason, item.revision ?? "未切换", item.actor, time(item.created_at),
      ]), "冲销记录") : empty("暂无冲销记录。"));
}
