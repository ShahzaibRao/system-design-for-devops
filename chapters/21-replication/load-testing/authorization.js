// Chapter 16 k6 — stress-testing VM se chalao.
// Maqsad: ownership check ki qeemat naapo. Before/after:
// OWNER_CHECK_ENABLED=false vs true, ghair-maalik ke DELETE
// attempts (flag off par post mar jaye gi, is liye har
// iteration nayi post banao ya sirf 403 wala rasta naapo —
// script 403 wala rasta naapta hai, post zinda rehti hai).
// avg/p90/p95/req-s/error-rate dono taraf. Note: 403 yahan
// error nahi, hifazat ka jawab hai — check usi ko pass
// maanta hai.
//   k6 run -e BASE_URL=http://<app-ip>:8000 -e USERNAME=<bob> \
//     -e PASSWORD=<t> -e POST_ID=<alice-ki-post> \
//     load-testing/authorization.js
import http from 'k6/http';
import { check, sleep } from 'k6';
export const options = {
  stages: [{duration:'30s',target:10},{duration:'1m',target:25},{duration:'30s',target:0}],
  thresholds: {
    'http_req_duration{endpoint:delete_attempt}': ['p(90)<200','p(95)<300'],
  },
};
const BASE = __ENV.BASE_URL || 'http://127.0.0.1:8000';
export function setup() {
  const res = http.post(BASE + '/api/v1/auth/login',
    JSON.stringify({username: __ENV.USERNAME, password: __ENV.PASSWORD}),
    {headers:{'Content-Type':'application/json'}, tags:{endpoint:'login'}});
  check(res, {'login 200': (r) => r.status === 200});
  const jar = http.cookieJar();
  const cookies = jar.cookiesForURL(BASE + '/');
  return { csrf: cookies['csrf_token'][0], postId: __ENV.POST_ID };
}
export default function (data) {
  const res = http.del(BASE + '/api/v1/posts/' + data.postId, null,
    {headers:{'X-CSRF-Token':data.csrf}, tags:{endpoint:'delete_attempt'}});
  check(res, {'403 not your post': (r) => r.status === 403});
  sleep(1);
}
