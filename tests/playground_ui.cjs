// Unit smoke of the browser script's display/selection logic; no DOM library.
const assert = require("node:assert/strict");
const fs = require("node:fs");
const vm = require("node:vm");
const html = fs.readFileSync("docs/index.html", "utf8");
const payload = html.match(/<script type="application\/json" id="fixture-data">([\s\S]*?)<\/script>/)[1];
const script = html.match(/<script>([\s\S]*?)<\/script>/)[1];
const nodes = new Map();
class Element {
  constructor() { this.value = ""; this.textContent = ""; this.events = {}; }
  replaceChildren(...children) { this.children = children; this.value = children[0]?.value ?? ""; }
  addEventListener(event, cb) { this.events[event] = cb; }
}
const doc = {getElementById(id) {
  assert(html.includes('id="'+id+'"'),"missing element "+id);
  if(!nodes.has(id)) nodes.set(id,new Element());
  return nodes.get(id);
}, createElement(){return new Element();}};
const $ = id => doc.getElementById(id);
$("fixture-data").textContent=payload;
const location={hash:""};
const handlers={};
const history={replaceState(_data,_title,hash){location.hash=hash;}};
const window={addEventListener(event,handler){handlers[event]=handler;}};
vm.runInNewContext(script,{document:doc,location,history,window,URLSearchParams});
assert.equal($("metric-value").textContent,"27/36");
assert.equal($("metric-hidden").textContent,"12");
assert.equal($("baseline-value-check").textContent,"Value: PASS");
assert.equal($("baseline-evidence-check").textContent,"Evidence: FAIL");
assert.equal($("fixed-evidence-check").textContent,"Evidence: PASS");
assert.equal($("context-base").textContent,"36/36");
assert.equal($("context-combined").textContent,"20/36");
assert.equal($("context-lost").textContent,"16");
assert.equal($("context-membership").textContent,"Membership: FAIL");
assert.equal($("context-issues").textContent,"CITATION_NOT_IN_CONTEXT");
const cited=$("context-cited").textContent;
$("context-mode").value="eligible"; $("context-mode").events.change();
assert.equal($("context-membership").textContent,"Membership: PASS");
assert.equal($("context-cited").textContent,cited);
assert.equal($("context-combined").textContent,"36/36");
$("context-mode").value="future"; $("context-mode").events.change();
assert.equal($("context-cited").textContent,cited);
assert.equal($("context-membership").textContent,"Membership: PASS");
assert.equal($("context-knowledge").textContent,"Knowledge: FAIL");
assert.equal($("context-combined").textContent,"36/36");
assert.equal($("context-strict").textContent,"6/36");
assert.equal($("context-strict-issues").textContent,"FUTURE_CONTEXT_KNOWLEDGE");
assert.notEqual($("context-future").textContent,"None");
$("dataset").value="1"; $("dataset").events.change();
assert.equal($("context-combined").textContent,"132/132");
assert.equal($("context-strict").textContent,"24/132");
$("context-mode").value="latest"; $("context-mode").events.change();
$("dataset").value="1"; $("dataset").events.change();
assert.equal($("metric-hidden").textContent,"24");
assert.equal($("metric-fixed").textContent,"132/132");
assert.equal($("context-base").textContent,"132/132");
assert.equal($("context-combined").textContent,"84/132");
assert.equal($("context-lost").textContent,"48");
assert.equal($("scenario").children.length,4);
$("scenario").value="2"; $("scenario").events.change();
assert.equal($("expected-value").textContent,"Abstain");
assert.equal($("fixed-value").textContent,"Abstain");
const saved=location.hash;
const parsed=new URLSearchParams(saved.slice(1));
assert.equal(parsed.get("dataset"),"pep719");
assert.equal(parsed.get("case"),JSON.parse(payload).datasets[1].cases[2].case_id);
assert.equal(parsed.get("context"),"latest");
location.hash="#dataset=refund&case=invalid&context=__proto__";handlers.hashchange();
assert.equal($("dataset").value,"0");
assert.equal($("scenario").value,"0");
assert.equal($("context-mode").value,"latest");
location.hash=saved;handlers.hashchange();
assert.equal($("dataset").value,"1");
assert.equal($("scenario").value,"2");
assert.equal($("expected-value").textContent,"Abstain");
console.log("Playground selector, result display, and share-state logic passed.");
