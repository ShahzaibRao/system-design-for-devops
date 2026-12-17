// Chapter 14 k6 — stress-testing VM se chalao.
// Maqsad: refresh endpoint ka bojh naapo (rotation = 2 delete
// + 2 insert + used insert). Har VU apna login karta hai kyunke
// refresh token rotate hota hai — shared token par doosra VU
// reuse detection gira de ga aur sab revoke ho jaye ga. Ye
// khud aik sabak hai: rotation walay system mein token share
// nahi hota.
// Before/after: Ch13 app mein ye endpoint hai hi nahi (404);
// asal comparison refresh vs login hai — login bcrypt ~300ms,
// refresh baghair bcrypt kitna sasta hai, numbers mein dikhao.
//   k6 run -e BASE_URL=http://<app-ip>:8000 -e USERNAME=<t> \
//     -e PASSWORD=<t> load-testing/refresh.js
import http from 'k6/http';
import { check, sleep } from 'k6';
export const options = {
  stages: [{duration:'30s',target:5},{duration:'1m',target:10},{duration:'30s',target:0}],
  thresholds: {
    'http_req_duration{endpoint:refresh}': ['p(90)<100','p(95)<200'],
    http_req_failed: ['rate<0.01'],
  },
};
const BASE = __ENV.BASE_URL || 'http://127.0.0.1:8000';
export default function () {
  // Har iteration apna login: rotation ki wajah se refresh
  // token aik hi dafa chalta hai.
  const login = http.post(BASE + '/api/v1/auth/login',
    JSON.stringify({username: __ENV.USERNAME, password: __ENV.PASSWORD}),
    {headers:{'Content-Type':'application/json'}, tags:{endpoint:'login'}});
  check(login, {'login 200': (r) => r.status === 200});
  const jar = http.cookieJar();
  const cookies = jar.cookiesForURL(BASE + '/api/v1/auth/refresh');
  const csrf = cookies['csrf_token'][0];
  const res = http.post(BASE + '/api/v1/auth/refresh', '{}',
    {headers:{'Content-Type':'application/json','X-CSRF-Token':csrf},
     tags:{endpoint:'refresh'}});
  check(res, {'refresh 200': (r) => r.status === 200});
  sleep(1);
}
