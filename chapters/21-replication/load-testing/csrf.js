// Chapter 12 k6 — stress-testing VM se. CSRF header ke saath
// writes ka bojh naapo; before/after Ch11 (baghair CSRF check)
// vs Ch12 (check ke saath) avg/p90/p95/req-s/error-rate compare
// karo — hifazat ki qeemat numbers mein dikhao.
//   k6 run -e BASE_URL=http://<app-ip>:8000 -e USERNAME=<t> -e PASSWORD=<t> load-testing/csrf.js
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
export function setup() {
  const res = http.post(BASE + '/api/v1/auth/login',
    JSON.stringify({username: __ENV.USERNAME, password: __ENV.PASSWORD}),
    {headers:{'Content-Type':'application/json'}, tags:{endpoint:'login'}});
  check(res, {'login 200': (r) => r.status === 200});
  const jar = http.cookieJar();
  const cookies = jar.cookiesForURL(BASE + '/');
  return { csrf: cookies['csrf_token'][0] };
}
export default function (data) {
  const feed = http.get(BASE + '/api/v1/feed', {tags:{endpoint:'feed'}});
  check(feed, {'feed 200': (r) => r.status === 200});
  const post = http.post(BASE + '/api/v1/posts',
    JSON.stringify({content: 'k6 csrf load post'}),
    {headers:{'Content-Type':'application/json','X-CSRF-Token':data.csrf},
     tags:{endpoint:'create_post'}});
  check(post, {'post 201': (r) => r.status === 201});
  sleep(1);
}
