# Chapter 14 — Refresh Tokens + Shorter Sessions

Chapter 10 se session 24 ghantay ka tha. Chori hua cookie
24 ghantay chalta tha. Session 15 minute ka kar do to user
har 15 minute login kare ga. Refresh token ye trade-off
torta hai: access chhota, refresh lamba, aur refresh har
istemal par badal jata hai (rotation) — purani copy dobara
aaye to chori sabit, sab revoke.

## Step 1 — Baseline (Chapter 13 app, fleet par naapa)

```
login 200 306ms
Set-Cookie social_lab_session HttpOnly Max-Age=86400
sessions lifetime 86400.0 seconds, hash length 64
/me 200
```

Aik cookie, 24 ghantay. Yehi wo khirki hai jo band karni hai.

## Step 2 — Patch

- **Access session 15 minute** (`ACCESS_TOKEN_TTL_SECONDS=900`),
  **refresh token 7 din** (`REFRESH_TOKEN_TTL_DAYS=7`), dono
  HttpOnly cookies, database mein sirf SHA256 hash
  (Chapter 11 wala qaaida refresh par bhi).
- Refresh cookie ka `Path=/api/v1/auth` hai: feed/post wali
  har request ke saath lamba token safar hi nahi karta.
- CSRF cookie ki umar refresh jitni (7 din) hai, kyunke
  silent refresh wali request ko bhi CSRF header chahiye.
- `POST /api/v1/auth/refresh`: CSRF check sab se pehle
  (Chapter 12), phir **rotation** — purana refresh
  `used_refresh_tokens` mein gaya, delete hua, naya access +
  naya refresh issue hue.
- **Reuse detection:** used token dobara aaye to ye chori ka
  saboot hai — us user ke saaray sessions aur refresh tokens
  delete, `401 refresh token reuse detected, all sessions
  revoked`. Asal user dobara login kare ga, chor bhi bahar.
- Logout access + refresh dono server se delete karta hai,
  teeno cookies saaf. Warna logout ke baad refresh se naya
  access ban jata aur logout dikhawa reh jata.
- Flag `REFRESH_TOKENS_ENABLED` (default true). Off ho to
  purana behaviour: 24 ghantay session, refresh cookie nahi,
  refresh endpoint 404.
- Frontend: page load par `/me`, 401 aaye to chup chaap
  refresh, phir `/me` dobara. User ko kuch nazar nahi aata;
  login page sirf tab jab refresh bhi fail ho.
- Nayi collections: `refresh_tokens`, `used_refresh_tokens`
  (dono `token_hash` unique + `expires_at` TTL index).

**Migration note:** patch se pehle ke sessions apni 24 ghantay
expiry tak zinda rehte hain (test mein baseline session patch
ke baad bhi dikha). Naya qaaida naye logins par lagta hai;
purane foran marne hon to sessions collection saaf karo —
user sab dobara login karen ge, ye faisla likh kar lo.

## Step 3 — Naapa hua nateeja (fresh fleet, 2026-12-18)

Fresh 7-VM fleet (2026-12-18): app wali VM par sirf app
(2 workers), database wali VM par MongoDB primary, replica
wali par copy, cache wali par Redis, monitoring wali par
Prometheus+Grafana, stress wali par k6, Kafka wali aage ke
liye. Sab 2-core/913MB, private IP se baat.


| Check | Pehle | Baad mein |
|---|---|---|
| Access lifetime | 86400s (24h) | **900s (15 min)** |
| Refresh token | tha hi nahi | 604800s (7 din), HttpOnly, Path=/api/v1/auth |
| CSRF cookie | 86400s | 604800s (refresh jitni) |
| Refresh baghair CSRF | — | 403 csrf token missing |
| Sahi refresh | — | 200 refreshed, 10.1ms, naye dono token |
| Purana refresh dobara (hamla) | — | **401 reuse detected, sab revoke** |
| Reuse ke baad naya access | — | /me 401, refresh 401 |
| Access expiry (TTL 5s test) | login page | /me 401 → silent refresh 200 8.9ms → /me 200 |
| Logout ke baad purana refresh | — | 401 invalid or expired refresh token |
| Flag off | — | Max-Age=86400, refresh cookie 0, endpoint 404 |
| Normal flow post/view/unique | chalta tha | 201, total 1 unique 1, chalta hai |

Login ~320ms (bcrypt) hai, refresh ~10ms — silent refresh
~32x sasta hai kyunke password check hi nahi hota. Baseline
login 318.5ms Max-Age=86400, refresh endpoint 404 tha. Reuse
par 401 4.4ms mein aaya, phir /me aur naya refresh dono 401.
Test users aur un ke session cleanup mein delete kar diye.

## Chalana

```bash
cd chapters/14-refresh-tokens
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
docker compose up -d redis
FILTER_ENABLED=true BCRYPT_ROUNDS=12 RATE_LIMIT_ENABLED=true \
  MONGO_URI=mongodb://localhost:27017 \
  REDIS_URL=redis://127.0.0.1:6379/0 \
  .venv/bin/uvicorn main:app --host 0.0.0.0 --port 8000
# expiry khud dekhna ho to ACCESS_TOKEN_TTL_SECONDS=60 se chalao
```

Frontend badla hai to hard refresh (Ctrl+Shift+R) lazmi.

## Architect ka faisla

- **Chori ki khirki chhoti karo, user ki takleef nahi.**
  Access chhota, refresh lamba, renewal chup chaap.
- **Lamba token har istemal par badlo (rotation)** aur purana
  yaad rakho — dobara aaye to chori samjho, sab revoke karo.
- **Jo token jahan chahiye nahi, wahan bhejo mat**
  (refresh cookie ka path sirf auth tak).
- **Logout matlab server par bhi khatam**, sirf cookie saaf
  karna logout nahi hai.
- **Har token hash mein store karo**, access ho ya refresh.

## Kamzoriyan baaki

- Refresh token chori ho kar asal user se pehle istemal ho
  jaye to chor jeet jata hai; reuse detection doosri dafa
  par pakarta hai. Rotation khirki chhoti karta hai, band
  nahi karta.
- Do parallel refresh aik hi token se (do tabs) reuse
  detection gira sakte hain aur sab revoke ho sakta hai.
  Production mein chhoti grace window ya per-device token
  family chahiye — yahan jaan boojh kar sakht rakha hai.
- Access token revoke nahi hota apni 15 minute zindagi mein
  (session delete karne se hota hai, lekin har request par
  database check is liye hai ke ye mumkin rahe).
- `Secure` HTTP demo mein off, production HTTPS lazmi.

## Commands — copy-paste, har VM labelled

**Database wali VM ka terminal** (172.31.18.35):

```bash
docker compose -f docker-compose.database-server.yml up -d
```

**Ye cache wali VM ka terminal hai** (172.31.27.91, sirf Redis):

```bash
docker compose -f docker-compose.cache-server.yml up -d
```

**Ye Grafana wali VM ka terminal hai, yahan dashboard ke metrics aa rahe hain** (172.31.25.94):

```bash
docker compose -f docker-compose.monitoring-server.yml up -d
```

**Ye main app wali VM ke terminal par run kar raha hun** (172.31.24.99, sirf app, dono cores):

```bash
FILTER_ENABLED=true FILTER_CAPACITY=120000 BCRYPT_ROUNDS=12 RATE_LIMIT_ENABLED=true MONGO_URI='mongodb://172.31.18.35:27017,172.31.28.7:27017/?replicaSet=rs0' REDIS_URL=redis://172.31.27.91:6379/0 KAFKA_BOOTSTRAP_SERVERS=172.31.20.52:9092 .venv/bin/uvicorn main:app --host 0.0.0.0 --port 8000 --workers 2
```

**Ye mera stress server hai, yahan main k6 ki command run kar raha hun** (172.31.24.157):

```bash
BASE_URL=http://172.31.24.99:8000 VUS=50 DURATION=30s k6 run --quiet load-testing/feed-cache.js
```

Raw outputs sirf supporting evidence hain, asal numbers upar wali
tables mein hain: [`results/`](results/) (jahan maujood ho).
