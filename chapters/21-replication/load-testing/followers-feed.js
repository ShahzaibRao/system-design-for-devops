// Chapter 19 k6 — stress-testing VM se chalao.
// Maqsad: followed feed (pull fan-out) ki qeemat naapo.
// Before/after design: pehle cache off par followed feed,
// phir cache on par wahi (MISS phir HIT). Global feed se
// muqabla bhi rakho. avg/p90/p95/req-s/error-rate dono taraf.
//   k6 run -e BASE_URL=http://<app-ip>:8000 -e USERNAME=<alice> \
//     -e PASSWORD=<t> load-testing/followers-feed.js
import http from 'k6/http';
import { check, sleep } from 'k6';
export const options = {
  stages: [{duration:'30s',target:10},{duration:'1m',target:25},{duration:'30s',target:0}],
  thresholds: {
    'http_req_duration{endpoint:following_feed}': ['p(90)<200','p(95)<300'],
    'http_req_duration{endpoint:global_feed}': ['p(90)<200','p(95)<300'],
    http_req_failed: ['rate<0.01'],
  },
};
const BASE = __ENV.BASE_URL || 'http://127.0.0.1:8000';
export function setup() {
  const res = http.post(BASE + '/api/v1/auth/login',
    JSON.stringify({username: __ENV.USERNAME, password: __ENV.PASSWORD}),
    {headers:{'Content-Type':'application/json'}, tags:{endpoint:'login'}});
  check(res, {'login 200': (r) => r.status === 200});
}
export default function () {
  const a = http.get(BASE + '/api/v1/feed/following?limit=20',
    {tags:{endpoint:'following_feed'}});
  check(a, {'following feed 200': (r) => r.status === 200});
  const b = http.get(BASE + '/api/v1/feed?limit=20',
    {tags:{endpoint:'global_feed'}});
  check(b, {'global feed 200': (r) => r.status === 200});
  sleep(1);
}
