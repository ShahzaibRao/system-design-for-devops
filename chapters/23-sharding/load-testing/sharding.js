// Chapter 23 k6 — stress-testing VM se chalao.
// Imaandari wali baat: sharding ka asal naap distribution
// hai (getShardDistribution, chunk counts), jo mongosh se
// hota hai — k6 MongoDB protocol nahi bolta. Ye script us
// waqt ka hai jab app ko mongos par le jao (migration wala
// qadam, is chapter ke baad ka kaam): wahi feed test rs0
// URI par aur mongos URI par, avg/p90/p95/req-s/error-rate
// dono taraf, cache OFF. Tab tak ye script tayyar rakha hai.
//   k6 run -e BASE_URL=http://<app-ip>:8000 load-testing/sharding.js
import http from 'k6/http';
import { check, sleep } from 'k6';
export const options = {
  stages: [{duration:'30s',target:10},{duration:'1m',target:10},{duration:'30s',target:0}],
  thresholds: {
    'http_req_duration{endpoint:global_feed}': ['p(90)<300','p(95)<500'],
    http_req_failed: ['rate<0.01'],
  },
};
const BASE = __ENV.BASE_URL || 'http://127.0.0.1:8000';
export default function () {
  const res = http.get(BASE + '/api/v1/feed?limit=20',
    {tags:{endpoint:'global_feed'}});
  check(res, {'feed 200': (r) => r.status === 200});
  sleep(1);
}
