// Chapter 24 k6 — stress-testing VM se chalao.
// Maqsad: sync vs async like, wahi test dono taraf,
// stepwise ramp: VUS barhao jab tak sync choke kare.
//   1) app KAFKA_LIKES_ENABLED=false (sync Mongo write)
//   2) app KAFKA_LIKES_ENABLED=true + consumer chalta hua
// Har run se pehle post ke liked_by saaf karo, warna
// duplicate like dono taraf no-op ho ga aur naap jhoota
// ho ga. avg/p90/p95/req-s/error-rate dono taraf, phir
// consumer band karke burst: lag exact count
// kafka-consumer-groups --describe se, drain ke baad 0.
//   k6 run -e BASE_URL=http://<app-ip>:8000 -e VUS=50 \
//     -e USERNAME=<alice> -e PASSWORD=<t> -e POST_ID=<id> \
//     load-testing/kafka-likes.js
import http from 'k6/http';
import { check } from 'k6';
export const options = {
  vus: parseInt(__ENV.VUS || '10'),
  duration: __ENV.DURATION || '20s',
  thresholds: { http_req_failed: ['rate<0.05'] },
};
const BASE = __ENV.BASE_URL || 'http://127.0.0.1:8000';
export function setup() {
  const res = http.post(BASE + '/api/v1/auth/login',
    JSON.stringify({username: __ENV.USERNAME, password: __ENV.PASSWORD}),
    {headers:{'Content-Type':'application/json'}, tags:{endpoint:'login'}});
  check(res, {'login 200': (r) => r.status === 200});
  const csrf = res.cookies['csrf_token'][0].value;
  // Session cookie setup se default function tak khud nahi
  // jati: cookie header haath se le jana parta hai.
  const session = res.cookies['social_lab_session'][0].value;
  return {csrf, session};
}
export default function (data) {
  const res = http.post(BASE + '/api/v1/posts/' + __ENV.POST_ID + '/like',
    '{}', {headers:{'Content-Type':'application/json',
      'X-CSRF-Token': data.csrf,
      'Cookie': 'social_lab_session=' + data.session +
        '; csrf_token=' + data.csrf}, tags:{endpoint:'like'}});
  check(res, {'like 200': (r) => r.status === 200});
}
