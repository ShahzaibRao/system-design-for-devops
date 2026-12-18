// Chapter 10 k6 load test — stress-testing VM se chalana hai.
// Session wala flow: login (bcrypt, sust) phir /me + feed
// (token check, tez). Dono ka farq hi is chapter ka number hai:
// login ~300ms, /me kuch ms. avg/p90/p95/req-s/error-rate
// k6 summary se uthao, before/after table mein rakho.
// Chalana (stress VM par):
//   k6 run -e BASE_URL=http://<app-server-private-ip>:8000 \
//     -e USERNAME=<test-user> -e PASSWORD=<test-password> \
//     load-testing/session.js
import http from 'k6/http';
import { check, sleep } from 'k6';

export const options = {
  stages: [
    { duration: '30s', target: 10 },
    { duration: '1m', target: 25 },
    { duration: '30s', target: 0 },
  ],
  thresholds: {
    'http_req_duration{endpoint:me}': ['p(90)<100', 'p(95)<200'],
    'http_req_duration{endpoint:feed}': ['p(90)<200', 'p(95)<300'],
    http_req_failed: ['rate<0.01'],
  },
};

const BASE = __ENV.BASE_URL || 'http://127.0.0.1:8000';

export function setup() {
  const res = http.post(BASE + '/api/v1/auth/login',
    JSON.stringify({ username: __ENV.USERNAME, password: __ENV.PASSWORD }),
    { headers: { 'Content-Type': 'application/json' }, tags: { endpoint: 'login' } });
  check(res, { 'login 200': (r) => r.status === 200 });
  return { token: res.json('token') };
}

export default function (data) {
  const headers = { Authorization: 'Bearer ' + data.token };
  const me = http.get(BASE + '/api/v1/auth/me',
    { headers: headers, tags: { endpoint: 'me' } });
  check(me, { 'me 200': (r) => r.status === 200 });
  const feed = http.get(BASE + '/api/v1/feed', { tags: { endpoint: 'feed' } });
  check(feed, { 'feed 200': (r) => r.status === 200 });
  sleep(1);
}
