import http from 'k6/http';
import { check, sleep } from 'k6';
import { Counter } from 'k6/metrics';

// Wahi hamla, rate limit ON honay ke baad.
// login-attack.js se sirf aik farq hai: check ab 401 ya 429 dono
// qabool karta hai, kyunke block ke baad 429 hi sahi jawab hai.
// Baaki sab waisa hi hai — 10 VU, 100 iterations, wahi ghalat
// password, wahi sleep. Muqabla tabhi imaandaar hai jab hamla
// bilkul wahi ho, sirf hifazat badli ho.
//
// Umeed: 5 dafa 401 (bcrypt chala, CPU khaya), phir 95 dafa 429
// (darwazay se wapas, CPU bacha). Agar 401 paanch se zyada aayen
// to limit parallel hamlay mein phisal rahi hai — race hai.
const BASE_URL = __ENV.BASE_URL || 'http://127.0.0.1:8000';
const USERNAME = __ENV.USERNAME || 'loadtest7_victim';
const WRONG_PASSWORD = __ENV.WRONG_PASSWORD || 'wrong-password-guess';

const status401 = new Counter('status_401');
const status429 = new Counter('status_429');
const statusOther = new Counter('status_other');

export const options = {
  vus: Number(__ENV.VUS || 10),
  iterations: Number(__ENV.ITERATIONS || 100),
  maxDuration: '120s',
};

export default function () {
  const payload = JSON.stringify({
    username: USERNAME,
    password: WRONG_PASSWORD,
  });
  const res = http.post(`${BASE_URL}/api/v1/auth/login`, payload, {
    headers: { 'Content-Type': 'application/json' },
  });
  if (res.status === 401) status401.add(1);
  else if (res.status === 429) status429.add(1);
  else statusOther.add(1);
  check(res, {
    'status is 401 or 429': (r) => r.status === 401 || r.status === 429,
  });
  sleep(0.05);
}
