// Chapter 17 k6 — stress-testing VM se chalao.
// Maqsad: gehray page ki qeemat naapo. Before/after design:
// pehle cursor ke baghair page 1 baar baar (purani feed),
// phir cursor ke saath gehray pages (maslan page 50, 100 ke
// cursor setup mein le kar). Dono taraf avg/p90/p95/req-s/
// error-rate. Asal daawa examined docs ka hai (explain),
// k6 us ka latency wala saathi hai.
//   k6 run -e BASE_URL=http://<app-ip>:8000 \
//     -e DEEP_CURSOR=<page-99-ka-next_cursor> \
//     load-testing/cursor-pagination.js
import http from 'k6/http';
import { check, sleep } from 'k6';
export const options = {
  stages: [{duration:'30s',target:10},{duration:'1m',target:25},{duration:'30s',target:0}],
  thresholds: {
    'http_req_duration{endpoint:feed_first}': ['p(90)<200','p(95)<300'],
    'http_req_duration{endpoint:feed_deep}': ['p(90)<200','p(95)<300'],
    http_req_failed: ['rate<0.01'],
  },
};
const BASE = __ENV.BASE_URL || 'http://127.0.0.1:8000';
export default function () {
  const first = http.get(BASE + '/api/v1/feed?limit=20',
    {tags:{endpoint:'feed_first'}});
  check(first, {'first page 200': (r) => r.status === 200});
  if (__ENV.DEEP_CURSOR) {
    const deep = http.get(BASE + '/api/v1/feed?limit=20&cursor=' +
      encodeURIComponent(__ENV.DEEP_CURSOR),
      {tags:{endpoint:'feed_deep'}});
    check(deep, {'deep page 200': (r) => r.status === 200});
  }
  sleep(1);
}
