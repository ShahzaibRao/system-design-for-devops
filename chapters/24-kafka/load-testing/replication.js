// Chapter 21 k6 — stress-testing VM se chalao.
// Maqsad: failover ke dauran feed ka haal naapo. Tareeqa:
// pehle ye load chalao, darmiyan mein primary container band
// karo (docker stop social-lab-mongo), phir wapas start karo.
// App purani standalone URI par ho to election ke baad bhi
// 500 aayen ge (Chapter 21 ka sabak); replicaSet URI par ho
// to sirf election window mein ghaltiyan aani chahiye
// (Chapter 22). avg/p90/p95/req-s/error-rate dono haalaton
// mein alag alag note karo. Feed cache band rakho
// (FEED_CACHE_ENABLED=false) warna HIT database ki maut
// chhupa de ga — fleet par yehi hua tha, pehli feed-down
// check cache HIT ki wajah se 200 aayi thi.
//   k6 run -e BASE_URL=http://<app-ip>:8000 load-testing/replication.js
import http from 'k6/http';
import { check, sleep } from 'k6';
export const options = {
  stages: [{duration:'30s',target:10},{duration:'1m',target:10},{duration:'30s',target:0}],
  thresholds: {
    'http_req_duration{endpoint:global_feed}': ['p(90)<500','p(95)<1000'],
  },
};
const BASE = __ENV.BASE_URL || 'http://127.0.0.1:8000';
export default function () {
  const res = http.get(BASE + '/api/v1/feed?limit=20',
    {tags:{endpoint:'global_feed'}});
  check(res, {'feed 200': (r) => r.status === 200});
  sleep(1);
}
