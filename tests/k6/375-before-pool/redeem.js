import http from 'k6/http';
import encoding from 'k6/encoding';
import exec from 'k6/execution';
import { Counter, Trend } from 'k6/metrics';

const stageSeconds = Number(__ENV.STAGE_SECONDS || '60');
const rates = (__ENV.RATES || '30,45,60').split(',').map(Number);
const prefix = __ENV.VOUCHER_PREFIX || 'peak';
const firstCode = Number(__ENV.FIRST_CODE || '6501');

if (!Number.isInteger(stageSeconds) || stageSeconds < 1 ||
    rates.some((rate) => !Number.isInteger(rate) || rate < 1)) {
  throw new Error('RATES and STAGE_SECONDS must be positive integers');
}

let nextOffset = 0;
const stages = rates.map((rate, index) => {
  const stage = {
    name: 'step' + (index + 1) + '_rps' + rate,
    rate,
    start: index * (stageSeconds + 5),
    offset: nextOffset,
  };
  nextOffset += rate * stageSeconds + 1;
  return stage;
});
const stageByName = Object.fromEntries(stages.map((stage) => [stage.name, stage]));
const metrics = Object.fromEntries(stages.map((stage) => [stage.name, {
  requests: new Counter('redeem_requests_' + stage.name),
  redeemed: new Counter('redeem_success_' + stage.name),
  reused: new Counter('redeem_reused_' + stage.name),
  latency: new Trend('redeem_latency_' + stage.name, true),
}]));

export const options = {
  summaryTrendStats: ['p(95)'],
  scenarios: Object.fromEntries(stages.map((stage) => [stage.name, {
    executor: 'constant-arrival-rate',
    rate: stage.rate,
    timeUnit: '1s',
    duration: stageSeconds + 's',
    startTime: stage.start + 's',
    preAllocatedVUs: 60,
    maxVUs: 450,
    gracefulStop: '5s',
  }])),
};

const baseURL = 'http://popup-qr.default.svc.cluster.local:8000';

function headers() {
  return {
    Authorization: 'Basic ' + encoding.b64encode('staff:' + __ENV.STAFF_PASSWORD),
    'Content-Type': 'application/json',
  };
}

export function setup() {
  if (!__ENV.STAFF_PASSWORD) throw new Error('Missing staff credential');
  if (!['smoke', 'dist130', 'surge375', 'base', 'peak', 'seed'].includes(prefix) ||
      !Number.isInteger(firstCode) || firstCode < 1 || firstCode + nextOffset - 1 > 22501) {
    throw new Error('Use a reserved test code range');
  }
  if (http.get(baseURL + '/api/summary', { headers: headers(), timeout: '5s' }).status !== 200) {
    throw new Error('App, database, or staff authentication failed during preflight');
  }
}

export default function () {
  const stage = stageByName[exec.scenario.name];
  const meter = metrics[stage.name];
  const iteration = exec.scenario.iterationInTest;
  if (iteration === 0) {
    console.log('Stage ' + stage.name + ' started at ' + new Date().toISOString());
  }
  const code = prefix + '-' + String(firstCode + stage.offset + iteration).padStart(6, '0');
  if (iteration > stage.rate * stageSeconds) {
    exec.test.abort('Scheduled iterations exceeded the reserved code range');
  }
  const response = http.post(baseURL + '/api/redeem', JSON.stringify({ code }), {
    headers: headers(),
    timeout: '4s',
  });
  let result;
  if (response.status === 200) {
    try {
      result = response.json('result');
    } catch {
      result = undefined;
    }
  }
  meter.requests.add(1);
  meter.redeemed.add(result === 'redeemed' ? 1 : 0);
  meter.reused.add(result === 'already_redeemed' ? 1 : 0);
  meter.latency.add(response.timings.duration);
}

export function handleSummary(data) {
  const count = (key) => data.metrics[key]?.values.count ?? 0;
  const rows = stages.map((stage) => {
    const name = stage.name;
    const requests = count('redeem_requests_' + name);
    const successful = count('redeem_success_' + name);
    return {
      stage: name,
      target_rps: stage.rate,
      window_seconds: stageSeconds,
      requests,
      observed_rps: requests / stageSeconds,
      redeemed: successful,
      already_redeemed: count('redeem_reused_' + name),
      failed_pct: requests ? 100 * (requests - successful) / requests : null,
      p95_ms: data.metrics['redeem_latency_' + name]?.values['p(95)'] ?? null,
    };
  });
  return { stdout: JSON.stringify({ stages: rows, dropped_iterations: count('dropped_iterations') }, null, 2) + '\n' };
}
