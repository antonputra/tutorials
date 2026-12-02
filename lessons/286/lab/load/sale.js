// The crowd on a sale day, for k6. Every buyer wants one seat and tries until the place is sold out.
//
//   BASE      where the site answers          http://localhost:8080
//   EVENT     which event is on sale          1
//   BUYERS    how many people want a ticket   500
//   ARRIVE    they all arrive within this many seconds   10
//   VIEWS     seat maps asked for each second by people who only look   0
//   WATCH     for how many seconds they keep looking      60
//   PATIENCE  how long a buyer waits for one answer       10s
//   RATE      new buyers a second. When set, buyers arrive at this steady rate (and ARRIVE is not used)
//   WAITING   with RATE: how many buyers the tool keeps waiting at most. A buyer who arrives beyond that is
//             dropped and counted (3000). LOOKING is the same for people who only look (1500). Each one
//             waiting costs the crowd tool's computer about 1.4 MB
//   EVENTS    several events on sale at once, as 4,5,6,7: each new buyer takes the next one in turn (EVENT is not used)
//   LOOK      1: a buyer who has paid opens "my tickets" at once, and again every half second until the new
//             ticket is there (for at most 30 seconds)
//   REPORTS   promoters who keep the sales report open: each asks for it again REPORT_EVERY seconds (5) after
//             the answer, for WATCH seconds
import http from 'k6/http';
import { sleep } from 'k6';
import { Counter, Trend } from 'k6/metrics';
import exec from 'k6/execution';

const BASE = __ENV.BASE || 'http://localhost:8080';
const EVENT = __ENV.EVENT || '1';
const BUYERS = Number(__ENV.BUYERS || 500);
const ARRIVE = Number(__ENV.ARRIVE || 10);
const VIEWS = Number(__ENV.VIEWS || 0);
const WATCH = Number(__ENV.WATCH || 60);
const TRIES = Number(__ENV.TRIES || 30);
const PATIENCE = __ENV.PATIENCE || '10s';
const EVENTS = (__ENV.EVENTS || EVENT).split(',');
const LOOK = __ENV.LOOK === '1';
const REPORTS = Number(__ENV.REPORTS || 0);
const WAITING = Number(__ENV.WAITING || 3000);
const LOOKING = Number(__ENV.LOOKING || 1500);
const REPORT_EVERY = Number(__ENV.REPORT_EVERY || 5);

const bought = new Counter('tickets_bought');
const soldOut = new Counter('buyers_who_found_it_sold_out');
const gaveUp = new Counter('buyers_who_gave_up');
const seatTaken = new Counter('answers_seat_taken');
const cartEmpty = new Counter('answers_cart_empty');
const seatLost = new Counter('answers_seat_lost_and_refunded');
const serverErrors = new Counter('answers_5xx');
const noAnswer = new Counter('requests_with_no_answer');
const looked = new Counter('buyers_who_looked_for_their_ticket');
const notThere = new Counter('buyers_whose_ticket_was_not_there_at_first');
const neverThere = new Counter('buyers_whose_ticket_never_showed_in_30s');
const showedAfter = new Trend('seconds_until_a_missing_ticket_showed');
const reportsGiven = new Counter('reports_answered');
const reportsFailed = new Counter('reports_not_answered');

// "That seat is taken" and "your cart is empty" are answers, not failures of the site.
http.setResponseCallback(http.expectedStatuses({ min: 200, max: 299 }, 402, 403, 409));

const RATE = Number(__ENV.RATE || 0);

// A small sale: every buyer is one virtual user, and they all arrive within ARRIVE seconds.
// A big sale: buyers arrive at a steady RATE, and k6 reuses its virtual users for the next buyer.
const scenarios = RATE > 0
  ? { buyers: { executor: 'constant-arrival-rate', rate: RATE, timeUnit: '1s',
                duration: `${Math.ceil(BUYERS / RATE)}s`, preAllocatedVUs: Math.min(BUYERS, 600, WAITING),
                maxVUs: Math.min(BUYERS, WAITING), gracefulStop: '5m', exec: 'buyer' } }
  : { buyers: { executor: 'per-vu-iterations', vus: BUYERS, iterations: 1, maxDuration: '15m', exec: 'buyer' } };
if (REPORTS > 0) {
  scenarios.promoters = { executor: 'constant-vus', vus: REPORTS, duration: `${WATCH}s`, exec: 'promoter' };
}
if (VIEWS > 0) {
  // People keep opening the page whether the site is fast or slow, so this is a rate, not a loop.
  scenarios.watchers = { executor: 'constant-arrival-rate', rate: VIEWS, timeUnit: '1s', duration: `${WATCH}s`,
                         preAllocatedVUs: Math.min(200, LOOKING), maxVUs: LOOKING, exec: 'watcher' };
}

export const options = {
  scenarios,
  // Naming a tag here makes k6 print its numbers in the summary. The limits are wide on purpose.
  thresholds: {
    'http_req_duration{name:page}': ['max>=0'],
    'http_req_duration{name:seats}': ['max>=0'],
    'http_req_duration{name:hold}': ['max>=0'],
    'http_req_duration{name:checkout}': ['max>=0'],
    ...(LOOK ? { 'http_req_duration{name:tickets}': ['max>=0'] } : {}),
    ...(REPORTS > 0 ? { 'http_req_duration{name:report}': ['max>=0'] } : {}),
  },
  summaryTrendStats: ['med', 'p(95)', 'p(99)', 'max'],
};

function note(res) {
  if (res.status === 0) noAnswer.add(1);
  else if (res.status >= 500) serverErrors.add(1);
}

// One free seat of a seat map, picked at random. null: no seat map came. 0: the place is sold out.
// While many seats are free, trying a few seats at random finds a free one without reading the whole map,
// which keeps the crowd tool light on a stadium's 60,000 seats. The choice is the same either way: every
// free seat is as likely as any other.
function pickFreeSeat(res) {
  if (res.status !== 200) return null;
  const seats = res.json('seats');
  for (let i = 0; i < 20; i++) {
    const n = Math.floor(Math.random() * seats.length);
    if (seats[n] === 'f') return n + 1;
  }
  const free = [];
  for (let i = 0; i < seats.length; i++) if (seats[i] === 'f') free.push(i + 1);
  return free.length === 0 ? 0 : free[Math.floor(Math.random() * free.length)];
}

// A buyer who has just paid opens "my tickets". Is the new ticket there?
function lookForTicket(email, order) {
  looked.add(1);
  const started = Date.now();
  for (let look = 1; ; look++) {
    const res = http.get(`${BASE}/tickets?email=${email}`, { tags: { name: 'tickets' }, timeout: PATIENCE });
    note(res);
    if (res.status === 200 && res.json('tickets').some((t) => t.order === order)) {
      if (look > 1) showedAfter.add((Date.now() - started) / 1000);
      return;
    }
    if (look === 1) notThere.add(1);
    if (Date.now() - started > 30000) { neverThere.add(1); return; }
    sleep(0.5);
  }
}

export function buyer() {
  if (RATE === 0) sleep(Math.random() * ARRIVE);
  const EVENT = EVENTS[exec.scenario.iterationInTest % EVENTS.length];
  note(http.get(`${BASE}/events/${EVENT}`, { tags: { name: 'page' }, timeout: PATIENCE }));
  // Who is buying: an email address, and one card, one device and one address per buyer, as made-up tokens.
  const n = String(exec.scenario.iterationInTest + 1).padStart(6, '0');
  const email = `buyer-${n}@example.com`;
  const who = JSON.stringify({ email, card: `card_${n}`, device: `dev_${n}`, addr: `addr_${n}` });
  const json = { headers: { 'Content-Type': 'application/json' }, timeout: PATIENCE };
  for (let attempt = 0; attempt < TRIES; attempt++) {
    const map = http.get(`${BASE}/events/${EVENT}/seats`, { tags: { name: 'seats' }, timeout: PATIENCE });
    note(map);
    const seat = pickFreeSeat(map);
    if (seat === null) { sleep(1); continue; }
    if (seat === 0) { soldOut.add(1); return; }
    sleep(0.2 + Math.random() * 0.6);   // the buyer looks at the map and picks
    const hold = http.post(`${BASE}/events/${EVENT}/hold`, JSON.stringify({ seat }),
      Object.assign({ tags: { name: 'hold' } }, json));
    note(hold);
    if (hold.status === 409) { seatTaken.add(1); continue; }
    if (hold.status !== 200) { sleep(1); continue; }
    sleep(0.2 + Math.random() * 0.6);   // the buyer types an email address
    const pay = http.post(`${BASE}/checkout`, who,
      Object.assign({ tags: { name: 'checkout' } }, json));
    note(pay);
    if (pay.status === 200) {
      bought.add(1);
      if (LOOK) lookForTicket(email, pay.json('order'));
      return;
    }
    if (pay.status === 409) {
      const why = pay.json('error');
      if (why === 'cart_empty') cartEmpty.add(1); else if (why === 'seat_lost') seatLost.add(1); else seatTaken.add(1);
      continue;
    }
    sleep(1);
  }
  gaveUp.add(1);
}

export function watcher() {
  const event = EVENTS[exec.scenario.iterationInTest % EVENTS.length];
  note(http.get(`${BASE}/events/${event}/seats`,
    { tags: { name: 'seats' }, timeout: PATIENCE, responseType: 'none' }));
}

// A promoter keeps the sales report open, and it loads again a few seconds after each answer.
export function promoter() {
  const res = http.get(`${BASE}/reports/sales`, { tags: { name: 'report' }, timeout: '30s', responseType: 'none' });
  note(res);
  if (res.status === 200) reportsGiven.add(1); else reportsFailed.add(1);
  sleep(REPORT_EVERY);
}
