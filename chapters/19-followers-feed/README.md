# Chapter 19 — Followers + Followed-Only Feed

Feed sab ki posts dikhati thi. Is chapter mein follow aata
hai: user logon ko follow karta hai, aur Following feed sirf
unhi ki posts dikhati hai. Wahi cursor (Chapter 17), wahi
cache pattern (Chapter 18), aik extra filter:
`username IN following`.

## Concept — fan-out: pull vs push

- **Pull (fan-out on read, ye chapter):** followed feed read
  ke waqt query chalti hai. Write sasta hai, sirf aik follows
  row. Read ki qeemat following count aur posts ke saath
  barhti hai.
- **Push (fan-out on write):** har nayi post har follower ke
  inbox mein copy hoti hai. Read tez, lekin write mehnga,
  storage zyada, background workers chahiye.

Chhoti/medium app ke liye pull sahi hai. Celebrity scale par
(100k followers, har post par) push jeetta hai — aur wahan
queue/workers wala system chahiye hota hai jo aage ke chapters
ka topic hai.

## Kya bana

- `follows` collection: `{follower, following, created_at}`,
  unique compound index `(follower, following)` — duplicate
  follow database level par rukta hai.
- `POST /api/v1/users/{username}/follow` aur `/unfollow`:
  follower hamesha token wala user hai, body se kabhi nahi.
  Upsert idempotent hai, dobara follow par wahi jawab.
  Self-follow 400, ghost user 404, baghair login 401, baghair
  CSRF 403.
- `GET /api/v1/following`: koi user parameter nahi hai,
  username sirf cookie se — doosray ki list dekhne ki jagah hi
  nahi hai (Chapter 16 ka sabak).
- `GET /api/v1/feed/following`: cursor + cache waisa hi, lekin
  **cache key mein username lazmi hai**
  (`feed:following:<user>:<limit>:<cursor>`). Key mein username
  na ho to aik user ki feed doosray ko mil jaye gi — ye privacy
  bug ho ga, sirf ghalat data nahi.
- Invalidation chaura hua: `feed:page:*` ki jagah `feed:*`,
  taake followed-feed keys bhi saaf hon. Follow/unfollow bhi
  invalidate karta hai, warna khaali feed TTL tak HIT milti
  rahe gi.
- Flag `FOLLOW_ENABLED=false` par follow endpoints 404 dete
  hain. Sirf demo ke liye hai.
- Frontend: All Posts / Following toggle, doosray ki post par
  Follow/Unfollow button, aur targeted in-place updates —
  like/comment/delete/follow par poori feed reload nahi hoti.
  Pehle full reload se do maslay thay: Load More ke baad page 1
  par wapas, aur har action par poori page ke views barh jate
  thay. Ab sirf mutasra post badalta hai. Mode badalna ab bhi
  full reload hai, wahan views barhna durust hai.

## Naapa hua nateeja (fresh fleet, 2026-12-18)

Fresh 7-VM fleet (2026-12-18): app wali VM par sirf app
(2 workers), database wali VM par MongoDB primary, replica
wali par copy, cache wali par Redis, monitoring wali par
Prometheus+Grafana, stress wali par k6, Kafka wali aage ke
liye. Sab 2-core/913MB, private IP se baat.


```
baseline: follow 404, following feed 404, follows collection hai hi nahi
alice follow bob+carol, dobara follow bob -> follows docs: 2 (idempotent)
followed feed: 3 posts, authors [carol, bob, bob], 8.3ms — dave/alice nahi
dobara: cache HIT, 3.8ms (cache wali VM par key maujood)
self-follow 400 | ghost 404 | no-login 401 | no-csrf 403
unfollow carol -> 2 posts, authors [bob], MISS (invalidation)
bob nayi post -> alice feed MISS, nayi post sab se upar
```

Seed 20,000 posts (19,980 seed + 20 followed authors ki)
par followed-feed explain (ep19 index-state, sirf
`created_at_-1`; asal fleet par ab ep20 compound index hai
is liye probe collection par naapa gaya):

```
followed feed explain | plan: SORT -> COLLSCAN | docs examined: 20000 returned: 20 | 21ms
indexes: ['_id_', 'created_at_-1']
```

**Ye jaan boojh kar fix nahi kiya gaya.** `username` par index
nahi hai, is liye query poori collection chhaanti hai — 20
posts ke liye 20,000 examine (1,000x kaam). Ye agle chapter (database
indexing) ka naapa hua starting problem hai. Pehle masla
naapo, phir auzaar lagao.

Per-user cache keys fleet par:

```
redis feed keys (cache wali VM): ['feed:following:ep19fresh_alice:20:first',
                  'feed:following:ep19fresh_dave:20:first']
dave posts: 0 (kisi ko follow nahi karta)
```

| | Pull (ye chapter) | Push (celebrity scale) |
|---|---|---|
| Write cost | Sasta: aik follows row | Mehnga: har follower ke inbox mein copy |
| Read cost | Following + posts ke saath barhta hai | Tez: inbox tayyar hai |
| Storage | Sirf original post | Har follower ke liye copy |
| Extra system | Koi nahi | Background workers / queue |
| Kab jeetta hai | Chhoti/medium app | 100k followers wali post |

Follow button/toggle browser mein recording par dikhen ge;
server ka saboot upar hai. Test users, un ki posts/follows aur
seed/probe data cleanup mein delete kar diye.

## Chalana

```bash
cd chapters/19-followers-feed
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
docker compose up -d redis
FILTER_ENABLED=true BCRYPT_ROUNDS=12 RATE_LIMIT_ENABLED=true \
  MONGO_URI=mongodb://localhost:27017 \
  REDIS_URL=redis://127.0.0.1:6379/0 \
  .venv/bin/uvicorn main:app --host 0.0.0.0 --port 8000
```

Frontend badla hai to hard refresh (Ctrl+Shift+R) lazmi.

## Architect ka faisla

- **Pehle pull, push tab jab scale maange.** Push ka matlab
  queue, workers aur storage ka poora system hai — zaroorat se
  pehle mat banao.
- **Per-user data ki cache key mein user lazmi hai.** Ye
  privacy ka sawal hai, performance ka nahi.
- **Duplicate database par roko.** Unique index app ke check
  se zyada pakka hai.
- **Parameter hi na do jahan IDOR ghus sakta hai.**
  `/api/v1/following` cookie se chalta hai, id se nahi.
- **Masla naap kar chhoro, andazay se fix mat karo.**
  COLLSCAN naapa hai (20,000 examined), indexing chapter usi ko khatam kare ga.

## Kamzoriyan baaki

- Followed feed COLLSCAN karti hai (20,000 examined, 20
  returned) — `username` par index nahi. Agla chapter.
- "N new posts" wala button nahi bana, jaan boojh kar: refresh
  par nayi posts dikh jati hain. Auto-insert parhte hue content
  ko neeche dhakelta hai, is liye barri apps button chunti hain.
- Views/unique views cache TTL tak stale hain (Chapter 18 wali
  trade-off, yahan bhi).
- Follower count / profile page abhi nahi hai — feature ka
  agla qadam hai, concept ka nahi.


## Fresh fleet topology (2026-12-18)

Har VM 2 core / 913MB RAM, har kaam ki apni machine: app 172.31.24.99 (`--workers 2`), database 172.31.18.35, **cache 172.31.27.91 (sirf Redis — followers feed ka cache yahin hai)**, monitoring 172.31.25.94, stress 172.31.24.157. Per-server compose files chapter root mein hain, har file ke header mein VM labelled hai.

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
