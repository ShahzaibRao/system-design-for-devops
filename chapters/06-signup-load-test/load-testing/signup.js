import http from 'k6/http';
import { check, sleep } from 'k6';

// BASE_URL env se aata hai. Recording topology mein k6 alag
// stress-testing server par chalta hai aur BASE_URL app-server ka
// private IP hota hai, jaise http://172.31.24.99:8000.
// Load bhejne wala aur load lene wala aik hi machine par hon to
// dono aik doosray ki CPU khaate hain aur numbers ganday ho jate hain.
const BASE_URL = __ENV.BASE_URL || 'http://127.0.0.1:8000';

// Har iteration ka username unique hai: loadtest6_<RUN_ID>_<VU>_<ITER>.
// Ye zaroori hai. Username dobara istemal karo to signup "username
// taken" par ruk jaye ga aur bcrypt wala asal kaam chale ga hi nahi —
// phir tum signup nahi, sirf inkaar naap rahe ho ge.
// RUN_ID har run par badlo (maslan date +%s), warna doosra run
// pehle run ke naamon se takraye ga.
const RUN_ID = __ENV.RUN_ID || 'run1';

export const options = __ENV.DURATION
  ? { vus: Number(__ENV.VUS || 10), duration: __ENV.DURATION }
  : { vus: Number(__ENV.VUS || 10), iterations: Number(__ENV.ITERATIONS || 150), maxDuration: '120s' };

export default function () {
  const username = `loadtest6_${RUN_ID}_${__VU}_${__ITER}`;
  const payload = JSON.stringify({
    username: username,
    email: `${username}@test.com`,
    password: '12345',
  });
  const res = http.post(`${BASE_URL}/api/v1/auth/signup`, payload, {
    headers: { 'Content-Type': 'application/json' },
  });
  check(res, {
    'status is 201': (r) => r.status === 201,
    'username matches': (r) => r.json().username === username,
  });
  sleep(Number(__ENV.SLEEP || 0));
}
