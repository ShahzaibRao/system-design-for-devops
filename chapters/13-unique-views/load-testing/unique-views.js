// Chapter 13 k6 — stress-testing VM se chalao.
// Maqsad: view (Mongo $inc + Redis PFADD) aur feed (20 x
// PFCOUNT) ka bojh naapo. Before/after: Ch12 app (sirf $inc,
// public view) vs Ch13 app (auth + CSRF + PFADD/PFCOUNT) —
// avg/p90/p95/req-s/error-rate dono taraf, farq hi qeemat hai.
//   k6 run -e BASE_URL=http://<app-ip>:8000 -e USERNAME=<t> \
//     -e PASSWORD=<t> -e POST_ID=<id> load-testing/unique-views.js
import http from 'k6/http';
import { check, sleep } from 'k6';
export const options = {
  vus: Number(__ENV.VUS || 50),
  duration: __ENV.DURATION || '30s',
};
const BASE = __ENV.BASE_URL || 'http://127.0.0.1:8000';
export function setup() {
  const res = http.post(BASE + '/api/v1/auth/login',
    JSON.stringify({username: __ENV.USERNAME, password: __ENV.PASSWORD}),
    {headers:{'Content-Type':'application/json'}, tags:{endpoint:'login'}});
  check(res, {'login 200': (r) => r.status === 200});
  const jar = http.cookieJar();
  const cookies = jar.cookiesForURL(BASE + '/');
  return { csrf: cookies['csrf_token'][0], session: cookies['social_lab_session'][0], postId: __ENV.POST_ID };
}
export default function (data) {
  const view = http.post(BASE + '/api/v1/posts/' + data.postId + '/view', '{}',
    {headers:{'Content-Type':'application/json','X-CSRF-Token':data.csrf,'Cookie':'social_lab_session='+data.session+'; csrf_token='+data.csrf},
     tags:{endpoint:'view'}});
  check(view, {'view 200': (r) => r.status === 200});
  const feed = http.get(BASE + '/api/v1/feed', {headers:{'Cookie':'social_lab_session='+data.session+'; csrf_token='+data.csrf}, tags:{endpoint:'feed'}});
  check(feed, {'feed 200': (r) => r.status === 200});
  sleep(Number(__ENV.SLEEP || 0));
}
