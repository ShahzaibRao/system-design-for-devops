// Chapter 15 k6 — stress-testing VM se chalao.
// Maqsad: CSP middleware ki qeemat naapo. Before/after:
// CSP_ENABLED=false vs true, wahi feed/login bojh,
// avg/p90/p95/req-s/error-rate dono taraf. Header lagana
// aik string hai, farq naap mein ghayab hona chahiye —
// yehi saboot hai ke hifazat muft hai.
//   k6 run -e BASE_URL=http://<app-ip>:8000 load-testing/csp.js
import http from 'k6/http';
import { check, sleep } from 'k6';
export const options = {
  stages: [{duration:'30s',target:10},{duration:'1m',target:25},{duration:'30s',target:0}],
  thresholds: {
    'http_req_duration{endpoint:feed}': ['p(90)<200','p(95)<300'],
    http_req_failed: ['rate<0.01'],
  },
};
const BASE = __ENV.BASE_URL || 'http://127.0.0.1:8000';
export default function () {
  const feed = http.get(BASE + '/api/v1/feed', {tags:{endpoint:'feed'}});
  check(feed, {
    'feed 200': (r) => r.status === 200,
    'csp header hai': (r) => !!r.headers['Content-Security-Policy'],
  });
  const page = http.get(BASE + '/static/feed.html', {tags:{endpoint:'page'}});
  check(page, {'page 200': (r) => r.status === 200});
  sleep(1);
}
