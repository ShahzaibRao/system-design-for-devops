# Chapter 15 — CSP Headers

Chapter 11 mein textContent ne script ko page mein ghusne se
roka, HttpOnly ne token chhupaya. Chapter 12 ne doosri site
ko roka. CSP agli parat hai: script kisi tarah page tak
pohanch bhi jaye to browser usay chalaye hi na, jab tak wo
apni site ki file se na aaya ho. Policy browser ko diya gaya
qaaida hai — is liye is ka asal saboot browser mein dikhta
hai, curl sirf header ki maujoodgi sabit karta hai. Ye hadd
is chapter mein saaf likhi hai, chhupayi nahi.

## Step 1 — Baseline + inline audit (fleet par naapa)

Chapter 14 app par kisi jawab mein CSP header nahi tha —
page, API, root sab khaali. Browser ko koi qaaida mila hi
nahi tha.

Patch se pehle audit lazmi hai: apni app inline script
istemal karti ho to sakht CSP pehle din apni app tore ga.

```
script tags: sirf 3 external (feed.js, login.js, signup.js)
inline handler/style/javascript: none
innerHTML: none
bahar ke URL: none
element.style assignments: feed 2, login 3, signup 3 (CSSOM)
```

Audit saaf: sab script/style apni files se aata hai, is liye
`script-src 'self'` app ko nahi tore ga. Note:
`element.style.color` CSSOM hai, CSP isay nahi rokta —
`style-src` inline `style=` attribute aur `<style>` block
rokta hai. App ka rang badalna is liye chalta rehta hai.

## Step 2 — Patch: CSP middleware

FastAPI middleware har jawab par header lagata hai — page,
static file, API JSON, hatta ke error jawab par bhi (test
mein HEAD par 405 aaya, header phir bhi maujood tha). JSON
par header bekaar hai, browser CSP sirf documents par lagata
hai, lekin is se sabit hota hai koi rasta chhoota nahi: kal
naya page bane to policy us par khud lag jaye gi.

```
Content-Security-Policy: default-src 'self'; script-src 'self';
style-src 'self'; connect-src 'self'; img-src 'self' data:;
object-src 'none'; base-uri 'self'; frame-ancestors 'none'
```

- `script-src 'self'` — inline script aur bahar ki script band
- `style-src 'self'` — inline style band
- `connect-src 'self'` — fetch sirf apni site ko, data bahar
  bhejna band
- `object-src 'none'` — plugin/object bilkul band
- `base-uri 'self'` — `<base>` se rasta badalna band
- `frame-ancestors 'none'` — koi site page ko iframe mein
  nahi daal sakti (clickjacking band)

Flag `CSP_ENABLED` (default true). Off ho to header gayab,
purana behaviour — farq live dikhane ke liye hai, production
mein off kabhi mat rakho.

## Step 3 — Naapa hua nateeja (fresh fleet, 2026-12-18)

Fresh 7-VM fleet (2026-12-18): app wali VM par sirf app
(2 workers), database wali VM par MongoDB primary, replica
wali par copy, cache wali par Redis, monitoring wali par
Prometheus+Grafana, stress wali par k6, Kafka wali aage ke
liye. Sab 2-core/913MB, private IP se baat.


| Check | Pehle | Baad mein |
|---|---|---|
| CSP header page par | nahi | poori policy, 200 |
| CSP header API/root/static par | nahi | policy har jawab par (405 par bhi) |
| Normal flow signup→logout | chalta tha | 201/200/post/like/comment/view unique 1/refresh/logout sab chala |
| Feed timing | — | 200, 5.0ms (login 296.8ms bcrypt) |
| csp-test page (inline script) | header nahi, script chale ga | header maujood — browser inline script nahi chalaye ga* |
| Flag off | — | header gayab, inline script chal jaye ga* |

\* Browser wala hissa recording par asal browser mein dikhe
ga: CSP on par page "not run" dikhata hai, flag off + hard
refresh par "INLINE RAN". Curl ye sabit nahi kar sakta,
curl sirf header sabit karta hai. Test page
(`csp-test.html`) fleet par arzi banaya, test ke baad delete
kar diya — repo mein nahi hai. Khud banana ho to production
sheet mein us ka code hai.

**Cache ki chaal:** flag-off test mein normal refresh purani
cached copy le aata hai (304) aur us ke saath purana CSP
header bhi — page phir bhi "not run" dikhaye ga aur lage ga
flag kaam nahi kar raha. Hard refresh (Ctrl+Shift+R) ya
private window lazmi hai, log mein 200 dikhna chahiye 304
nahi. Aur pehle header curl se check karo ke flag-off server
asal mein chal raha hai, niyat par bharosa mat karo.

CSP off par header /, feed API, health aur 405 — kahin nahi
tha. CSP on par poori policy har jawab par hai. Audit: 3
external script tags, inline handler/style none, innerHTML
none, external URL none, element.style feed2/login3/signup3
(CSSOM, CSP isay nahi rokta). Test user/post cleanup delete.

## Chalana

```bash
cd chapters/15-csp-headers
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
docker compose up -d redis
FILTER_ENABLED=true BCRYPT_ROUNDS=12 RATE_LIMIT_ENABLED=true \
  MONGO_URI=mongodb://localhost:27017 \
  REDIS_URL=redis://127.0.0.1:6379/0 \
  .venv/bin/uvicorn main:app --host 0.0.0.0 --port 8000
curl -s -I http://127.0.0.1:8000/static/feed.html | grep -i content-security
```

## Architect ka faisla

- **Paratein saath chalti hain:** textContent ghusna rokta
  hai, HttpOnly token chhupata hai, CSRF doosri site rokta
  hai, CSP ghusa hua script chalane se rokta hai. Aik parat
  gir jaye to baaki khari hain.
- **Policy pehle audit, phir lagao.** Apni app inline
  istemal karti ho to pehle wo saaf karo, warna CSP apni
  app tore ga aur tum policy dheeli kar do ge.
- **Middleware se har jawab par lagao**, page-page par nahi —
  naya page khud mehfooz ho jata hai.
- **`'unsafe-inline'` kabhi shortcut mat banao.** Wo lagaya
  to CSP hai lekin hifazat nahi.

## Kamzoriyan baaki

- CSP XSS ka ilaaj nahi, doosri deewar hai. Injection point
  phir bhi theek karna hai (Chapter 11).
- CSP browser documents par lagta hai; API JSON aur
  non-browser client is se mehfooz nahi hote. CSRF bhi CSP
  nahi rokta, wo Chapter 12 hai.
- Apni site ki allowed file mein script ghus jaye (supply
  chain) to CSP usay apna samjhe ga.
- Report-only mode aur violation reporting abhi nahi hai;
  production mein pehle report-only, phir enforce.
- Baaki security headers (nosniff, Referrer-Policy) abhi
  nahi lage — ye chapter sirf CSP hai, scope saaf rakha hai.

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
