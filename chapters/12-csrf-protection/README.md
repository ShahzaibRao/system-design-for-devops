# Chapter 12 — CSRF Protection (Double-Submit Token)

Chapter 11 ne token HttpOnly cookie mein daal diya. JavaScript
ab token parh nahi sakta, lekin browser cookie khud bhejta hai
— doosri site ke kehne par bhi. Ye chapter pehle wo hamla
sabit karta hai, phir double-submit token se band karta hai,
phir wahi hamla dobara kar ke dikhata hai. Hamla sirf apni app
par, apni fleet par, fake data.

## Step 1 — Hamla (patch se pehle, Chapter 11 app)

Teen koshishein, teeno ke asal nateejay fleet par:

**1a. Create-post, `text/plain` simple request → 422.**
`text/plain` CORS preflight nahi mangta, is liye doosri site
bhej sakti hai. Lekin FastAPI non-JSON body ko JSON object nahi
samajhta:

```
{"detail":[{"type":"model_attributes_type","loc":["body"],
 "msg":"Input should be a valid dictionary or object..."}]}  422
```

Ye hifazat nahi, ittefaq hai. Kal koi form-body endpoint ban
gaya to ye darwaza khul jaye ga.

**1b. Like, body-less request → 422.** `LikeRequest` body lazmi
hai, validation endpoint se pehle ruk gayi (`Field required`).
Ye bhi CSRF ka jawab nahi, body ki shart hai.

**1c. Logout, body-less request → 200, session khatam. CSRF
sabit.** Logout ko body chahiye hi nahi, is liye simple request
seedha andar gayi:

```
evil Origin ke saath POST /api/v1/auth/logout -> 200 logged out (3.6ms)
GET /api/v1/auth/me -> 401 invalid or expired session
```

User ne kuch nahi kiya, doosri origin ki request ne session
band kar diya. Severity chhoti hai (forced logout), lekin
saboot poora hai: cookie akeli pehchan ke liye kaafi nahi,
kyunke cookie har request ke saath khud jati hai.

**SameSite ki imaandari:** demo mein evil page
`localhost:8001` hai — same-site, doosra origin (port), is
liye `SameSite=lax` cookie gayi. Asal cross-site POST par
modern browser Lax cookie rokta hai. Lekin SameSite akeli
parat hai, saboot nahi: same-site/subdomain hamla, browser
farq, aur purani settings baaki rehtay hain. Is liye token
check lazmi hai, SameSite us ke saath doosri parat hai.

Curl simulation ki hadd: asal CSRF mein browser cookie khud
bhejta hai; test mein cookie jar + foreign `Origin` header se
wahi haalat banayi gayi. Evil page ka asal browser saboot
recording par hai.

## Step 2 — Patch: double-submit token

- Login ab do cookies deta hai: `social_lab_session`
  (HttpOnly, Chapter 11) aur `csrf_token` (**non-HttpOnly
  jaan boojh kar** — apni site ka JavaScript isay parh kar
  `X-CSRF-Token` header mein bhejta hai). Dono length 64,
  `Max-Age=86400`, `SameSite=lax`.
- Server header aur cookie milata hai: match nahi to **403**
  (`csrf token missing` / `csrf token invalid`). Muqabla
  `hmac.compare_digest` se hai, `==` se nahi — `==` pehle farq
  par ruk jata hai, waqt naap kar token harf ba harf guess ho
  sakta hai (timing attack).
- Doosri site cookie ki value parh nahi sakti (same-origin
  policy), is liye matching header bhej hi nahi sakti. Custom
  header CORS preflight bhi mangta hai jo server allow nahi
  karta.
- Protected: create post, like, comment, **logout** (yehi
  endpoint pehle gira tha). Exempt jaan boojh kar: login
  (session hai hi nahi), GET `/feed` + `/me` (state nahi
  badaltay), view (public hai, login hi nahi chahiye — asal
  ilaaj authenticated unique views hai, aage ka chapter).
- CSRF token session token nahi hai: is ke dikhne se session
  nahi milta, ye sirf saboot hai request apni page se aayi.
- Frontend: `feed.js` mein `getCsrfToken()` document.cookie se
  token parhta hai, `csrfHeaders()` har write + logout par
  header bhejta hai. `login.js` badla nahi — cookie login
  response se khud set ho jati hai.

## Step 3 — Re-attack, pehle vs baad

| Check | Pehle | Baad mein |
|---|---|---|
| Evil logout (body-less) | 200, session khatam, /me 401 | **403 csrf token missing, /me 200 session zinda** |
| Evil create-post text/plain | 422 body parsing | 422, peeche CSRF check bhi |
| Post baghair header | cookie se ban jata | 403 csrf token missing |
| Post ghalat header | — | 403 csrf token invalid |
| Post sahi header | — | 201, 4.7ms |
| Like/comment baghair header | ban jata | 403 missing |
| Like/comment sahi header | — | likes 1, comment sahi naam se |
| GET feed/me, view | 200 | 200 exempt, wajah code mein |
| Asal logout sahi header | 200 | 200, 3.2ms, phir /me 401 |
| Login cookies | sirf session | session HttpOnly + csrf non-HttpOnly |

## Chalana

```bash
cd chapters/12-csrf-protection
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
FILTER_ENABLED=true BCRYPT_ROUNDS=12 RATE_LIMIT_ENABLED=true \
  MONGO_URI=mongodb://localhost:27017 \
  .venv/bin/uvicorn main:app --host 0.0.0.0 --port 8000
curl -c jar.txt -X POST http://127.0.0.1:8000/api/v1/auth/login \
  -H 'Content-Type: application/json' \
  -d '{"username":"ali","password":"secret123"}'
CSRF=$(awk '$6=="csrf_token"{print $7}' jar.txt)   # value print mat karo
curl -b jar.txt -X POST http://127.0.0.1:8000/api/v1/posts \
  -H 'Content-Type: application/json' -H "X-CSRF-Token: $CSRF" \
  -d '{"content":"csrf ke saath post"}'
```

Frontend badla hai to browser mein hard refresh
(Ctrl+Shift+R) lazmi hai — purani cached `feed.js` header nahi
bhejay gi aur 403 bilkul toota hua patch lage ga.

## Asal test (fleet, 2026-12-17)

App app-server, MongoDB database-server, 10,002 users.
Timings app-server curl samples, k6 load metrics nahi
(stress/monitoring band thay; `load-testing/csrf.js` tayyar
hai, before/after writes compare karne ke liye). Token values
kabhi print nahi hue. Cleanup: users 10,002, posts 0, sessions
0, app band.

## Architect ka faisla

- **Cookie pehchan hai, niyat ka saboot nahi.** Browser cookie
  har jagah bhejta hai; doosri value header mein maango jo
  sirf apni page bhej sakay.
- **Jo cheez JavaScript ko chahiye, wahi dikhao.** Session
  HttpOnly, CSRF token readable — dono ka kaam alag hai.
- **Muqabla constant-time karo** (`hmac.compare_digest`).
- **Exempt list wajah ke saath likho.** Login/GET/view exempt
  hain aur wajah code mein hai; baghair wajah ki exemption
  kal ki kamzori hai.
- **Ittifaqi rok hifazat nahi hoti.** Body parsing ne 422 diya,
  lekin patch har state-changing POST par hai.
- **SameSite parat hai, saboot nahi.** Token check asal difaa
  hai, SameSite us ke saath hai.

## Kamzoriyan baaki

- Double-submit cross-site rokta hai, apni page par chalta
  script nahi — wo csrf_token parh kar header bhej sakta hai.
  Is liye paratein saath chalti hain: textContent (Ch11),
  HttpOnly session (Ch11), CSRF token (ye chapter), CSP aage.
- Login CSRF baaki hai (hamlaawar apne account mein login
  karwa sakta hai) — victim ka data nahi badalta, lekin hal
  nahi hua.
- View public aur unauthenticated hai; unique authenticated
  views aage ka chapter hai.
- `Secure` HTTP demo mein off, production HTTPS lazmi.
  Session/CSRF 24 ghantay demo hai.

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
users 110,002 base, `FILTER_CAPACITY=120000`. Evil page asal
browser mein chalaya (free-gift page, doosra port, tunnel).

| Step | Nateeja |
|---|---|
| Evil text/plain post (before) | 422 — ittefaq, hifazat nahi |
| Evil body-less like (before) | 422 — body ki shart |
| Evil logout (before) | 200 3.3ms, /me 401 — CSRF sabit, browser mein bhi logout ho gaya |
| Login after | 2 cookies: session HttpOnly + csrf non-HttpOnly, dono len 64 |
| Evil logout (after) | 403 csrf token missing 2.2ms, session zinda, browser feed waisa ka waisa |
| Post baghair/ghalat/sahi header | 403 missing / 403 invalid / 201 4.2ms |
| Feed/me/view | exempt, chalte rahe |

![Evil page before](screenshots/browser-evil-before.png)
![Feed after evil, patch ke baad](screenshots/browser-feed-after-evil-after.png)
