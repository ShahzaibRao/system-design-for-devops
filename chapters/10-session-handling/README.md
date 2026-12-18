# Chapter 10 — Session Handling

Chapter 09 mein feed ban gayi, lekin darwaza khula tha: username
request se aata tha, koi bhi kisi ke naam se post kar sakta tha
(test mein baghair login 201 ke saath saboot diya tha). Ye
chapter login ko yaad deta hai: server token deta hai, har write
par token se pehchan hoti hai, logout server par session band
karta hai.

## Code mein kya badla

- **Login par token:** `secrets.token_hex(32)` — 64 hex
  characters, 256-bit random, guess karna practically
  impossible. Token MongoDB ki nayi `sessions` collection mein
  hai: `token`, `username`, `created_at`, `expires_at` (24
  ghantay, demo value; production 1–2 ghantay + refresh token).
  Login response backward compatible hai: purane `message` +
  `username` waisay hi, `token` juda hai.
- **TTL index** `expires_at` par (`expireAfterSeconds=0`):
  MongoDB expired sessions khud delete karta hai. Lekin code bhi
  har request par expiry check karta hai, kyunke TTL cleanup
  dair se chal sakta hai — expired token aik minute bhi zyada
  nahi chalna chahiye.
- **`GET /api/v1/auth/me`** `Authorization: Bearer <token>` se
  username deta hai, warna 401 `invalid or expired session` —
  aik hi generic jumla har nakami par (ghalat token, expired,
  token hi nahi). Ye mat batao nakami kyun hui.
- **Protected writes:** `POST /api/v1/posts`, `.../like`,
  `.../comment` ab token maangtay hain aur username token se
  aata hai, body se kabhi nahi. Body mein `hacker` likho to bhi
  post token walay user ke naam se banti hai. `GET /api/v1/feed`
  aur `POST .../view` public rehtay hain — parhna public hai,
  likhna protected.
- **`POST /api/v1/auth/logout`** server par session row delete
  karta hai. Sirf browser se token mitana kaafi nahi, warna copy
  kiya hua token expiry tak chalta rahe. Jawab hamesha
  `logged out`, token ho ya na ho — leak nahi ke token tha bhi
  ya nahi.
- **Frontend:** `login.js` kamyab login par `social_lab_token`
  aur `social_lab_username` localStorage mein rakh kar feed par
  bhejta hai. `feed.html` se typed-username input gaya, ab
  "Logged in as <user>" aur Logout button hai. `feed.js` load
  par token na ho to login par bhejta hai, warna `/me` se server
  se poochhta hai main kaun hoon, phir feed load karta hai.
  Writes `authHeaders()` se Bearer token bhejtay hain. Logout
  pehle server, phir browser saaf.

## Chalana

```bash
cd chapters/10-session-handling
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
FILTER_ENABLED=true BCRYPT_ROUNDS=12 RATE_LIMIT_ENABLED=true \
  MONGO_URI=mongodb://localhost:27017 \
  .venv/bin/uvicorn main:app --host 0.0.0.0 --port 8000
# browser: http://127.0.0.1:8000/static/login.html -> login -> feed
```

```bash
TOKEN=$(curl -s -X POST http://127.0.0.1:8000/api/v1/auth/login \
  -H 'Content-Type: application/json' \
  -d '{"username":"ali","password":"secret123"}' \
  | python3 -c "import sys,json; print(json.load(sys.stdin)['token'])")
echo ${#TOKEN}   # 64 — value kabhi print/share mat karo
curl http://127.0.0.1:8000/api/v1/auth/me -H "Authorization: Bearer $TOKEN"
curl -X POST http://127.0.0.1:8000/api/v1/posts \
  -H 'Content-Type: application/json' -H "Authorization: Bearer $TOKEN" \
  -d '{"content":"session ke saath pehli post"}'
curl -X POST http://127.0.0.1:8000/api/v1/auth/logout \
  -H "Authorization: Bearer $TOKEN"
```

## Asal test (fleet par verify kiya gaya, 2026-12-17)

App app-server (2 CPU, 913Mi RAM), MongoDB database-server par,
10,002 users, posts 0, sessions 0 se shuru. Timings app-server
ke andar se curl single-request samples hain, k6 load metrics
nahi — stress-testing aur monitoring VM band thay (probe
confirmed), load script `load-testing/session.js` tayyar hai.
Token values kabhi print nahi hue, sirf length/results.

| Flow | Jawab | Waqt |
|---|---|---|
| Signup ep10alice/bob | 201 | 311 / 306ms (bcrypt) |
| Login | 200, token length 64, hex | 296ms |
| `/me` sahi token | 200 `ep10alice` | 3.1ms |
| `/me` ghalat token / baghair token | 401 wahi generic jumla | 2.9ms / — |
| Post baghair token | 401 | — |
| Post: token alice, body username `hacker` | 201, username **ep10alice** | 5.2ms |
| Like/comment jhoota body username | liked_by/comments mein ep10alice | — |
| Feed/view baghair token | 200 public | 2.9ms |
| Session document | fields token/username/created_at/expires_at, farq bilkul 24.0 ghantay, TTL index | token plaintext hai |
| Expired session (Mongo mein past expiry) `/me` | 401, aur code ne row delete kar di (sessions 2→1) | — |
| **App restart ke baad `/me`** | 200 — session Mongo mein hai, RAM mein nahi | 3.8ms |
| Doosra login | naya alag token, dono sessions zinda | — |
| Logout, phir `/me` wahi token | `logged out` 200, phir 401; doosri session zinda rahi | 3.1ms |
| Logout baghair token | 200 `logged out` (leak nahi) | — |
| Frontend files | feed.html 1054B, feed.js 5734B, login.js 2672B, sab 200 | 1.9–7.0ms |

Login 296ms hai kyunke bcrypt hai; `/me` 3.1ms hai kyunke sirf
token lookup hai. Yehi session ka faida hai: mehnga password
check aik dafa, phir sasta token check har request par.

### Browser wali hadd, imaandari se

Redirect, "Logged in as" dikhna, Logout button — browser
interaction hai, curl se verify nahi hoti. Verify kiya gaya:
dono JS `node --check` pass, served files mein
localStorage/authHeaders/`/me`/logout markers maujood,
typed-username input feed page se gaya, aur page walay API
flows curl se chalaye gaye. Asal browser recording par dikhe
ga. Cleanup: ep10 post 1, session 1, users 2 deleted; users
10,002, posts 0, sessions 0, app band, Mongo chalta raha.

## Architect ka faisla

- **Server apni maloomat par bharosa kare, request ke daaway
  par nahi.** Username token se, body se kabhi nahi — `hacker`
  wala test is ka saboot hai. Yehi aik line impersonation band
  karti hai.
- **Session database mein, RAM mein nahi.** Restart par bhi
  zinda raha (3.8ms `/me`). Rate-limit counters RAM mein hain
  aur restart par saaf ho jate hain (Chapter 07) — farq jaan
  boojh kar hai: session user ka haq hai, counter sirf hisaab.
- **Mehnga check aik dafa, sasta check har dafa.** Login 296ms
  bcrypt, `/me` 3.1ms token lookup. Har request par password
  check karna CPU jala deta.
- **Expiry do jagah:** TTL index safai ke liye, code check
  hifazat ke liye. Sirf TTL par bharosa matlab expired token
  cleanup tak zinda.
- **Logout server par.** Browser saaf karna aadha kaam hai;
  session row delete hona asal bandish hai. Har login nayi
  session hai, logout sirf apni session band karta hai —
  doosray device ki session zinda rehti hai, ye sahi behaviour
  hai.
- **Parhna public, likhna protected.** Feed/view baghair token,
  post/like/comment token ke baghair 401.

## Kamzoriyan baaki

- **Token database mein plaintext hai.** Database leak = saari
  sessions leak. Hash karna Chapter 11 hai.
- **Token localStorage mein hai** — JavaScript parh sakta hai,
  XSS ho to token chori. HttpOnly cookie Chapter 11 hai.
- Expiry 24 ghantay demo hai; short session + refresh token
  aage ka chapter hai. Token rotation, per-device session list,
  "log out everywhere" nahi hai.
- Cookie nahi hai abhi, is liye CSRF abhi masla nahi — lekin
  Chapter 11 mein cookie aate hi CSRF aaye ga, Chapter 12 usi
  ka ilaaj hai.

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

## Fresh fleet results (2026-12-18, dobara perform kiya)

App 172.31.24.99 (--workers 2), MongoDB 172.31.18.35 + replica,
users 110,002 base, `FILTER_CAPACITY=120000`. Shared fleet DB
mein baad walay chapters ka `token_hash` unique index pehle se
tha, is liye sessions alag collection mein naapi gayin taake
doosray chapters ki sessions na tootein (logic wahi).

| Flow | Jawab | Waqt |
|---|---|---|
| Signup / login (token len 64) | 201 / 200 | 297.3ms / 294.5ms |
| /me sahi / ghalat / baghair token | 200 / 401 / 401 generic | 2.8ms / 2.3ms / 1.3ms |
| Post baghair token | 401 | 2.1ms |
| Post body mein `hacker`, token Alice ka | 201, naam Alice | 4.1ms |
| Expired session /me | 401, row delete | 5.9ms |
| App restart ke baad /me | 200 session zinda | 4.9ms |
| Logout, phir wahi token / doosri session | 200, 401 / 200 zinda | 3.4ms / 2.1ms |

Browser login → feed redirect, "Logged in as" screen par:

![Feed logged in](screenshots/browser-feed-loggedin.png)
