// Chapter 11 k6 — stress-testing VM se. Cookie session flow:
// setup mein login (cookie jar khud sambhalta hai), phir /me+feed.
// Before/after: Ch10 Bearer /me vs Ch11 cookie /me — dono ka
// avg/p90/p95/req-s/error-rate compare karo, patch ki qeemat naapo.
//   k6 run -e BASE_URL=http://<app-ip>:8000 -e USERNAME=<t> -e PASSWORD=<t> load-testing/session-cookie.js
import http from 'k6/http';
import { check, sleep } from 'k6';
export const options = {
  stages: [{duration:'30s',target:10},{duration:'1m',target:25},{duration:'30s',target:0}],
  thresholds: {
    'http_req_duration{endpoint:me}': ['p(90)<100','p(95)<200'],
    'http_req_duration{endpoint:feed}': ['p(90)<200','p(95)<300'],
    http_req_failed: ['rate<0.01'],
  },
};
const BASE = __ENV.BASE_URL || 'http://127.0.0.1:8000';
export function setup() {
  const jar = http.cookieJar();
  const res = http.post(BASE + '/api/v1/auth/login',
    JSON.stringify({username: __ENV.USERNAME, password: __ENV.PASSWORD}),
    {headers:{'Content-Type':'application/json'}, tags:{endpoint:'login'}});
  check(res, {'login 200': (r) => r.status === 200});
  return {};
}
export default function () {
  const me = http.get(BASE + '/api/v1/auth/me', {tags:{endpoint:'me'}});
  check(me, {'me 200': (r) => r.status === 200});
  const feed = http.get(BASE + '/api/v1/feed', {tags:{endpoint:'feed'}});
  check(feed, {'feed 200': (r) => r.status === 200});
  sleep(1);
}
