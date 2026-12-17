// Chapter 9 k6 load test — stress-testing VM se chalana hai,
// app-server ke andar se nahi. App-server par naapay gaye curl
// numbers sirf functional saboot hain; asal load numbers
// (avg, p90, p95, req/s, error rate) yahin se aayen ge jab
// stress VM chalu ho gi.
// Chalana (stress VM par):
//   k6 run -e BASE_URL=http://<app-server-private-ip>:8000 load-testing/feed.js
import http from 'k6/http';
import { check, sleep } from 'k6';

export const options = {
  stages: [
    { duration: '30s', target: 20 },
    { duration: '1m', target: 50 },
    { duration: '30s', target: 0 },
  ],
  thresholds: {
    http_req_duration: ['p(90)<200', 'p(95)<300'],
    http_req_failed: ['rate<0.01'],
  },
};

const BASE = __ENV.BASE_URL || 'http://127.0.0.1:8000';

export default function () {
  const res = http.get(BASE + '/api/v1/feed');
  check(res, { 'feed 200': (r) => r.status === 200 });
  sleep(1);
}
