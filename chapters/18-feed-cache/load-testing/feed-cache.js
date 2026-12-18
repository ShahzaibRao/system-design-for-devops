// Chapter 18 k6 — stress-testing VM se chalao.
// Maqsad: cache HIT ki qeemat naapo. Before/after design:
// pehle FEED_CACHE_ENABLED=false par wahi feed load, phir
// cache on par wahi load (pehli request MISS, baaki HIT).
// Dono taraf avg/p90/p95/req-s/error-rate, X-Cache header
// se HIT/MISS gin kar report karo.
//   k6 run -e BASE_URL=http://<app-ip>:8000 load-testing/feed-cache.js
import http from 'k6/http';
import { check, sleep } from 'k6';
import { Counter } from 'k6/metrics';
const hits=new Counter('cache_hit'); const misses=new Counter('cache_miss');
export const options = { vus: Number(__ENV.VUS || 50), duration: __ENV.DURATION || '30s' };
const BASE = __ENV.BASE_URL || 'http://127.0.0.1:8000';
export default function () {
  const res = http.get(BASE + '/api/v1/feed?limit=20',
    {tags:{endpoint:'feed'}});
  if ((res.headers['X-Cache']||'').includes('HIT')) hits.add(1); else misses.add(1);
  check(res, {'feed 200': (r) => r.status === 200});
  sleep(Number(__ENV.SLEEP || 0));
}
