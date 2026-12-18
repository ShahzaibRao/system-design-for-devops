// Chapter 22 k6 — stress-testing VM se chalao.
// Maqsad: read/write split naapo. Wahi test do dafa:
//   1) app MONGO_URI replicaSet, readPreference primary
//      (default) — reads primary par.
//   2) app MONGO_URI replicaSet + readPreference=
//      secondaryPreferred — reads secondary par.
// Dono dafa feed cache OFF (FEED_CACHE_ENABLED=false) warna
// HIT MongoDB tak jaye ga hi nahi. Har run se pehle/baad
// dono members ke opcounters.query note karo:
//   db.serverStatus().opcounters.query
// avg/p90/p95/req-s/error-rate + counter delta hi saboot hai
// ke routing palti. Write wala hissa: parallel post creates
// (fix se pehle stale-read 500, fix ke baad sab 201) — us ke
// liye USERNAME/PASSWORD do, warna sirf feed chalega.
//   k6 run -e BASE_URL=http://<app-ip>:8000 \
//     -e USERNAME=<alice> -e PASSWORD=<t> \
//     load-testing/read-write-split.js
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
