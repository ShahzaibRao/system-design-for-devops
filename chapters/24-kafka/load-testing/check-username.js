import http from 'k6/http';
import { check, sleep } from 'k6';

// BASE_URL env se aata hai. Recording topology mein k6 alag
// stress-testing server par chalta hai aur BASE_URL app-server ka
// private IP hota hai, jaise http://172.31.17.215:8000.
// Load bhejne wala aur load lene wala aik hi machine par hon to
// dono aik doosray ki CPU khaate hain aur numbers ganday ho jate hain.
const BASE_URL = __ENV.BASE_URL || 'http://127.0.0.1:8000';

export const options = {
  vus: Number(__ENV.VUS || 10),
  duration: __ENV.DURATION || '30s',
};

export default function () {
  // Asal signup page jaisa mix: 80% khaali naam dhoond rahe hain,
  // 20% liye hue naam takra rahe hain.
  const isHit = Math.random() < 0.2;
  let username;
  let expected;
  if (isHit) {
    const n = 1 + Math.floor(Math.random() * 10000);
    username = 'seeduser' + String(n).padStart(5, '0');
    expected = false;
  } else {
    username = 'miss' + Math.random().toString(36).slice(2, 10);
    expected = true;
  }
  const res = http.get(`${BASE_URL}/api/v1/auth/check-username?username=${username}`);
  check(res, {
    'status is 200': (r) => r.status === 200,
    'available matches expectation': (r) => r.json().available === expected,
  });
  sleep(0.1);
}
