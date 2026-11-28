import assert from 'node:assert/strict';
import {readFile, writeFile} from 'node:fs/promises';
import {startPolling} from '../dashboard/src/polling.js';
import {runtimeState, podState, recentContacts, messageInMotion, liveOpacity, LIVE_CONTACT_MS, MESSAGE_MOTION_MS} from '../dashboard/src/model.js';

const EVENTS = ['hide', 'show', 'tick', 'resolve-old', 'resolve-new', 'reject-old', 'stop'];
const BOUND = 5;
const flush = () => new Promise(resolve => setImmediate(resolve));

class Specification {
 constructor(hidden) {
  this.hidden = hidden; this.stopped = false; this.timer = false;
  this.requests = []; this.values = []; this.errors = []; this.pauses = hidden ? 1 : 0;
  if (!hidden) this.request();
 }
 request() { this.requests.push({pending:true, eligible:true, aborted:false}); }
 step(event) {
  if (event === 'hide' || event === 'show') {
   this.hidden = event === 'hide';
   if (this.stopped) return;
   this.timer = false; this.pauses++;
   for (const request of this.requests) request.eligible = false;
   if (this.requests.length) this.requests.at(-1).aborted = true;
   if (!this.hidden) this.request();
  } else if (event === 'stop') {
   this.stopped = true; this.timer = false;
   for (const request of this.requests) request.eligible = false;
   if (this.requests.length) this.requests.at(-1).aborted = true;
  } else if (event === 'tick') {
   const ready = this.timer;
   this.timer = false;
   if (ready && !this.hidden && !this.stopped) this.request();
  } else {
   const indices = this.requests.flatMap((request, index) => request.pending ? [index] : []);
   const id = event === 'resolve-new' ? indices.at(-1) : indices[0];
   if (id === undefined) return;
   const request = this.requests[id]; request.pending = false;
   if (request.eligible && !this.stopped) {
    (event === 'reject-old' ? this.errors : this.values).push(id);
    this.timer = !this.hidden;
   }
  }
 }
}

async function replay(implementation, hidden, trace) {
 const spec = new Specification(hidden), page = new EventTarget(); page.hidden = hidden;
 const timers = new Map(), requests = [], values = [], errors = [];
 let serial = 0, pauses = 0;
 const clock = {setTimeout:fn => {timers.set(++serial, fn); return serial;}, clearTimeout:id => timers.delete(id)};
 const stop = implementation({page, clock, interval:1, onValue:id => values.push(id),
  onError:id => errors.push(id), onPause:() => pauses++,
  task:signal => new Promise((resolve, reject) => requests.push({signal, resolve, reject, pending:true}))});
 function compare() {
  assert.equal(requests.length, spec.requests.length, 'request count');
  assert.deepEqual(values, spec.values, 'accepted responses');
  assert.deepEqual(errors, spec.errors, 'accepted errors');
  assert.equal(pauses, spec.pauses, 'evidence invalidation');
  assert.equal(timers.size, Number(spec.timer), 'scheduled timers');
  assert.deepEqual(requests.map(r => r.signal.aborted), spec.requests.map(r => r.aborted), 'cancellation');
  assert(requests.filter(r => r.pending && !r.signal.aborted).length <= 1, 'overlapping uncancelled requests');
 }
 try {
  compare();
  for (const event of trace) {
   spec.step(event);
   if (event === 'hide' || event === 'show') {
    page.hidden = event === 'hide'; page.dispatchEvent(new Event('visibilitychange'));
   } else if (event === 'stop') stop();
   else if (event === 'tick') {
    const ready = [...timers.values()]; timers.clear(); ready.forEach(fn => fn());
   } else {
    const indices = requests.flatMap((request, index) => request.pending ? [index] : []);
    const id = event === 'resolve-new' ? indices.at(-1) : indices[0];
    if (id !== undefined) {
     requests[id].pending = false;
     requests[id][event === 'reject-old' ? 'reject' : 'resolve'](id);
    }
   }
   await flush(); compare();
  }
 } finally { stop(); }
}

async function explore(implementation) {
 let traces = [[]], checked = 0;
 for (let depth = 0; depth <= BOUND; depth++) {
  for (const trace of traces) for (const hidden of [false, true]) {
   try { await replay(implementation, hidden, trace); checked++; }
   catch (error) { return {status:'failed', checked, counterexample:{initial_hidden:hidden, trace, violation:error.message}}; }
  }
  if (depth < BOUND) traces = traces.flatMap(trace => EVENTS.map(event => [...trace, event]));
 }
 return {status:'passed', checked};
}

function evidenceContracts() {
 let checked = 0;
 const now = Date.parse('2026-01-01T00:00:00Z');
 for (const freshness of ['fresh', 'stale', 'future', 'unknown', undefined]) {
  for (const state of ['active', 'idle', 'systemError', 'unknown', 'notLoaded', undefined]) {
   const actual = runtimeState({runtime:{freshness, state}});
   assert.equal(actual, freshness === 'fresh' && ['active', 'idle', 'systemError'].includes(state) ? state : 'unknown');
   checked++;
  }
 }
 for (const age of [-10001, -10000, 0, 15000, 15001]) for (const connection of ['connected', 'connecting', 'disconnected']) {
  for (const state of ['active', 'idle', 'setup', 'unknown', 'invalid']) {
   const snapshot = {generated_at:new Date(now-age).toISOString(), status:{state}};
   const allowed = connection === 'connected' && age >= -10000 && age <= 15000 && state !== 'invalid';
   assert.equal(podState(snapshot, connection, now).state, allowed ? state : 'unknown'); checked++;
  }
 }
 for (const age of [-1, 0, 7999, 8000, 11999, 12000, 89999, 90000]) for (const available of [false, true]) {
  for (const basis of ['observed_local_message', 'reported_handoff', 'unknown']) {
   for (const endpoint of ['b', 'a', 'missing']) {
    const event = {id:'one', source:'fixture', from_agent_id:'a', to_agent_id:endpoint,
     at:new Date(now-age).toISOString(), evidence_basis:basis};
    const snapshot = {agents:[{id:'a'}, {id:'b'}], communications:[event, event]};
    const expected = available && basis !== 'unknown' && endpoint === 'b' && age >= 0 && age < LIVE_CONTACT_MS;
    const contacts = recentContacts(snapshot, now, available);
    assert.equal(contacts.length, Number(expected));
    if (expected) {
     assert.equal(contacts[0].events.length, 1);
     assert.equal(messageInMotion(contacts[0].latest, age), age < MESSAGE_MOTION_MS);
     assert.ok(liveOpacity(age) > 0 && liveOpacity(age) <= 1 && (age >= MESSAGE_MOTION_MS || liveOpacity(age) === 1));
    }
    checked++;
   }
  }
 }
 return checked;
}

const result = {method:'bounded exhaustive trace exploration with implementation conformance',
 bounds:{events:EVENTS, max_trace_length:BOUND, initial_visibility:['visible', 'hidden']},
 assumptions:['Serial JavaScript event dispatch and deterministic timer delivery.',
  'Requests may resolve after cancellation, in oldest or newest order.',
  'No proof beyond the trace bound; no browser rendering, network or OS proof.']};
try {
 result.polling = await explore(startPolling);
 assert.equal(result.polling.status, 'passed', JSON.stringify(result.polling.counterexample));
 result.evidence_combinations = evidenceContracts();
 const source = await readFile(new URL('../dashboard/src/polling.js', import.meta.url), 'utf8');
 result.mutation_controls = [];
 for (const [name, original, replacement] of [
  ['accept late responses', 'current===generation&&!stopped', '!stopped'],
  ['poll while initially hidden', 'if(page.hidden)onPause();else poll();', 'poll();'],
 ]) {
  assert(source.includes(original), 'Mutation target changed; review the control');
  let changed = source.replaceAll(original, replacement);
  if(name === 'poll while initially hidden') changed = changed.replace('stopped||page.hidden', 'stopped');
  const mutant = await import('data:text/javascript;base64,' + Buffer.from(changed).toString('base64'));
  const outcome = await explore(mutant.startPolling);
  assert.equal(outcome.status, 'failed', `Control was not detected: ${name}`);
  result.mutation_controls.push({name, counterexample:outcome.counterexample});
 }
 result.status = 'passed';
} catch (error) {
 result.status = 'failed'; result.error = error.message; process.exitCode = 1;
}
const output = process.argv.indexOf('--output');
if (output !== -1) await writeFile(process.argv[output+1], JSON.stringify(result, null, 2)+'\n');
console.log(JSON.stringify(result, null, 2));
