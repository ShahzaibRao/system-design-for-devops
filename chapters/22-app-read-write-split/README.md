# Chapter 22 — App-Level Read/Write Split

Chapter 21 mein replica set ban gaya, election bhi ho gaya,
lekin app phir bhi 500 deti rahi — kyunke usay replica set ka
pata hi nahi tha. Is chapter mein app ko pata diya: URI mein
`replicaSet=rs0&readPreference=secondaryPreferred`. Aur isi
dauran aik asli bug mila jo measurement se pakra gaya aur fix
hua.

## Concept — faisla driver karta hai

Replication routing ka faisla nahi karti. **App ka driver
(PyMongo)** karta hai: write hamesha primary par jata hai,
read kahan se aaye ye `readPreference` tay karta hai
(`primary` / `secondary` / `secondaryPreferred`).

- `replicaSet=rs0` URI mein ho to driver teeno members ko
  janta hai. Primary gir jaye to naya primary khud dhoond
  leta hai — app code wahi ka wahi.
- `readPreference=secondaryPreferred` ho to aam reads
  secondary se aati hain. Primary writes ke liye halka
  rehta hai. Secondary na ho to primary se parh leta hai
  (preferred, lazmi nahi).
- Qeemat: secondary peeche ho sakta hai (lag). Jo read apni
  hi write ke foran baad hai, wo stale aa sakti hai.

## Naapa hua nateeja (fleet, 2026-12-17)

Local measurement, k6 nahi (stress/monitoring band;
`load-testing/read-write-split.js` tayyar hai). Feed cache
band rakha (`FEED_CACHE_ENABLED=false`) warna HIT MongoDB
tak jata hi nahi. Wahi test dono taraf: 300 feed requests,
10 workers, 60 seed posts.

| | Primary reads | secondaryPreferred |
|---|---|---|
| Requests | 300 (sab 200) | 300 (sab 200) |
| Avg / p90 / p95 | 79.31 / 94.85 / 108.17 ms | 84.12 / 103.47 / 114.04 ms |
| Req/s | 124.68 | 117.49 |
| Primary queries | **+305** | **+0** |
| Secondary queries | +2 | **+305** |

Counters `db.serverStatus().opcounters.query` se liye.
+305 = 300 requests + 5 warmup. Aik setting se routing
poori tarah palat gayi.

Imaandari se: **time ka farq na hone ke barabar hai, balke
secondary wala run zara sust tha.** Secondary app wali
machine par hi hai, app ke saath CPU baant-ta hai, aur feed
ka bara kharcha Redis PFCOUNT calls hain jo dono taraf
barabar hain. Asal faida counters mein hai: primary ab
reads se azaad hai, writes ke liye us ke paas poori
capacity hai. Production mein (alag machines, bara load)
yehi farq app ko zinda rakhta hai.

Aik measurement ghalti bhi hui: pehli secondaryPreferred run
asal mein purani app par chali thi (pkill pattern ghalat,
nayi app bind hi nahi hui, log mein "address already in
use"). Counters ne jhoot pakar liya — routing palti hi nahi
thi. Script theek karke dobara naapa. **Counters na hote to
ghalat nateeja script mein chala jata.**

## Bug — stale read se 500

Purana code (Chapter 21 wala) secondaryPreferred par chala
kar 200 parallel post creates kiye, 10 workers:

```
creates 200 codes {500: 21, 201: 179}
posts total 260 writetest 200
```

21 responses 500 the, lekin posts phir bhi 200 ban gaye.
Traceback ne wajah bata di, andaza nahi lagana para:

```
File "main.py", line 857, in create_post
    return post_to_dict(post)
File "main.py", line 805, in post_to_dict
    "id": str(post["_id"]),
TypeError: 'NoneType' object is not subscriptable
```

Insert primary par hua, us ke foran baad wali re-read
secondary se gayi, post wahan abhi replicate nahi hui thi,
`post` None aaya, crash. Ye **read-after-write** ka classic
masla hai: apni hi likhi cheez foran parhna ho to secondary
par bharosa nahi kar sakte.

## Fix — read-after-write PRIMARY se

`main.py` mein 6 jagah `ReadPreference.PRIMARY` override
laga, baaki reads secondaryPreferred par rehti hain:

- `create_post` ki re-read (bug wali jagah)
- `like_post`, `comment_post`, `view_post` ki re-reads
  (warna jawab mein purana count/comment/views aata)
- `get_post_or_404` existence check (taaza post par foran
  like aaye to jhoota 404 na mile)
- `get_username_from_cookie` session read (login ke foran
  baad session secondary par na mile to user 401 kha jaye;
  auth read chhoti aur ahem hai)

Wahi test fix ke baad:

```
creates 200 codes {201: 200}
posts total 260 writetest 200
```

200 ke 200 kamyab. Feed jaisi bari, stale-qabool reads
secondary par rehti hain; sirf wo reads primary par hain
jin ka taaza hona zaroori hai. Yehi read/write split ka
asal hunar hai: **har read ko aik jaisa mat samjho.**

## Failover — ab app bachti hai

Feed cache band, har second feed poll karte hue primary
band kiya. Chapter 21 mein yehi test 500/30.24s tha. Ab:

- Feed **har poll par 200** raha (6–9ms), election se pehle
  bhi, kyunke reads local secondary se aa rahi theen.
- Naya primary (mongo2) elect hone ke baad post create bhi
  **201** (37ms) — driver ne naya primary khud dhoond liya,
  app restart nahi karni pari.
- Primary wapas aaya to SECONDARY bana, `rs.stepDown()` se
  primary database-server par wapas, feed 200.

Cache wapas ON karke sanity: pehli feed MISS, doosri HIT,
200. Kuch tootta nahi.

## Chalana

```bash
# app-server par (replica set Chapter 21 wala chalta ho)
MONGO_URI="mongodb://<db-ip>:27017,<app-ip>:27017,<app-ip>:27018/?replicaSet=rs0&readPreference=secondaryPreferred" \
REDIS_URL=redis://<db-ip>:6379/0 \
  .venv/bin/uvicorn main:app --host 0.0.0.0 --port 8000
```

Baseline naapna ho to URI se `readPreference` hata do
(default primary hai), cache band karo, wahi load chalao,
counters dono taraf note karo.

## Architect ka faisla

- **URI hi failover hai.** Replica set banana kaafi nahi,
  driver ko teeno members aur set ka naam batao.
- **Reads baanto, lekin har read aik jaisi nahi.** Feed
  stale qabool kar sakti hai, read-after-write aur auth
  nahi. Override wahan lagao jahan taazgi zaroori hai.
- **Counters se saboot lo.** Routing ka daawa timing se
  nahi, opcounters se sabit hota hai — aur wahi ghalat
  measurement bhi pakarta hai.
- **Cache test ko jhoota kar sakta hai.** Database ka rasta
  naapna ho to cache band karo.

## Kamzoriyan baaki

- Secondary app wali machine par hai; timing ka faida yahan
  nazar nahi aaya. Alag machine par secondary ho to read
  load asal mein bat-ta hai.
- Session reads primary par hain — har authenticated request
  primary ko chhuti hai. Scale par ye bhi bojh ban sakta
  hai; wahan session cache ya readConcern ka sochna pare ga.
- Writes ab bhi aik primary par hain. Read split writes
  scale nahi karta — us ke liye sharding hai (Chapter 23).
- `secondaryPreferred` stale feed de sakta hai: nayi post
  feed mein chand lamhay dair se dikh sakti hai. Cache
  invalidation ke bawajood ye window rehta hai; qabool
  karna product ka faisla hai.


## Scale measurement — asal headline (fresh fleet, 2026-12-18)

Har VM **2 core / 913MB RAM**: app 172.31.24.99 (`--workers 2`),
**database 172.31.18.35 (PRIMARY)**, **replica 172.31.28.7
(SECONDARY + ARBITER, is chapter ke liye alag machine)**,
cache 172.31.27.91, monitoring 172.31.25.94, stress
172.31.24.157. **200,000 posts**, 50 users, 30s, feed cache band.

| readPreference | Req/s | Avg | p95 | Primary query delta | Secondary query delta | Primary bytesOut delta |
|---|---|---|---|---|---|---|
| primary | 228.5 | 218.3ms | 316.3ms | **+6,879** | +58 | +27.8 MB |
| **secondaryPreferred** | 233.1 | 214.0ms | 301.5ms | **+0** | **+7,023** | **+162 KB** |

Imaandari: rate taqreeban wahi hai — rukawat app CPU hai, database
nahi. Faida bojh baantna hai: saari reads secondary par, primary
writes ke liye halka, primary se nikalne wala data 27.8 MB se
162 KB.

### Failover saboot

Primary container stop → 15s baad feed **HTTP 200, 8ms**,
secondary PRIMARY ban gaya. Primary wapas start → dobara PRIMARY,
secondary apni jagah. Raw: [`results/failover.txt`](results/failover.txt).

![App feed](images/app-feed.png)

### Commands, tartib se, har VM labelled

**Database wali VM ka terminal** (172.31.18.35, PRIMARY):

```bash
docker compose -f docker-compose.database-server.yml up -d
```

**Ye replica wali VM ka terminal hai** (172.31.28.7, SECONDARY + ARBITER):

```bash
docker compose -f docker-compose.replica-server.yml up -d
```

**Ye main app wali VM ke terminal par run kar raha hun** (172.31.24.99):

```bash
FILTER_ENABLED=true FILTER_CAPACITY=120000 BCRYPT_ROUNDS=12 RATE_LIMIT_ENABLED=true MONGO_URI='mongodb://172.31.18.35:27017,172.31.28.7:27017/?replicaSet=rs0&readPreference=secondaryPreferred' REDIS_URL=redis://172.31.27.91:6379/0 FEED_CACHE_ENABLED=false .venv/bin/uvicorn main:app --host 0.0.0.0 --port 8000 --workers 2
```

**Ye mera stress server hai, yahan main k6 ki command run kar raha hun** (172.31.24.157):

```bash
BASE_URL=http://172.31.24.99:8000 VUS=50 DURATION=30s k6 run --quiet load-testing/feed-cache.js
```

Cleanup: 200,000 posts delete, users 110,002, replica set chalta
rehta hai. Raw: [`results/`](results/).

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
