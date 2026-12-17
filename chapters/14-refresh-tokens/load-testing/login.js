import http from 'k6/http';
import { check, sleep } from 'k6';

// Login load test. Chapter 7 note: rate limit ON ho to aik hi
// user ke parallel sahi login bhi 429 kha sakte hain — count
// bcrypt se pehle barhta hai, is liye 5 se zyada aik-saath
// koshishein darwazay par ruk jati hain, chahe password sahi ho.
// Ye side effect naap kar README mein likha hai.
// Signup se farq: yahan naya user nahi banta,
// aik hi maujooda user baar baar login karta hai. USERNAME env se
// do — signup load test ke banaye hue users mein se koi aik,
// password wahi jo signup script ne rakha tha.
const BASE_URL = __ENV.BASE_URL || 'http://127.0.0.1:8000';
const USERNAME = __ENV.USERNAME || 'loadtest6_run1_1_0';
const PASSWORD = __ENV.PASSWORD || '12345';

export const options = {
  vus: Number(__ENV.VUS || 10),
  iterations: Number(__ENV.ITERATIONS || 100),
  maxDuration: '120s',
};

export default function () {
  const payload = JSON.stringify({
    username: USERNAME,
    password: PASSWORD,
  });
  const res = http.post(`${BASE_URL}/api/v1/auth/login`, payload, {
    headers: { 'Content-Type': 'application/json' },
  });
  check(res, {
    'status is 200': (r) => r.status === 200,
  });
  sleep(0.1);
}
