# Chapter 24 — Kafka: Async Likes

Aakhri chapter. Like ab request ke andar MongoDB nahi
likhta: event ban kar Kafka topic `post-likes` mein
jata hai, consumer baad mein lagata hai. Jawab mein
count purana aata hai — eventual consistency, ye async
ki qeemat hai.

## Headline — machine configuration aur pehle/baad

Har VM **2 CPU / 913MiB RAM**. k6 stress server se,
app app wali VM par, wahi test dono taraf, 20 second
har run, stepwise ramp jab tak choke na kare:

| Users (k6 VUs) | Sync like (pehle) avg / p90 / p95 / req-s | Async like (baad) avg / p90 / p95 / req-s |
|---|---|---|
| 10 | 40.0 / 52.9 / 58.0 ms / 245 | 33.4 / 42.4 / 46.9 ms / 294 |
| 50 | 226.2 / 279.7 / 300.1 ms / 217 | **159.9 / 200.7 / 220.4 ms / 307** |
| 100 | 430.4 / 501.3 / 533.3 ms / **227 (ceiling)** | **331.2 / 386.6 / 403.8 ms / 296** |
| 200 | — (100 par hi choke) | 715.4 / 780.3 / 822.8 ms / 273 |

Errors dono taraf **0.00%** har run mein. Raw k6
terminal output har run ka:
`results/` (supporting raw evidence),
`results/` (supporting raw evidence)
(baaki runs bhi `results/` mein hain).

Imaandari se: throughput ka farq **1.35x** hai, 10x
nahi — kyunke dono taraf app wali VM ka CPU ceiling
hai (session + post read dono raaston par hain). Kafka
ka asal kamaal neeche hai.

## Asal kamaal — burst absorption

Consumer **band** karke 5,000 alag users ke like events
bheje:

```
sent 5000 events seconds=0.36 events_per_sec=14025
likes-group  post-likes  0  CURRENT-OFFSET 34922  LOG-END-OFFSET 39922  LAG 5000
```

App ne saaray likes qabool kar liye, database par
likhai ka bojh **zero** tha jab tak consumer band raha.
Consumer on kiya, 45 second ke andar lag **5000 → 0**,
`liked_by` count **1 → 5001** bilkul exact, aik bhi
event gum nahi hua. Phir wahi 5,000 events **dobara**
bheje (duplicate replay): count **5001 hi raha**,
consumer ne 5,000 `skip duplicate` log kiye — `$addToSet`
ki wajah se duplicate event be-zarar hai.

Yehi wo farq hai jo viewer ko dikhna chahiye: **sync
mein database sust ho to user sust hota hai; async mein
burst Kafka mein khara rehta hai aur database apni
raftaar se khaata hai.** Raw:
`results/` (supporting raw evidence),
`results/` (supporting raw evidence),
`results/` (supporting raw evidence)

## Topology — konsi file konsi VM par

| VM | Private IP | Kya chalta hai |
|---|---|---|
| App wali VM (app-server) | 172.31.24.99 | app (uvicorn :8000), `KAFKA_LIKES_ENABLED=true/false` |
| Database wali VM (database-server) | 172.31.18.35 | MongoDB PRIMARY |
| Replica wali VM (replica-server) | 172.31.28.7 | MongoDB SECONDARY + ARBITER |
| Cache wali VM (cache-server) | 172.31.27.91 | sirf Redis |
| Kafka wali VM (kafka-server) | 172.31.20.52 | sirf Kafka broker (`kafka/docker-compose.kafka-server.yml`, :9092) |
| Grafana wali VM (monitoring-server) | 172.31.25.94 | sirf Prometheus + Grafana |
| Stress server (stress-testing) | 172.31.24.157 | k6 (`load-testing/kafka-likes.js`) |

Consumer pehle app wali VM par rakha tha — wo app ka
CPU kha raha tha (async 100 VU p95 477.7ms). Database
wali VM par le jane se p95 403.8ms ho gaya. **Consumer
alag machine par rakho.** Raw:
`results/` (supporting raw evidence)

Hadd: single broker, RF 1, heap 256M. Production mein
3 brokers, RF 3, `acks=all`. Broker gir jaye to produce
ruk jaye ga — ye hadd saaf hai.

## Khud chalana hai to — exact commands, order mein

1. **Ye Kafka wali VM ka terminal hai**, yahan Kafka
   broker start kar raha hun:
   

```bash
KAFKA_BIND=172.31.20.52 KAFKA_ADVERTISED_HOST=172.31.20.52 docker compose -f kafka/docker-compose.kafka-server.yml up -d
```

2. **Ye main app wali VM ke terminal par run kar raha
   hun** (async mode):
   

```bash
KAFKA_LIKES_ENABLED=true KAFKA_BOOTSTRAP_SERVERS=172.31.20.52:9092 MONGO_URI="mongodb://172.31.18.35:27017,172.31.28.7:27017/?replicaSet=rs0&readPreference=secondaryPreferred" REDIS_URL=redis://172.31.27.91:6379/0 uvicorn main:app --host 0.0.0.0 --port 8000
```

   Sync naapna ho to sirf `KAFKA_LIKES_ENABLED=false`.
3. **Ye main app wali VM ka terminal hai**, yahan
   consumer chala raha hun:
   

```bash
MONGO_URI="mongodb://172.31.18.35:27017,172.31.28.7:27017/?replicaSet=rs0" KAFKA_BOOTSTRAP_SERVERS=172.31.20.52:9092 REDIS_URL=redis://172.31.27.91:6379/0 python3 consumer.py
```

4. **Ye mera stress server hai, yahan main k6 ki command
   run kar raha hun:**
   

```bash
k6 run -e BASE_URL=http://172.31.24.99:8000 -e VUS=100 -e DURATION=20s -e USERNAME=<user> -e PASSWORD=<pass> -e POST_ID=<id> load-testing/kafka-likes.js
```

   VUS 10 → 50 → 100 → 200 barhao, har run se pehle
   `free -m` app wali VM par dekho.
5. **Ye Kafka wali VM ka terminal hai**, yahan lag
   dekh raha hun:
   

```bash
docker exec social-lab-kafka /opt/kafka/bin/kafka-consumer-groups.sh --bootstrap-server 172.31.20.52:9092 --describe --group likes-group
```


Load test mein `RATE_LIMIT_ENABLED=false` rakha tha
warna login rate limit naap bigaar deta — production
mein rate limit on rehta hai.

## Cleanup

App, consumer, Kafka band (`down -v`), test user/post/
sessions delete, counts wapas **users 10,002, posts 0,
sessions 0**, rs0 healthy, Prometheus/Grafana chalte
rahe. Raw: `results/` (supporting raw evidence)

Grafana screenshot nahi ban saka: image renderer plugin
installed nahi (`No image renderer available`) aur
headless browser maujood nahi tha. Dashboard ke metrics
Prometheus se verify kiye (`up=1`, target
172.31.24.99:8000 healthy) —
`results/` (supporting raw evidence).
Nakli screenshot nahi banaya.

## Architect ka faisla

- **Kafka throughput ka jadoo nahi, shock absorber hai.**
  Burst, consumer downtime, database ki hifazat — ye
  teen cheezein khareedta hai, qeemat eventual consistency.
- **Duplicate se daro mat, idempotent bano.** `$addToSet`
  ne 5,000 duplicate events be-zarar kar diye.
- **Consumer alag machine par**, warna wo app ka CPU
  kha kar async ka faida kha jata hai.
- **Lag hi health hai.** Lag barh raha hai to consumer
  peeche hai — ye number dashboard par hona chahiye.

## Kamzoriyan baaki

- Single broker RF1: broker gira to likes ruken ge.
- Like ka jawab purana count deta hai; UI ko ye qabool
  karna pare ga ya optimistic update lagana pare ga.
- Session/post reads ab bhi har request par database ko
  chhuti hain — app CPU hi asal ceiling hai, agla
  qadam wahan hai (cache/connection pooling).


## Scale measurement — asal headline (fresh fleet, 2026-12-18)

Har VM **2 core / 913MB RAM**, har kaam ki apni machine: app
172.31.24.99 (`--workers 2`, consumer yahin), database
172.31.18.35, replica 172.31.28.7, cache 172.31.27.91,
**kafka 172.31.20.52 (sirf broker)**, monitoring 172.31.25.94,
stress 172.31.24.157.

| Like rasta | Users | Req/s | Avg | p95 | k6 data received | Lag |
|---|---|---|---|---|---|---|
| Sync (Mongo write) | 50, 30s | 401.5 | 123.0ms | 168.7ms | 6.4 MB | — |
| Async (Kafka event) | 50, 30s | 407.3 | 121.2ms | 183.9ms | 6.5 MB | 0 |
| **Async, consumer BAND** | 50, 20s | **491.0** | 100.1ms | 153.6ms | 5.3 MB | **9,987** |

Imaandari: Kafka ne rate nahi barhaya — app CPU ceiling hai dono
taraf. Asal saboot burst hai: consumer band, 9,988 likes qabool,
errors zero, lag 9,987 queue mein khara; consumer on → 45s ke
andar lag **0**, aik event gum nahi. Kafka shock absorber hai,
throughput ka jadoo nahi.

![App feed](images/app-feed.png)

### Commands, tartib se, har VM labelled

**Ye Kafka wali VM ka terminal hai** (172.31.20.52, sirf broker):

```bash
KAFKA_BIND=172.31.20.52 KAFKA_ADVERTISED_HOST=172.31.20.52 docker compose -f kafka/docker-compose.kafka-server.yml up -d
```

**Ye main app wali VM ke terminal par run kar raha hun** (172.31.24.99):

```bash
FILTER_ENABLED=true FILTER_CAPACITY=120000 BCRYPT_ROUNDS=12 RATE_LIMIT_ENABLED=true MONGO_URI='mongodb://172.31.18.35:27017,172.31.28.7:27017/?replicaSet=rs0' REDIS_URL=redis://172.31.27.91:6379/0 FEED_CACHE_ENABLED=false KAFKA_LIKES_ENABLED=true KAFKA_BOOTSTRAP_SERVERS=172.31.20.52:9092 .venv/bin/uvicorn main:app --host 0.0.0.0 --port 8000 --workers 2
```

```bash
MONGO_URI='mongodb://172.31.18.35:27017,172.31.28.7:27017/?replicaSet=rs0' KAFKA_BOOTSTRAP_SERVERS=172.31.20.52:9092 REDIS_URL=redis://172.31.27.91:6379/0 .venv/bin/python consumer.py
```

**Ye mera stress server hai, yahan main k6 ki command run kar raha hun** (172.31.24.157):

```bash
BASE_URL=http://172.31.24.99:8000 VUS=50 DURATION=30s USERNAME=<user> PASSWORD=<password> POST_ID=<post-id> k6 run --quiet load-testing/kafka-likes.js
```

Cleanup: test user/post delete, users 110,002, posts 0.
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
