import http from 'k6/http';
import { check, sleep } from 'k6';

// Login load test. Signup se farq: yahan naya user nahi banta,
// aik hi maujooda user baar baar login karta hai. USERNAME env se
// do — signup load test ke banaye hue users mein se koi aik,
// password wahi jo signup script ne rakha tha.
const BASE_URL = __ENV.BASE_URL || 'http://127.0.0.1:8000';
const USERNAME = __ENV.USERNAME || 'loadtest6_run1_1_0';

export const options = {
  vus: Number(__ENV.VUS || 10),
  iterations: Number(__ENV.ITERATIONS || 100),
  maxDuration: '120s',
};

export default function () {
  const payload = JSON.stringify({
    username: USERNAME,
    password: '12345',
  });
  const res = http.post(`${BASE_URL}/api/v1/auth/login`, payload, {
    headers: { 'Content-Type': 'application/json' },
  });
  check(res, {
    'status is 200': (r) => r.status === 200,
  });
  sleep(0.1);
}
