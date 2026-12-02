// Stage 5's crowd, for k6: honest buyers and one scalper, on one event.
//
//   BASE        where the site answers                             http://p-app:8000
//   EVENT       the event on sale                                  3
//   SECONDS     how long the sale runs                             120
//   RATE        honest buyers a second; each has a card, a device and an address of their own    10
//   SCALP_EVERY one scalper purchase every this many seconds (0: no scalper)                      2
//   ACCOUNTS    the scalper's accounts (emails), used in turn      30
//   CARDS       the scalper's cards, used in turn                  3
//   SLOW_EVERY  a second, slow scalper: one purchase every this many seconds, with one card (0: none)   0
//   START       the honest buyers' numbers start here (so that two runs do not share buyers)              1
//
// A buyer: opens the event, reads the seat map, holds a free seat, pays. The scalper's purchases are the same
// steps; only who pays differs. The app's own limit of four tickets per buyer and event still holds: the scalper
// stays under it by using many accounts.
import http from 'k6/http';
import { sleep } from 'k6';
import { Counter } from 'k6/metrics';
import exec from 'k6/execution';

const BASE = __ENV.BASE || 'http://p-app:8000';
const EVENT = __ENV.EVENT || '3';
const SECONDS = Number(__ENV.SECONDS || 120);
const RATE = Number(__ENV.RATE || 10);
const SCALP_EVERY = Number(__ENV.SCALP_EVERY || 2);
const ACCOUNTS = Number(__ENV.ACCOUNTS || 30);
const CARDS = Number(__ENV.CARDS || 3);
const SLOW_EVERY = Number(__ENV.SLOW_EVERY || 0);
const START = Number(__ENV.START || 1);

const honestBought = new Counter('honest_tickets_bought');
const scalperBought = new Counter('scalper_tickets_bought');
const slowBought = new Counter('slow_scalper_tickets_bought');
const refused = new Counter('purchases_refused');

http.setResponseCallback(http.expectedStatuses({ min: 200, max: 299 }, 402, 403, 409));

const scenarios = {
  honest: { executor: 'constant-arrival-rate', rate: RATE, timeUnit: '1s', duration: `${SECONDS}s`,
            preAllocatedVUs: 50, maxVUs: 300, exec: 'honest' },
};
if (SCALP_EVERY > 0) {
  scenarios.scalper = { executor: 'constant-arrival-rate', rate: 1, timeUnit: `${SCALP_EVERY}s`,
                        duration: `${SECONDS}s`, preAllocatedVUs: 5, maxVUs: 20, exec: 'scalper' };
}
if (SLOW_EVERY > 0) {
  scenarios.slow = { executor: 'constant-arrival-rate', rate: 1, timeUnit: `${SLOW_EVERY}s`,
                     duration: `${SECONDS}s`, preAllocatedVUs: 2, maxVUs: 5, exec: 'slow' };
}
export const options = { scenarios, summaryTrendStats: ['med', 'p(95)', 'max'] };

function freeSeat(res) {
  if (res.status !== 200) return null;
  const seats = res.json('seats');
  for (let i = 0; i < 50; i++) {
    const n = Math.floor(Math.random() * seats.length);
    if (seats[n] === 'f') return n + 1;
  }
  return null;
}

// One purchase. Returns true when the ticket was bought.
function buy(who) {
  const json = { headers: { 'Content-Type': 'application/json' }, timeout: '10s' };
  http.get(`${BASE}/events/${EVENT}`, { tags: { name: 'page' } });
  for (let attempt = 0; attempt < 5; attempt++) {
    const seat = freeSeat(http.get(`${BASE}/events/${EVENT}/seats`, { tags: { name: 'seats' } }));
    if (seat === null) { sleep(0.5); continue; }
    const hold = http.post(`${BASE}/events/${EVENT}/hold`, JSON.stringify({ seat }),
      Object.assign({ tags: { name: 'hold' } }, json));
    if (hold.status !== 200) continue;
    const pay = http.post(`${BASE}/checkout`, JSON.stringify(who), Object.assign({ tags: { name: 'checkout' } }, json));
    if (pay.status === 200) return true;
    if (pay.status === 403) { refused.add(1); return false; }
  }
  return false;
}

function pad(n) { return String(n).padStart(6, '0'); }

export function honest() {
  const n = pad(START + exec.scenario.iterationInTest);
  if (buy({ email: `buyer-${n}@example.com`, card: `card_${n}`, device: `dev_${n}`, addr: `addr_${n}` })) {
    honestBought.add(1);
  }
}

export function scalper() {
  const i = exec.scenario.iterationInTest;
  const account = String((i % ACCOUNTS) + 1).padStart(3, '0');
  const card = (i % CARDS) + 1;
  if (buy({ email: `resale-${account}@example.net`, card: `card_s${card}`, device: `dev_s${(i % 2) + 1}`,
            addr: 'addr_s1' })) {
    scalperBought.add(1);
  }
}

export function slow() {
  const i = exec.scenario.iterationInTest;
  const account = String((i % 10) + 1).padStart(3, '0');
  if (buy({ email: `quiet-${account}@example.org`, card: 'card_q1', device: 'dev_q1', addr: 'addr_q1' })) {
    slowBought.add(1);
  }
}
