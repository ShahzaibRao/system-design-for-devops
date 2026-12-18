import http from 'k6/http';
import { check } from 'k6';
// Ye mera stress server hai, yahan main k6 ki command run kar raha hun.
// BASE_URL app wali VM ka private IP hai: http://172.31.24.99:8000
// Mix: 90% khaali (free) naam jo log signup par type karte hain,
// 10% liye hue scaleuser naam. Sleep nahi hai: ye capacity test hai,
// asal choke point dekhna hai ke machine kitne users sambhalti hai.
const BASE_URL = __ENV.BASE_URL || 'http://172.31.24.99:8000';
const SEED_MAX = Number(__ENV.SEED_MAX || 100000);
export const options = { vus: Number(__ENV.VUS || 100), duration: __ENV.DURATION || '30s' };
export default function () {
  const isHit = Math.random() < 0.1;
  let username, expected;
  if (isHit) {
    const n = 1 + Math.floor(Math.random() * SEED_MAX);
    username = 'scaleuser' + String(n).padStart(6, '0');
    expected = false;
  } else {
    username = 'miss' + Math.random().toString(36).slice(2, 12);
    expected = true;
  }
  const res = http.get(`${BASE_URL}/api/v1/auth/check-username?username=${username}`);
  check(res, {
    'status is 200': (r) => r.status === 200,
    'available matches expectation': (r) => { try { return r.json().available === expected; } catch (e) { return false; } },
  });
}
