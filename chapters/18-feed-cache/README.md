# Chapter 18 — Feed Cache (Cache-Aside + Write Invalidation)

Har feed request MongoDB query + 20 PFCOUNT (unique views)
karti thi, chahe wahi page sau dafa maanga jaye. Is chapter
mein feed Redis mein cache hoti hai: pehle Redis, mila to HIT
aur MongoDB chhua hi nahi, na mila to MISS, MongoDB se la kar
Redis mein rakh diya.

## Concept — teen cheezein

- **Cache-aside:** app cache sambhalti hai, database nahi.
  Har page ki apni key hai: `feed:page:<limit>:<cursor>`,
  pehli page `feed:page:20:first`. Load More walay pages alag
  cache hote hain.
- **TTL 60 second:** invalidation kahin chook bhi jaye to jawab
  TTL se zyada purana nahi ho sakta. Safety net hai, asal
  freshness nahi.
- **Write par invalidation:** post bane, like, comment ya
  delete ho to saari `feed:page:*` keys foran saaf. Agli read
  fresh hai.

**Trade-off jaan boojh kar hai: views TTL tak stale reh sakte
hain, create/like/comment/delete foran fresh hain.** View har
feed load par badalta hai; har view par cache saaf karen to
HIT kabhi mile ga hi nahi. Views ka number 60 second peeche
ho, chalega. Nayi post chhupi ho ya deleted post dikhti rahe,
nahi chalega. Cached jawab mein unique_views ka snapshot bhi
hai, wo bhi TTL tak peeche reh sakta hai.

Har Redis call fail-open hai (Chapter 13 wala pattern): Redis
band ho to feed MongoDB se chalti hai, cache kabhi feed ko
nahi girata. `X-Cache` header (HIT / MISS / BYPASS) naapne ka
auzaar hai — bahar se pata chalta hai MongoDB chhua ya nahi.
BYPASS sirf tab hai jab pagination flag off ho; cache flag off
par har request MISS report karti hai.

Frontend badla hi nahi: jawab ki shakal wahi hai, header sirf
diagnostic hai.

## Naapa hua nateeja (fleet, 2026-12-17)

2,000 seed posts, wahi 50-request script dono taraf,
`/api/v1/feed?limit=20`:

| | Baseline (Ch17, cache nahi) | Cache on (1 MISS + 49 HIT) |
|---|---|---|
| Avg | 11.93 ms | **3.45 ms** (~3.5x) |
| p50 | 11.54 ms | 3.20 ms |
| p95 | 14.84 ms | **3.68 ms** (~4x) |
| Max | 18.27 ms | 15.71 ms (MISS wali request) |
| X-Cache | header hi nahi | MISS 1, HIT 49 |

Imaandari se parho: average HIT-dominated hai, 50 mein se 49
requests MongoDB tak gayin hi nahi. Aik akeli MISS ab bhi poori
baseline qeemat deti hai. Cache tab jeetta hai jab wahi page
baar baar maanga jaye — feed bilkul waisi hi cheez hai.

Cache key fleet par: `feed:page:20:first`, TTL 60 second,
size 4,317 bytes.

Invalidation sequence, sab header se sabit:

```
create post -> MISS, nayi post top par foran
like        -> MISS
comment     -> MISS
view        -> HIT, cached views 0 (asal 1, stale trade-off)
delete      -> MISS, top wapas seed post 0
TTL 5s test -> MISS, HIT, 6 second baad MISS (expiry khud)
flag off    -> MISS, MISS (kabhi HIT nahi)
```

Timings app-server par naape gaye, k6 nahi (stress/monitoring
band; `load-testing/feed-cache.js` tayyar hai, flag off vs on
chalana hai). Cleanup: seed 2000 delete, test user delete,
users 10,002, posts 0, sessions 0, Redis khaali, app band.

## Chalana

```bash
cd chapters/18-feed-cache
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
docker compose up -d redis
FILTER_ENABLED=true BCRYPT_ROUNDS=12 RATE_LIMIT_ENABLED=true \
  MONGO_URI=mongodb://localhost:27017 \
  REDIS_URL=redis://127.0.0.1:6379/0 \
  .venv/bin/uvicorn main:app --host 0.0.0.0 --port 8000
curl -D - -o /dev/null "http://127.0.0.1:8000/api/v1/feed?limit=20" | grep -i x-cache
```

Do dafa chalao: pehle MISS, phir HIT.

## Architect ka faisla

- **Cache-aside rakho, app zimmedar hai.** Database ko cache
  ki khabar nahi hoti.
- **Freshness ka faisla pehle likho:** kya foran fresh chahiye
  (nayi post), kya TTL tak stale chalega (views). Ye faisla
  code se pehle hota hai.
- **TTL safety net hai, invalidation asal freshness hai.**
  Sirf TTL par bharosa matlab nayi post 60 second chhupi.
- **Cache fail-open ho.** Redis gire to app sust ho, band na ho.
- **Header se naapo, andazay se nahi.** HIT/MISS bahar se dikhna
  chahiye.

## Kamzoriyan baaki

- Invalidation `feed:page:*` scan kar ke delete karti hai.
  Pages kam hon to theek hai; pages lakhon ho jayen to
  generational key (key mein version) behtar ho gi.
- Views aur unique views TTL tak stale hain — upar wali
  trade-off, jaan boojh kar.
- `X-Cache` diagnostic hai, security boundary nahi.
- TTL 60 second demo-scale choice hai. Production mein hit
  rate aur write rate naap kar tay karo.
- Feed ab bhi sab ki posts dikhati hai. Agla chapter followers
  hai: sirf followed logon ki feed, wahi cursor, wahi cache
  pattern, lekin har user ki apni key.


## Scale measurement — asal headline (fresh fleet, 2026-12-18)

Har VM **2 core / 913MB RAM**: app 172.31.24.99 (`--workers 2`),
database 172.31.18.35, **cache 172.31.27.91 (sirf Redis)**,
monitoring 172.31.25.94, stress 172.31.24.157. **200,000 posts**,
feed `limit=20`, 30s.

| Feed cache | Users (VU) | Req/s | Avg | p90 | p95 | HIT / MISS |
|---|---|---|---|---|---|---|
| OFF | 50 | 5.61 | 8.84s | 9.13s | 9.32s | 0 / 200 |
| **ON** | 50 | **463.3** | 107.7ms | 92.5ms | **100.6ms** | 13,873 / 50 |
| **ON** | 200 | 333.2 | 598.2ms | 405.5ms | 413.7ms | 9,979 / 80 |

**Wahi machine, 82 guna capacity** (5.6 → 463 req/s). MISS sirf
shuru ki stampede hai (khaali cache par 50 users aik saath, max
9.17s) — ye hadd bhi number mein hai, chhupayi nahi.

### Data / bandwidth

k6: OFF received 940 kB (200 jawab), ON received 65 MB (13,923
jawab) — data zyada kyunke jawab 70 guna zyada. Database VM
counters: OFF har request par DB data **4.78 KB**, ON par **21 B**
— database tak jaane wala data per request takreeban 228 guna kam.

![App feed](images/app-feed.png)

### Commands, tartib se, har VM labelled

**Ye cache wali VM ka terminal hai** (172.31.27.91):

```bash
docker compose -f docker-compose.cache-server.yml up -d
```

**Ye main app wali VM ke terminal par run kar raha hun** (172.31.24.99):

```bash
FILTER_ENABLED=true FILTER_CAPACITY=120000 BCRYPT_ROUNDS=12 RATE_LIMIT_ENABLED=true MONGO_URI=mongodb://172.31.18.35:27017 REDIS_URL=redis://172.31.27.91:6379/0 FEED_CACHE_ENABLED=true .venv/bin/uvicorn main:app --host 0.0.0.0 --port 8000 --workers 2
```

**Ye mera stress server hai, yahan main k6 ki command run kar raha hun** (172.31.24.157):

```bash
BASE_URL=http://172.31.24.99:8000 VUS=50 DURATION=30s k6 run --quiet load-testing/feed-cache.js
```

**Database wali VM ka terminal** (172.31.18.35):

```bash
docker compose -f docker-compose.database-server.yml up -d
```

Cleanup: 200,000 posts delete, Redis flush, users 110,002.
Raw: [`results/`](results/).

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
