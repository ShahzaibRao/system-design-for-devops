# Chapter 16 — Authorization and IDOR

Authentication batata hai tum kaun ho. Authorization batata
hai tum kis cheez ko haath laga sakte ho. Login hona har
post ka maalik hona nahi hai. IDOR wo bug hai jahan server
pehla sawal poochta hai, doosra nahi: login check ho gaya,
phir jo id user ne di usi par amal ho gaya, ye check kiye
baghair ke wo cheez usi ki hai bhi ya nahi.

## Step 1 — Baseline audit (Chapter 15 app, fleet par)

Delete endpoint tha hi nahi. Bob ne alice ki post par DELETE
bheja to 404 Not Found. Darwaza mehfooz tha lekin
ghair-haazri se, check se nahi — delete bante hi ye sawal
khara ho jata hai.

Aik cheez pehle se theek thi: like mein body username
"hacker" bheja to `liked_by: ['ep16alice']` aaya. Server
token par bharosa karta hai, body ke daaway par nahi
(Chapter 10). Like/comment token-bound thay; delete ko wahi
hifazat chahiye thi, aik qadam aage ja kar.

## Step 2 — Vulnerable delete, hamla (flag off)

Delete banaya login + CSRF ke saath, lekin ownership check
ke baghair (`OWNER_CHECK_ENABLED=false`, sirf demo):

```
bob DELETE alice ki post -> 200 post deleted, 6.7ms
feed count hamlay ke baad: 0
```

Authentication poora tha, CSRF poora tha, post maujood thi —
aur doosray ki post gayi. Yehi IDOR hai. Id chhupana hifazat
nahi hai, feed mein sab ke id dikhte hain.

## Step 3 — Patch: ownership check

Teen check tartib se: authentication (401), CSRF (403),
authorization — post ka maalik token wala user hai? Nahi to
`403 not your post`, kuch delete nahi hota.

- Frontend: Delete button sirf apni post par dikhta hai.
  Ye sahoolat hai, hifazat nahi — button chhupane se kuch
  mehfooz nahi hota, koi bhi haath se DELETE bhej sakta
  hai. Asal check server par hai, curl test hi saboot hai.
- Post delete ho to Chapter 13 ka Redis sketch
  (`uv:post:<id>`) bhi saaf hota hai, warna anaath keys
  jama hoti rehti hain. Fail-open: Redis band ho to delete
  phir bhi kamyab.
- Tartib note: pehle existence (404), phir ownership (403).
  Is se pata chalta hai post hai ya nahi — yahan posts
  public hain, theek hai. Private cheez ho to dono par 404
  do, warna existence leak ho jati hai.
- Flag `OWNER_CHECK_ENABLED` (default true) sirf demo ke
  liye hai. Production mein off matlab koi bhi kisi ki post
  delete kar sakta hai.

## Step 4 — Naapa hua nateeja (fresh fleet, 2026-12-18)

Fresh 7-VM fleet (2026-12-18): app wali VM par sirf app
(2 workers), database wali VM par MongoDB primary, replica
wali par copy, cache wali par Redis, monitoring wali par
Prometheus+Grafana, stress wali par k6, Kafka wali aage ke
liye. Sab 2-core/913MB, private IP se baat.


| Check | Pehle (flag off) | Baad mein (check on) |
|---|---|---|
| Bob alice ki post delete | **200 post deleted, 5.4ms** | **403 not your post, 4.0ms, post zinda** |
| Alice apni post delete | 200 | 200, 4.9ms |
| Baghair login DELETE | 401 | 401 invalid or expired session |
| Baghair CSRF DELETE | 403 | 403 csrf token missing |
| Ghalat id DELETE | 404 | 404 post not found |
| Like body username "hacker" | token wala naam | token wala naam (unchanged) |
| Redis sketch delete ke baad (cache wali VM) | key reh jati | key gayab [] |
| Delete button browser mein | tha hi nahi | sirf apni post par* |
| Normal flow | chalta tha | bob post, alice like, bob apni delete 200 |

\* Button wali baat recording par browser mein dikhe gi;
server ka 403 curl se sabit hai, wahi asal hifazat hai.

Hamla sirf apni app/fleet, fake data, defensive. Test users
aur un ki posts cleanup mein delete kar di hain.

## Chalana

```bash
cd chapters/16-authorization-idor
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
docker compose up -d redis
FILTER_ENABLED=true BCRYPT_ROUNDS=12 RATE_LIMIT_ENABLED=true \
  MONGO_URI=mongodb://localhost:27017 \
  REDIS_URL=redis://127.0.0.1:6379/0 \
  .venv/bin/uvicorn main:app --host 0.0.0.0 --port 8000
```

Frontend badla hai to hard refresh (Ctrl+Shift+R) lazmi.

## Architect ka faisla

- **Har object par do sawal:** tum kaun ho, aur ye cheez
  tumhari hai? Doosra sawal bhoolna hi IDOR hai.
- **Check server par, har dafa.** Button chhupana UI hai,
  hifazat nahi.
- **Id chhupana hifazat nahi hai.** Id guess ho ya feed mein
  dikhe, check phir bhi lazmi hai.
- **Private cheez par 404 dono taraf**, warna existence
  leak hoti hai. Public par 403 saaf jawab hai.
- **Delete matlab saari jagah se delete** — post gayi to
  us ka sketch bhi gaya.

## Kamzoriyan baaki

- Sirf delete guarded hai, kyunke aaj sirf delete doosray
  ki cheez badalta hai. Edit aaye to wahi check, wahi jagah,
  write se pehle.
- Admin/moderator role abhi nahi hai — maalik ke ilawa koi
  delete nahi kar sakta, ye jaan boojh kar sakht hai.
- Comments delete/edit abhi hai hi nahi; aaye to comment ka
  maalik ya post ka maalik, ye faisla pehle likhna ho ga.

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
