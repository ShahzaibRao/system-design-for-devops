# Chapter 11 — XSS Attack and Patch

Chapter 10 ne session banaya, lekin token do jagah khula chhoda:
database mein plaintext, aur browser ke localStorage mein jahan
JavaScript usay parh sakta hai. Ye chapter pehle hamla kar ke
naapta hai, phir do hison mein patch karta hai, phir wahi hamla
dobara kar ke farq dikhata hai. Hamla sirf apni app par, apni
fleet par, fake data ke saath — defensive seekhna hai.

## Step 1 — Audit aur stored XSS koshish

Pehle ye dekho user ka content kahan render hota hai. Sink wo
jagah hai jahan text HTML ban jata hai:

```bash
grep -rn "innerHTML\|outerHTML\|document.write\|insertAdjacentHTML" frontend/
grep -rn "textContent" frontend/feed.js
```

Fleet par nateeja: **koi sink nahi mila**, `textContent`
feed.js mein 14 dafa hai, khaas line
`contentP.textContent = post.content`. Phir payload post aur
comment mein daala:

```
<script>alert('xss-before-patch')</script>        -> 201, literal store
<img src=x onerror=alert('xss-comment')>          -> literal store
```

Payload text ban kar rehta hai, script nahi banta — Chapter 09
ki `textContent` wali line pehle din se ye darwaza band rakhti
hai. Browser mein alert na aana recording par dikhana hai; curl
alert nahi dekh sakta, ye hadd saaf hai.

## Step 2 — Impact: token JavaScript ke saamne hai

Stored XSS nahi chala, lekin khatra baaki hai: agar kisi bhi
tareeqay se page par script chal jaye to wo kya kar sakta hai?
Chapter 10 mein login body mein token aata tha (length 64) aur
`login.js` usay `localStorage.setItem('social_lab_token', ...)`
se rakhta tha. localStorage JavaScript parh sakta hai — yani
script token utha kar `Authorization: Bearer` ke saath `/me`
(200, 3.1ms) aur saari writes chala sakta hai, bilkul asal user
ban kar. Aur database mein bhi token plaintext tha (fields:
`token`, `username`, `created_at`, `expires_at`) — DB leak =
saari sessions leak. Ye simulation hai, asal exploit nahi:
asal XSS ko attacker ka injection point chahiye jo Step 1 mein
posts se nahi mila. Lekin impact naapa gaya hai, is liye patch
ki wajah andaza nahi, saboot hai.

## Step 3a — Database mein sirf hash

Sessions mein ab `token` nahi, `token_hash` hai:
`hashlib.sha256(token.encode()).hexdigest()`, unique index
`token_hash` par. Login token aik dafa deta hai, database us ka
hash rakhta hai — bilkul password hashing (Chapter 02) ki tarah.
Har request par aaya hua token hash kar ke dhoondtay hain.

**Migration ka sabak, asal mein hua:** 2 purani plaintext
sessions ke saath naya code chalaya to app startup par crash ho
gayi:

```
pymongo.errors.DuplicateKeyError: Index build failed:
... index: token_hash_1 dup key: { token_hash: null }
health: no answer
```

Wajah: purane documents mein `token_hash` field hai hi nahi,
MongoDB missing field ko null samajhta hai, unique index par
saaray null takra jate hain. Naya unique field + purana data =
migration lazmi. Ilaaj: purani plaintext sessions delete (2),
purana `token_1` index drop, users/posts ko haath nahi lagaya.
Purani sessions waisay bhi marni theen — hash lookup unhein
dhoond hi nahi sakta, sab ko dobara login karna pare ga.

## Step 3b — HttpOnly cookie, localStorage gaya

Token ab login body mein aata hi nahi. Server `Set-Cookie` se
bhejta hai:

```
Set-Cookie: social_lab_session=<64 chars>; HttpOnly;
  Max-Age=86400; Path=/; SameSite=lax
```

- `HttpOnly` asal hifazat hai: JavaScript `document.cookie`
  mein isay dekh hi nahi sakta, token ki value chori nahi hoti.
- `SameSite=lax` cross-site simple requests par cookie rokta
  hai, lekin ye CSRF ka poora ilaaj nahi — Chapter 12.
- `Secure` demo mein nahi hai kyunke localhost HTTP hai;
  `COOKIE_SECURE=true` env production (HTTPS) ke liye hai.
  Ye kamzori chhupai nahi, code mein saaf likhi hai.
- Models saaf hue: `PostCreate` se username gaya,
  `LikeRequest` khaali, `CommentRequest` sirf text. Pehchan
  cookie se hai.
- Frontend: `login.js` kuch store nahi karta, `feed.js` token
  nahi rakhta — browser cookie khud bhejta hai, page `/me` se
  server se poochhta hai main kaun hoon.

## Step 4 — Re-attack, pehle vs baad

| Check | Pehle (Ch10) | Baad mein (Ch11) |
|---|---|---|
| Stored script post/comment | literal text, sink nahi | literal text, waisa hi |
| Token login body mein | hai, length 64 | **nahi hai** |
| Token localStorage mein | JavaScript parh sakta hai | localStorage count 0 |
| Cookie flags | cookie thi hi nahi | HttpOnly, SameSite=lax, Max-Age 86400 |
| Purana Bearer token | /me 200 | **401** |
| /me cookie se | — | 200, 3.3ms |
| DB session | `token` plaintext 64 | `token_hash` 64, token field nahi |
| Post/like/comment | Bearer se | cookie se, sahi naam, 201 5.3ms |
| Logout | server delete | server + cookie delete, phir /me 401 |

**Hadd, imaandari se:** cookie ke saath token parhe baghair post
ban gaya (201). HttpOnly token ki *chori* rokta hai, page par
chalta script cookie ke saath *request* phir bhi bhej sakta hai,
aur doosri site bhi browser se request karwa sakti hai. Wo
CSRF hai, Chapter 12 ka kaam. Aik patch sab nahi karta:
`textContent` script ko chalne se rokta hai, hash DB leak ko
bekaar karta hai, HttpOnly token value ko JavaScript se
chhupata hai — teeno mil kar difaa hai.

## Chalana

```bash
cd chapters/11-xss-attack-and-patch
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
# purani plaintext sessions hon to pehle migration:
#   sessions.delete_many({'token_hash': {'$exists': False}})
#   sessions.drop_index('token_1')
FILTER_ENABLED=true BCRYPT_ROUNDS=12 RATE_LIMIT_ENABLED=true \
  COOKIE_SECURE=false MONGO_URI=mongodb://localhost:27017 \
  .venv/bin/uvicorn main:app --host 0.0.0.0 --port 8000
curl -c jar.txt -X POST http://127.0.0.1:8000/api/v1/auth/login \
  -H 'Content-Type: application/json' \
  -d '{"username":"ali","password":"secret123"}'
curl -b jar.txt http://127.0.0.1:8000/api/v1/auth/me
```

## Asal test (fleet, 2026-12-17)

Teen phase: Chapter 10 app par hamla, patch deploy par
migration crash, patch ke baad re-attack. App app-server,
MongoDB database-server, 10,002 users. Timings app-server curl
samples hain, k6 load metrics nahi (stress/monitoring VM band
thay; script `load-testing/session-cookie.js` tayyar hai).
Token/cookie values kabhi print nahi hue. Browser alert aur
`document.cookie` curl se verify nahi hote — audit grep, served
markers, cookie flags aur API flows verify hue, browser saboot
recording par. Cleanup: users 10,002, posts 0, sessions 0, app
band.

## Architect ka faisla

- **Pehle hamla naapo, phir patch karo.** Audit ne dikhaya sink
  nahi hai; impact ne dikhaya token khula hai. Baghair naapay
  patch andaza hota hai.
- **Raaz database mein hash kar ke rakho** — password ho ya
  session token, usool aik hai.
- **Jo JavaScript ko chahiye nahi, wo usay dikhao hi mat.**
  HttpOnly cookie browser bhejta hai, script parh nahi sakta.
- **Migration deploy ka hisa hai.** Naya unique field purane
  data par crash karta hai; purani sessions delete karna aur
  sab ko dobara login karwana is patch ki asal qeemat hai,
  pehle se batao.
- **Har patch ki hadd likho.** HttpOnly chori rokta hai,
  request nahi — is liye agla chapter CSRF hai.

## Kamzoriyan baaki

- CSRF: cookie khud jati hai, doosri site request karwa sakti
  hai — Chapter 12.
- `Secure` flag HTTP demo mein off hai; production HTTPS +
  `COOKIE_SECURE=true` lazmi.
- CSP headers nahi hain — script chal jaye to usay rokne wali
  doosri parat aage ka chapter hai.
- Session 24 ghantay demo hai; short session + refresh token
  aage hai.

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
users 110,002 base, `FILTER_CAPACITY=120000`. Hamla sirf apni
app, fake data.

| Step | Nateeja |
|---|---|
| Audit | sink nahi, textContent 14 dafa, `contentP.textContent` line 36 |
| Payload post/comment (before) | 201 literal text, browser mein alert nahi aaya |
| Token before | body mein len 64, localStorage, DB plaintext |
| Migration | 4 plaintext sessions par startup crash `DuplicateKeyError token_hash_1 dup key {token_hash: null}` |
| Login after | 200, body mein token nahi, Set-Cookie HttpOnly Max-Age=86400 SameSite=lax |
| Re-attack | payload literal, purana Bearer 401, /me cookie 2.8ms |
| Browser after | document.cookie khaali, localStorage khaali, alert nahi |
| DB after | sirf token_hash len 64, token field nahi |

![Feed before patch](screenshots/browser-feed-before.png)
![Feed after patch](screenshots/browser-feed-after.png)
