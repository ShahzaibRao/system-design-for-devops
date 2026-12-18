import http from 'k6/http';
import { check, sleep } from 'k6';
import { Counter } from 'k6/metrics';

// Login attack: aik hi username par baar baar ghalat password.
// Ye wohi hai jo credential stuffing / brute force mein hota hai,
// bas yahan hamla apni hi app par, apnay hi test user par hai.
//
// Do dafa chalao, wahi script, wahi numbers:
//   1. App RATE_LIMIT_ENABLED=false par  -> baseline, koi rok nahi
//   2. App RATE_LIMIT_ENABLED=true par   -> login-attack-after.js
// Farq hi saboot hai. Script badal kar farq lao ge to saboot nahi,
// dhoka ho ga.
//
// BASE_URL env se aata hai. Recording topology mein k6 alag
// stress-testing server par chalta hai aur BASE_URL app-server ka
// private IP hota hai, jaise http://172.31.24.99:8000.
const BASE_URL = __ENV.BASE_URL || 'http://127.0.0.1:8000';
const USERNAME = __ENV.USERNAME || 'loadtest7_victim';
// Ghalat password jaan boojh kar. Asal password ye nahi hai.
const WRONG_PASSWORD = __ENV.WRONG_PASSWORD || 'wrong-password-guess';

// Status ki ginti summary mein saaf dikhe, taake 401 kitne aur
// 429 kitne, ye andazay se na bolna pare.
const status401 = new Counter('status_401');
const status429 = new Counter('status_429');
const statusOther = new Counter('status_other');

export const options = __ENV.DURATION
  ? { vus: Number(__ENV.VUS || 10), duration: __ENV.DURATION }
  : { vus: Number(__ENV.VUS || 10), iterations: Number(__ENV.ITERATIONS || 100), maxDuration: '120s' };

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
    'detail present': (r) => !!r.json().detail,
  });
  sleep(Number(__ENV.SLEEP || 0));
}
