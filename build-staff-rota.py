#!/usr/bin/env python3
"""Build AI Staff Rota Builder workflow JSON (14 nodes + sticky) for the
2026-11-27 PKT daily LinkedIn showcase (Thu 26 Nov 21:00 PST post).

Previewed to Fahad 2026-11-25 13:01 PST; silence = build Thu morning,
publish on time. Concept gate (ROTABUILD.md): form/JSON in (availability +
demand) -> rota DOCUMENT out, scheduling logic. Different trigger, input,
output from the Invoice Auditor (PDF in -> audit report out, price maths).

Trigger is a plain Webhook node (POST JSON: staff + demand + rules + week)
with a Respond to Webhook node returning the HTML rota document. A Form
Trigger does NOT work in n8n 2.47.7 for returning a document (Respond to
Webhook rejected; responseMode "lastNode" returns empty) - same lesson as
the Auditor. No Gmail/Sheets nodes: the VM egress proxy blocks them.

Two Groq passes per run max (Plan Rota + Fix Gaps when gaps exist).
Demo business: Spice House cafe. 6 staff, max 40h/week, min 11h rest,
morning 08:00-14:00 (6h), evening 14:00-20:00 (6h).
"""
import json, uuid

def uid():
    return str(uuid.uuid4())

N = {}
def node(name, ntype, version, x, y, params=None, creds=None, notes=None):
    d = {"id": uid(), "name": name, "type": ntype, "typeVersion": version,
         "position": [x, y]}
    if notes:
        d["notes"] = notes
    if creds:
        d["credentials"] = creds
    d["parameters"] = params or {}
    N[name] = d
    return d

GROQ_CREDS = {"groqApi": {"id": "7JX1ltl0qs1xrSEY", "name": "Groq account"}}

node("README Note", "n8n-nodes-base.stickyNote", 1, 0, 0, {
    "color": 4,
    "content": "## AI Staff Rota Builder (demo: Spice House cafe)\nA manager posts the week's coverage needs plus staff availability, roles and max hours as JSON - an AI planner builds a fair weekly rota, Code nodes verify coverage, double-booking, overtime and rest deterministically, gaps get fixed by a second AI pass, and the workflow returns an HTML rota document. No email/sheet step (no Google APIs on this VM). Nobody is messaged.",
    "height": 280, "width": 420})

node("Upload Rota Request", "n8n-nodes-base.webhook", 2, 0, 320, {
    "httpMethod": "POST", "options": {}, "path": "rota",
    "responseMode": "responseNode"},
    notes="POST a rota request here (JSON): staff + demand + rules + week.")
N["Upload Rota Request"]["webhookId"] = uid()

node("Parse Request", "n8n-nodes-base.code", 2, 260, 320, {
    "jsCode": """const body = $json.body || $json;
const DEFAULT_STAFF = [
  {name: 'Ayesha', role: 'barista', available: ['Mon','Tue','Wed','Thu','Fri','Sat'], max_hours: 40},
  {name: 'Bilal', role: 'cook', available: ['Mon','Tue','Wed','Thu','Fri','Sun'], max_hours: 40},
  {name: 'Sara', role: 'server', available: ['Mon','Wed','Thu','Fri','Sat','Sun'], max_hours: 30},
  {name: 'Omar', role: 'cashier', available: ['Tue','Wed','Fri','Sat','Sun'], max_hours: 25},
  {name: 'Hina', role: 'barista', available: ['Mon','Tue','Thu','Fri','Sat','Sun'], max_hours: 35},
  {name: 'Usman', role: 'cook', available: ['Mon','Tue','Wed','Thu','Fri','Sat','Sun'], max_hours: 40}
];
const DEFAULT_DEMAND = {days: ['Mon','Tue','Wed','Thu','Fri'], coverage: {
  Mon: {morning: ['barista','cook','server'], evening: ['barista','cook']},
  Tue: {morning: ['barista','cook'], evening: ['barista','cook','cashier']},
  Wed: {morning: ['barista','cook','server'], evening: ['cook','cashier']},
  Thu: {morning: ['barista','cook','server'], evening: ['barista','cook']},
  Fri: {morning: ['barista','cook','server'], evening: ['barista','cook','cashier']}}};
const DEFAULT_RULES = {max_hours_per_week: 40, min_rest_hours_between_shifts: 11, shift_hours: {morning: 6, evening: 6}};
const staff = (body.staff && Array.isArray(body.staff) && body.staff.length ? body.staff : DEFAULT_STAFF).map(s => ({name: s.name, role: s.role, available: s.available || [], max_hours: s.max_hours || 40, hoursWorked: s.hoursWorked || 0}));
const rawDemand = body.demand || DEFAULT_DEMAND;
let demand;
if (rawDemand.coverage) {
  demand = {days: rawDemand.days || Object.keys(rawDemand.coverage), coverage: rawDemand.coverage};
} else if (rawDemand.coverage_needed) {
  const days = rawDemand.days || ['Mon','Tue','Wed','Thu','Fri','Sat','Sun'];
  const coverage = {};
  days.forEach(d => { coverage[d] = rawDemand.coverage_needed; });
  demand = {days, coverage};
} else {
  demand = DEFAULT_DEMAND;
}
const rules = body.rules || DEFAULT_RULES;
const week = body.week || 'Mon 30 Nov - Fri 4 Dec 2026';
return [{json: {staff, demand, rules, week}}];"""})

node("Plan Rota", "@n8n/n8n-nodes-langchain.agent", 3.1, 520, 160, {
    "promptType": "define",
    "text": "={{ '<context>Spice House is a small cafe. Build the staff rota for the week ' + $json.week + '.</context><task>Build a fair weekly rota as JSON.</task><input>Staff: ' + JSON.stringify($json.staff) + '. Demand (roles needed per shift): ' + JSON.stringify($json.demand) + '. Rules: max ' + $json.rules.max_hours_per_week + ' hours per week per person (already-worked hours are in hoursWorked); minimum ' + $json.rules.min_rest_hours_between_shifts + ' hours rest between shifts; each shift is 6 hours (morning 08:00-14:00, evening 14:00-20:00).</input><format>Return ONLY this JSON, no other text: {\"rota\": [{\"day\": \"Mon\", \"shift\": \"morning\", \"assignments\": [{\"role\": \"barista\", \"staff\": \"Ayesha\"}]}], \"notes\": \"one line\"}. One entry per day (Mon-Sun) per shift (morning, evening) = 14 entries.</format><rules>One person per role per shift. Assign ONLY staff available that day. Never exceed max hours (hoursWorked + 6 per assigned shift). Never assign the same person to morning AND evening on the same day. Evening then next morning is 12h rest, so it is allowed. Count hours as you assign: after giving someone a shift, add 6h to their total and check it against their max before giving them another. Do NOT leave a shift empty while a person with that role is available that day, under max hours, and rested - every required role on every listed shift must have someone. If a role cannot be covered, leave its assignments empty and explain why in notes - never invent a person or a shift.</rules>' }}",
    "options": {"systemMessage": "You are a rota planner for a small cafe. Build a fair weekly rota and return ONLY the JSON object in the requested format - no other text, no markdown, no explanation outside the JSON. Respect availability, max hours and rest rules exactly."}})

node("Parse Rota JSON", "n8n-nodes-base.code", 2, 780, 320, {
    "jsCode": """const raw = $json;
let plan = {};
const out = raw.output;
if (out && typeof out === 'object') {
  plan = out;
} else if (typeof out === 'string') {
  const s = out.trim().replace(/^```(?:json)?\\s*/i, '').replace(/\\s*```$/, '').trim();
  try { plan = JSON.parse(s); }
  catch (e) {
    const m = s.match(/\\{[\\s\\S]*\\}/);
    if (m) { try { plan = JSON.parse(m[0]); } catch (e2) { plan = {}; } }
  }
} else if (raw.rota) { plan = raw; }
const req = $('Parse Request').first().json;
return [{json: {week: req.week, staff: req.staff, demand: req.demand, rules: req.rules, rota: plan.rota || [], notes: plan.notes || ''}}];"""})

node("Check Coverage", "n8n-nodes-base.code", 2, 1040, 320, {
    "jsCode": """const v = $('Parse Rota JSON').first().json;
const rota = v.rota || [];
const demand = v.demand || {};
const cov = demand.coverage || {};
const byKey = {};
rota.forEach(r => { byKey[r.day + '|' + r.shift] = (r.assignments || []); });
const days = demand.days || ['Mon','Tue','Wed','Thu','Fri'];
const coverageIssues = [];
days.forEach(day => {
  ['morning','evening'].forEach(shift => {
    const needed = ((cov[day] || {})[shift]) || [];
    const assigned = byKey[day + '|' + shift] || [];
    needed.forEach(role => {
      const hit = assigned.find(a => a.role === role && a.staff);
      if (!hit) coverageIssues.push({day, shift, role, note: 'No ' + role + ' assigned'});
    });
  });
});
return [{json: {week: v.week, staff: v.staff, demand: v.demand, rules: v.rules, rota, notes: v.notes, coverageIssues, coverageOk: coverageIssues.length === 0}}];"""})

node("Check Conflicts/Overtime", "n8n-nodes-base.code", 2, 1300, 320, {
    "jsCode": """const v = $('Check Coverage').first().json;
const rota = v.rota || [];
const staff = v.staff || [];
const rules = v.rules || {};
const shiftHours = rules.shift_hours || {morning: 6, evening: 6};
const maxH = rules.max_hours_per_week || 40;
const minRest = rules.min_rest_hours_between_shifts || 11;
const dayIdx = {Mon: 0, Tue: 1, Wed: 2, Thu: 3, Fri: 4, Sat: 5, Sun: 6};
const span = {morning: [8, 14], evening: [14, 20]};
const per = {};
staff.forEach(s => { per[s.name] = {name: s.name, role: s.role, max_hours: s.max_hours || maxH, hoursWorked: s.hoursWorked || 0, shifts: []}; });
rota.forEach(r => {
  (r.assignments || []).forEach(a => {
    if (!a.staff || !per[a.staff]) return;
    const h = shiftHours[r.shift] || 6;
    per[a.staff].shifts.push({day: r.day, shift: r.shift, role: a.role, hours: h, start: dayIdx[r.day] * 24 + span[r.shift][0], end: dayIdx[r.day] * 24 + span[r.shift][1]});
  });
});
const conflicts = [];
const overtime = [];
const availIssues = [];
rota.forEach(r => {
  (r.assignments || []).forEach(a => {
    const person = staff.find(s => s.name === a.staff);
    if (!person) { availIssues.push({staff: a.staff, day: r.day, note: a.staff + ' is not on the staff list but is assigned ' + a.role + ' on ' + r.day}); return; }
    if (person.role !== a.role) availIssues.push({staff: a.staff, day: r.day, note: a.staff + ' is a ' + person.role + ' but is assigned as ' + a.role + ' on ' + r.day});
    if (!(person.available || []).includes(r.day)) availIssues.push({staff: a.staff, day: r.day, note: a.staff + ' is not available on ' + r.day + ' but is assigned ' + a.role});
  });
});
Object.values(per).forEach(p => {
  const total = p.hoursWorked + p.shifts.reduce((s, x) => s + x.hours, 0);
  if (total > p.max_hours) overtime.push({staff: p.name, totalHours: total, maxHours: p.max_hours, note: 'Over max hours by ' + (total - p.max_hours) + 'h'});
  const byDay = {};
  p.shifts.forEach(s => { (byDay[s.day] = byDay[s.day] || []).push(s); });
  Object.keys(byDay).forEach(d => {
    if (byDay[d].length > 1) conflicts.push({staff: p.name, day: d, note: 'Double-booked: ' + byDay[d].map(s => s.shift).join(' + ') + ' on ' + d});
  });
  const sorted = p.shifts.slice().sort((a, b) => a.start - b.start);
  for (let i = 1; i < sorted.length; i++) {
    const gap = sorted[i].start - sorted[i - 1].end;
    if (gap < minRest) conflicts.push({staff: p.name, day: sorted[i].day, note: 'Only ' + gap + 'h rest before ' + sorted[i].shift + ' shift (min ' + minRest + 'h)'});
  }
});
const issues = (v.coverageIssues || []).concat(conflicts).concat(overtime).concat(availIssues);
const hasIssues = issues.length > 0;
return [{json: {week: v.week, staff: v.staff, demand: v.demand, rules: v.rules, rota, notes: v.notes, coverageIssues: v.coverageIssues, conflicts, overtime, issues, hasIssues, verdict: hasIssues ? 'NEEDS FIX' : 'CLEAN'}}];"""})

node("Route Gaps", "n8n-nodes-base.if", 2.2, 1560, 320, {
    "conditions": {
        "options": {"caseSensitive": True, "leftValue": "", "typeValidation": "loose", "version": 2},
        "conditions": [{"id": uid(), "leftValue": "={{ $json.hasIssues }}",
            "rightValue": True, "operator": {"type": "boolean", "operation": "equals"}}],
        "combinator": "and"},
    "looseTypeValidation": False,
    "options": {}})

node("Fix Gaps", "@n8n/n8n-nodes-langchain.agent", 3.1, 1820, 160, {
    "promptType": "define",
    "text": "={{ '<context>Spice House cafe rota for ' + $json.week + ' has problems. Fix it.</context><task>Return the FULL revised rota as JSON, same structure as the input.</task><input>Current rota: ' + JSON.stringify($json.rota) + '. Issues to fix: ' + JSON.stringify($json.issues) + '. Staff: ' + JSON.stringify($json.staff) + '. Rules: max ' + $json.rules.max_hours_per_week + 'h/week, min rest ' + $json.rules.min_rest_hours_between_shifts + 'h, 6h per shift.</input><format>Return ONLY this JSON, no other text: {\"rota\": [{\"day\": \"Mon\", \"shift\": \"morning\", \"assignments\": [{\"role\": \"barista\", \"staff\": \"Ayesha\"}]}], \"notes\": \"what changed\"}. 14 entries (7 days x 2 shifts).</format><rules>Fix what can be fixed by reassigning available staff. Respect availability, max hours and rest. Do the arithmetic explicitly for each gap before deciding it cannot be filled: list every staff member with that role, their hours so far (hoursWorked + 6 per assigned shift), and the rest since their last shift ended (evening 20:00 to next morning 08:00 is 12h, so it is allowed). Assign the first person who fits - do not declare a gap unfixable until you have checked every candidate this way. If a gap cannot be covered, leave it empty and say so in notes. Never invent a person, a role or a shift. Never assign the same person to morning and evening on the same day.</rules>' }}",
    "options": {"systemMessage": "You are a rota planner fixing a broken weekly rota for a small cafe. Return ONLY the full revised rota as JSON in the requested format - no other text, no markdown. Respect availability, max hours and rest rules exactly."}})

node("Clean Rota", "n8n-nodes-base.set", 3.5, 1820, 480, {
    "mode": "manual",
    "assignments": {"assignments": [
        {"id": uid(), "name": "output", "type": "string",
         "value": "={{ JSON.stringify($('Check Conflicts/Overtime').first().json.rota) }}"}]},
    "include": "all",
    "options": {}},
    notes="First draft had no gaps - pass the checked rota straight through.")

node("Greedy Fill", "n8n-nodes-base.code", 2, 2080, 320, {
    "jsCode": """const raw = $json;
let rota = [];
let inNotes = '';
const out = raw.output;
if (typeof out === 'string') {
  const s = out.trim().replace(/^```(?:json)?\\s*/i, '').replace(/\\s*```$/, '').trim();
  try { const p = JSON.parse(s); if (Array.isArray(p)) { rota = p; } else { rota = p.rota || []; inNotes = p.notes || ''; } }
  catch (e) {
    const m = s.match(/\\{[\\s\\S]*\\}/);
    if (m) { try { const p = JSON.parse(m[0]); if (Array.isArray(p)) { rota = p; } else { rota = p.rota || []; inNotes = p.notes || ''; } } catch (e2) {} }
  }
} else if (Array.isArray(out)) { rota = out; }
else if (out && typeof out === 'object') { rota = out.rota || []; inNotes = out.notes || ''; }
const chk = $('Check Conflicts/Overtime').first().json;
const staff = chk.staff || [];
const demand = chk.demand || {};
const rules = chk.rules || {};
const shiftHours = rules.shift_hours || {morning: 6, evening: 6};
const maxH = rules.max_hours_per_week || 40;
const minRest = rules.min_rest_hours_between_shifts || 11;
const dayIdx = {Mon: 0, Tue: 1, Wed: 2, Thu: 3, Fri: 4, Sat: 5, Sun: 6};
const span = {morning: [8, 14], evening: [14, 20]};
const days = demand.days || ['Mon','Tue','Wed','Thu','Fri'];
const cov = demand.coverage || {};
const per = {};
staff.forEach(s => { per[s.name] = {max_hours: s.max_hours || maxH, hoursWorked: s.hoursWorked || 0, shifts: []}; });
const byKey = {};
rota.forEach(r => {
  byKey[r.day + '|' + r.shift] = (r.assignments || []).slice();
  (r.assignments || []).forEach(a => {
    if (!a.staff || !per[a.staff]) return;
    per[a.staff].shifts.push({day: r.day, shift: r.shift, hours: shiftHours[r.shift] || 6, start: dayIdx[r.day] * 24 + span[r.shift][0], end: dayIdx[r.day] * 24 + span[r.shift][1]});
  });
});
const filled = [];
days.forEach(day => {
  ['morning','evening'].forEach(shift => {
    const needed = ((cov[day] || {})[shift]) || [];
    let assigned = byKey[day + '|' + shift] || [];
    needed.forEach(role => {
      if (assigned.find(a => a.role === role && a.staff)) return;
      const h = shiftHours[shift] || 6;
      const cands = staff.filter(s => {
        if (s.role !== role) return false;
        if (!(s.available || []).includes(day)) return false;
        const p = per[s.name];
        const total = p.hoursWorked + p.shifts.reduce((t, x) => t + x.hours, 0) + h;
        if (total > p.max_hours) return false;
        if (p.shifts.find(x => x.day === day)) return false;
        const ns = dayIdx[day] * 24 + span[shift][0];
        const ne = dayIdx[day] * 24 + span[shift][1];
        for (const x of p.shifts) {
          if (Math.min(ne, x.end) - Math.max(ns, x.start) > 0) return false;
          const gap = x.start >= ne ? x.start - ne : ns - x.end;
          if (gap < minRest) return false;
        }
        return true;
      }).sort((a, b) => (per[a.name].hoursWorked + per[a.name].shifts.reduce((t, x) => t + x.hours, 0)) - (per[b.name].hoursWorked + per[b.name].shifts.reduce((t, x) => t + x.hours, 0)));
      if (cands.length) {
        const pick = cands[0];
        assigned = assigned.concat([{role, staff: pick.name}]);
        byKey[day + '|' + shift] = assigned;
        per[pick.name].shifts.push({day, shift, hours: h, start: dayIdx[day] * 24 + span[shift][0], end: dayIdx[day] * 24 + span[shift][1]});
        filled.push(pick.name + ' as ' + role + ' ' + day + ' ' + shift);
      }
    });
  });
});
const outRota = days.flatMap(day => ['morning','evening'].map(shift => ({day, shift, assignments: byKey[day + '|' + shift] || []})));
rota.forEach(r => { if (!days.includes(r.day)) outRota.push(r); });
const notes = (inNotes ? inNotes + ' | ' : '') + (filled.length ? 'Greedy fill: ' + filled.join('; ') : 'Greedy fill: no fillable gaps');
return [{json: {output: JSON.stringify({rota: outRota, notes})}}];"""})

node("Build HTML Rota", "n8n-nodes-base.code", 2, 2340, 320, {
    "jsCode": """const raw = $json;
let finalRota = [];
let fixNotes = '';
const out = raw.output;
if (typeof out === 'string') {
  const s = out.trim().replace(/^```(?:json)?\\s*/i, '').replace(/\\s*```$/, '').trim();
  try { const p = JSON.parse(s); if (Array.isArray(p)) { finalRota = p; } else { finalRota = p.rota || []; fixNotes = p.notes || ''; } }
  catch (e) {
    const m = s.match(/\\{[\\s\\S]*\\}/);
    if (m) { try { const p = JSON.parse(m[0]); if (Array.isArray(p)) { finalRota = p; } else { finalRota = p.rota || []; fixNotes = p.notes || ''; } } catch (e2) {} }
  }
} else if (Array.isArray(out)) { finalRota = out; }
else if (out && typeof out === 'object') { finalRota = out.rota || []; fixNotes = out.notes || ''; }
const chk = $('Check Conflicts/Overtime').first().json;
const staff = chk.staff || [];
const demand = chk.demand || {};
const rules = chk.rules || {};
const week = chk.week || '';
const shiftHours = rules.shift_hours || {morning: 6, evening: 6};
const maxH = rules.max_hours_per_week || 40;
const minRest = rules.min_rest_hours_between_shifts || 11;
const dayIdx = {Mon: 0, Tue: 1, Wed: 2, Thu: 3, Fri: 4, Sat: 5, Sun: 6};
const span = {morning: [8, 14], evening: [14, 20]};
const days = demand.days || ['Mon','Tue','Wed','Thu','Fri'];
const cov = demand.coverage || {};
const byKey = {};
finalRota.forEach(r => { byKey[r.day + '|' + r.shift] = (r.assignments || []); });
const issues = [];
days.forEach(day => {
  ['morning','evening'].forEach(shift => {
    (((cov[day] || {})[shift]) || []).forEach(role => {
      const assigned = byKey[day + '|' + shift] || [];
      if (!assigned.find(a => a.role === role && a.staff)) issues.push({day, shift, role, note: 'No ' + role + ' assigned'});
    });
  });
});
const per = {};
staff.forEach(s => { per[s.name] = {name: s.name, role: s.role, max_hours: s.max_hours || maxH, hoursWorked: s.hoursWorked || 0, shifts: []}; });
finalRota.forEach(r => {
  (r.assignments || []).forEach(a => {
    const person = staff.find(s => s.name === a.staff);
    if (!person) { issues.push({staff: a.staff, day: r.day, note: a.staff + ' is not on the staff list but is assigned ' + a.role + ' on ' + r.day}); return; }
    if (person.role !== a.role) issues.push({staff: a.staff, day: r.day, note: a.staff + ' is a ' + person.role + ' but is assigned as ' + a.role + ' on ' + r.day});
    if (!(person.available || []).includes(r.day)) issues.push({staff: a.staff, day: r.day, note: a.staff + ' is not available on ' + r.day + ' but is assigned ' + a.role});
  });
});
finalRota.forEach(r => {
  (r.assignments || []).forEach(a => {
    if (!a.staff || !per[a.staff]) return;
    const h = shiftHours[r.shift] || 6;
    per[a.staff].shifts.push({day: r.day, shift: r.shift, hours: h, start: dayIdx[r.day] * 24 + span[r.shift][0], end: dayIdx[r.day] * 24 + span[r.shift][1]});
  });
});
Object.values(per).forEach(p => {
  const total = p.hoursWorked + p.shifts.reduce((s, x) => s + x.hours, 0);
  if (total > p.max_hours) issues.push({staff: p.name, note: 'Over max hours: ' + total + 'h vs ' + p.max_hours + 'h max'});
  const byDay = {};
  p.shifts.forEach(s => { (byDay[s.day] = byDay[s.day] || []).push(s); });
  Object.keys(byDay).forEach(d => {
    if (byDay[d].length > 1) issues.push({staff: p.name, day: d, note: 'Double-booked: ' + byDay[d].map(s => s.shift).join(' + ') + ' on ' + d});
  });
  const sorted = p.shifts.slice().sort((a, b) => a.start - b.start);
  for (let i = 1; i < sorted.length; i++) {
    const gap = sorted[i].start - sorted[i - 1].end;
    if (gap < minRest) issues.push({staff: p.name, day: sorted[i].day, note: 'Only ' + gap + 'h rest before ' + sorted[i].shift + ' shift'});
  }
});
const verdict = issues.length === 0 ? 'CLEAN' : 'GAPS REMAIN';
const esc = (s) => String(s === undefined || s === null ? '' : s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');
const cell = (day, shift) => {
  const assigned = byKey[day + '|' + shift] || [];
  const needed = ((cov[day] || {})[shift]) || [];
  return needed.map(role => {
    const hit = assigned.find(a => a.role === role && a.staff);
    return hit ? '<b>' + esc(role) + ':</b> ' + esc(hit.staff) : '<b>' + esc(role) + ':</b> <span style="color:#b91c1c">UNCOVERED</span>';
  }).join('<br>');
};
const rows = days.map(day => '<tr><td><b>' + day + '</b></td><td>' + cell(day, 'morning') + '</td><td>' + cell(day, 'evening') + '</td></tr>').join('');
const hoursRows = Object.values(per).map(p => {
  const total = p.hoursWorked + p.shifts.reduce((s, x) => s + x.hours, 0);
  const over = total > p.max_hours ? ' style="color:#b91c1c;font-weight:700"' : '';
  return '<tr><td>' + esc(p.name) + ' (' + esc(p.role) + ')</td><td>' + p.shifts.length + ' shifts</td><td' + over + '>' + total + 'h / ' + p.max_hours + 'h max</td></tr>';
}).join('');
const issueList = issues.length ? issues.map(i => '<li><b>' + esc(i.day || i.staff || '') + ':</b> ' + esc(i.note) + '</li>').join('') : '<li>None - every shift covered, nobody over max hours, no double-booking.</li>';
const banner = verdict === 'CLEAN' ? ['CLEAN - every shift covered', '#15803d', '#dcfce7'] : ['GAPS REMAIN - needs a human check', '#b45309', '#fef3c7'];
const notesLine = (chk.notes || '') + (fixNotes ? ' | Fix pass: ' + fixNotes : '');
const html = '<!DOCTYPE html><html><head><meta charset="utf-8"><title>Weekly Rota - ' + esc(week) + '</title><style>body{font-family:Arial,sans-serif;background:#f1f5f9;margin:0;padding:24px;color:#0f172a}.card{max-width:780px;margin:0 auto;background:#fff;border-radius:12px;padding:28px;box-shadow:0 2px 12px rgba(0,0,0,.08)}h1{margin:0 0 4px;font-size:22px}.sub{color:#64748b;margin:0 0 16px}.banner{border-radius:8px;padding:12px 16px;font-weight:700;font-size:17px;color:' + banner[1] + ';background:' + banner[2] + ';margin-bottom:16px}table{width:100%;border-collapse:collapse;margin:12px 0}th,td{border-bottom:1px solid #e2e8f0;padding:8px 6px;text-align:left;font-size:14px;vertical-align:top}th{color:#64748b;font-size:12px;text-transform:uppercase}h2{font-size:16px;margin:20px 0 6px}ul{margin:6px 0;padding-left:20px;line-height:1.6}.foot{color:#94a3b8;font-size:12px;margin-top:20px}</style></head><body><div class="card"><h1>Weekly Staff Rota</h1><p class="sub">Spice House cafe &middot; ' + esc(week) + ' &middot; Morning 08:00-14:00 &middot; Evening 14:00-20:00</p><div class="banner">' + banner[0] + '</div><table><tr><th>Day</th><th>Morning (08:00-14:00)</th><th>Evening (14:00-20:00)</th></tr>' + rows + '</table><h2>Hours per person</h2><table><tr><th>Staff</th><th>Shifts</th><th>Hours</th></tr>' + hoursRows + '</table><h2>Checks</h2><ul>' + issueList + '</ul>' + (notesLine ? '<p><b>Planner notes:</b> ' + esc(notesLine) + '</p>' : '') + '<p class="foot">Rota by AI Staff Rota Builder - availability, max hours and rest checked deterministically.</p></div></body></html>';
return [{json: {html, verdict, week, issues, rota: finalRota}}];"""})

node("Respond — Rota Document", "n8n-nodes-base.respondToWebhook", 1.1, 2600, 320, {
    "respondWith": "text",
    "responseBody": "={{ $json.html }}",
    "options": {"responseHeaders": {"entries": [
        {"name": "Content-Type", "value": "text/html; charset=utf-8"}]}}})

node("Groq Chat Model", "@n8n/n8n-nodes-langchain.lmChatGroq", 1, 1300, 80, {
    "model": "openai/gpt-oss-120b",
    "options": {"temperature": 0.3, "maxTokensToSample": 8000}}, creds=GROQ_CREDS)

order = ["README Note", "Upload Rota Request", "Parse Request",
         "Plan Rota", "Parse Rota JSON", "Check Coverage",
         "Check Conflicts/Overtime", "Route Gaps", "Fix Gaps",
         "Clean Rota", "Greedy Fill", "Build HTML Rota",
         "Respond — Rota Document", "Groq Chat Model"]

connections = {
    "Upload Rota Request": {"main": [[{"index": 0, "node": "Parse Request", "type": "main"}]]},
    "Parse Request": {"main": [[{"index": 0, "node": "Plan Rota", "type": "main"}]]},
    "Plan Rota": {"main": [[{"index": 0, "node": "Parse Rota JSON", "type": "main"}]]},
    "Parse Rota JSON": {"main": [[{"index": 0, "node": "Check Coverage", "type": "main"}]]},
    "Check Coverage": {"main": [[{"index": 0, "node": "Check Conflicts/Overtime", "type": "main"}]]},
    "Check Conflicts/Overtime": {"main": [[{"index": 0, "node": "Route Gaps", "type": "main"}]]},
    "Route Gaps": {"main": [
        [{"index": 0, "node": "Fix Gaps", "type": "main"}],
        [{"index": 0, "node": "Clean Rota", "type": "main"}]]},
    "Fix Gaps": {"main": [[{"index": 0, "node": "Greedy Fill", "type": "main"}]]},
    "Clean Rota": {"main": [[{"index": 0, "node": "Greedy Fill", "type": "main"}]]},
    "Greedy Fill": {"main": [[{"index": 0, "node": "Build HTML Rota", "type": "main"}]]},
    "Build HTML Rota": {"main": [[{"index": 0, "node": "Respond — Rota Document", "type": "main"}]]},
    "Groq Chat Model": {"ai_languageModel": [[
        {"index": 0, "node": "Plan Rota", "type": "ai_languageModel"},
        {"index": 0, "node": "Fix Gaps", "type": "ai_languageModel"}]]},
}

wf = {"active": False, "connections": connections,
      "name": "AI Staff Rota Builder",
      "nodes": [N[n] for n in order],
      "pinData": {}, "settings": {"executionOrder": "v1"}}

out = "/home/hatch/workspace/linkedin/staged/2026-11-26-staff-rota/staff-rota-builder.json"
with open(out, "w") as f:
    json.dump(wf, f, indent=2, ensure_ascii=False)
print("wrote", out, "nodes:", len(wf["nodes"]))
