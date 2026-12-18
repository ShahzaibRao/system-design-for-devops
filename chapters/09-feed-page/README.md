# Chapter 09 — Feed Page

Aath chapters tak app mein sirf signup/login tha — user andar
aata tha, lekin andar kuch tha hi nahi. Ye chapter app ko asal
kaam deta hai: Instagram jaisi feed, posts, likes, comments aur
views. Pehle API, phir browser page jo usi API ko bulata hai.
Plain HTML, CSS, JavaScript — koi framework nahi.

## Code mein kya badla

- `main.py`: nayi `posts` collection MongoDB mein. Har post aik
  document hai: `username`, `content`, `created_at`,
  `liked_by` (list), `comments` (list, post ke andar hi),
  `views` (count). `created_at` par descending index hai taake
  feed newest-first baghair poori collection sort kiye mil jaye.
- Endpoints: `POST /api/v1/posts` (201), `GET /api/v1/feed`
  (newest first, limit 20), `POST /api/v1/posts/{id}/like`,
  `POST /api/v1/posts/{id}/comment`,
  `POST /api/v1/posts/{id}/view`.
- **Like idempotent hai:** `likes_count` alag counter nahi,
  `liked_by` ki length hai — alag counter bug se list se drift
  kar sakta hai, length hamesha sach hai. Like `$addToSet` se
  hota hai, jo atomic hai: pehle-parho-phir-likho wala tareeqa
  parallel likes mein race kar jata hai (Chapter 07 ka sabak).
- **Comment post document ke andar hai**, alag collection nahi.
  Feed ke saath comments muft mil jate hain. Lekin comments
  lakhon ho jayen to document phool jaye ga (MongoDB ki 16MB
  document limit) — tab alag collection chahiye ho gi.
- **View total hai:** `$inc` atomic hai, lekin refresh bhi
  ginna jata hai, aik hi banda sau dafa bhi. Unique views
  (HyperLogLog) aage ka chapter hai.
- `frontend/feed.html`, `frontend/feed.js`, `frontend/feed.css`
  naye files hain. User ka likha hua hamesha `textContent` se
  dikhta hai, inner-HTML se kabhi nahi — post ka content user
  ka hai, usay HTML samajh kar chalana XSS ka darwaza hai
  (Chapter 11). Views sirf page load par barhtay hain,
  like/comment ke refresh par nahi, warna har like view bhi
  phula deta.
- Feed ke metrics bhi juday: `sociallab_post_total`,
  `sociallab_feed_request_total`,
  `sociallab_feed_duration_seconds`. Jo naapa nahi, wo
  production mein andhere mein hai (Chapter 05).

## Chalana

```bash
cd chapters/09-feed-page
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
FILTER_ENABLED=true BCRYPT_ROUNDS=12 RATE_LIMIT_ENABLED=true \
  MONGO_URI=mongodb://localhost:27017 \
  .venv/bin/uvicorn main:app --host 0.0.0.0 --port 8000
# browser mein: http://127.0.0.1:8000/static/feed.html
```

```bash
curl -X POST http://127.0.0.1:8000/api/v1/posts \
  -H 'Content-Type: application/json' \
  -d '{"username":"ali","content":"Hello from Social Lab, first post"}'
curl http://127.0.0.1:8000/api/v1/feed
curl -X POST http://127.0.0.1:8000/api/v1/posts/<POST_ID>/like \
  -H 'Content-Type: application/json' -d '{"username":"rao"}'
curl -X POST http://127.0.0.1:8000/api/v1/posts/<POST_ID>/comment \
  -H 'Content-Type: application/json' \
  -d '{"username":"ali","text":"Nice post"}'
curl -X POST http://127.0.0.1:8000/api/v1/posts/<POST_ID>/view
```

## Asal test (fleet par verify kiya gaya, 2026-12-17)

App app-server (2 CPU, 913Mi RAM) par thi, MongoDB
database-server par alag machine mein, 10,002 users pehle se
thay, posts zero thay. Test curl se hua — browser interaction
curl se test nahi hoti, ye hadd neeche saaf likhi hai.

| Flow | Jawab | Waqt |
|---|---|---|
| Post create x3 (ep09alice/bob/carol) | 201, likes 0, views 0, comments [] | 3.6–4.4ms |
| Feed | 200, order carol → bob → alice (newest first) | 5.4ms |
| Like pehli dafa | likes_count 1 | 5.5ms |
| Like wahi user dobara | likes_count phir bhi 1 (idempotent) | 4.2ms |
| Like doosra user | likes_count 2 | — |
| Comment | comments 1, text aur username sahi | 5.2ms |
| View x3 | views 1 → 2 → 3 (refresh bhi ginna) | — |
| Khaali content | 400 `username and content are required` | — |
| Khaali comment | 400 `comment text is required` | — |
| Ghalat shakal ki id | 404 `post not found` (500 nahi) | — |
| Na-maujood id | 404 `post not found` | — |
| Baghair login kisi ke naam se post | **201** — session nahi hai, yehi kamzori hai | — |
| Feed page files | feed.html 1072B, feed.js 5002B, feed.css 665B, sab 200 | 1.9–7.0ms |

### Parallel test — race ka saboot

- 20 like aik hi user se aik saath, nayi post par:
  `likes_count: 1`, `liked_by: ['ep09alice']`. `$addToSet`
  atomic hai, is liye count phisla nahi.
- 50 views aik saath: `views: 50`, bilkul exact. `$inc`
  atomic hai, kisi ka count khaya nahi gaya.

### 1005 posts par feed — limit aur index

1000 seed posts daal kar total 1005 kiya, phir feed paanch
dafa naapa: 3.5–4.5ms, har dafa sirf 20 posts, size 3810
bytes. MongoDB explain ne wajah bhi dikhayi:

```
stage: LIMIT
 stage: FETCH
 stage: IXSCAN created_at_-1
totalKeysExamined: 20 totalDocsExamined: 20 nReturned: 20
```

1005 posts mein se sirf 20 keys dekhi gayin — index ne sort
ka kaam khatam kar diya, limit ne jawab ka size band kar diya.
Metrics mein `sociallab_post_total 5.0`,
`sociallab_feed_request_total 9.0` aur feed duration ke saaray
9 samples 5ms wali bucket mein scrape hue.

### Browser wali hadd, imaandari se

Curl page ka HTML, CSS aur JavaScript la sakta hai, lekin
button dabana, Like par count badalna, comment likhna —
browser interaction hai, curl se verify nahi hoti. Is ki
jagah verify kiya gaya: `feed.js` `node --check` pass, served
file mein fetch URLs backend routes se exact miltay hain,
`textContent` har jagah hai, inner-HTML count zero hai, aur
page jin API flows ko bulata hai wo sab curl se chalaye gaye.
Asal browser recording par dikhe ga. Test posts saaf kar diye
(1005 deleted), users wapas 10,002, posts zero, app band,
MongoDB database-server par chalta raha.

### Load numbers ki hadd

Upar walay timings app-server ke andar se curl se naapay gaye
single-request samples hain, k6 load metrics nahi. Asal load
test stress-testing VM se k6 se chalta hai (avg, p90, p95,
req/s, error rate, before/after comparison). Wo machine
2026-12-17 ko band thi, is liye numbers invent nahi kiye.
Script tayyar hai: `load-testing/feed.js` — stress VM par


```bash
k6 run -e BASE_URL=http://<app-server-ip>:8000 load-testing/feed.js
```


## Architect ka faisla

- **API pehle, page baad mein.** Feed ki logic curl se pakki
  ho jaye to browser ka bug backend ka bug nahi lagta. Page
  sirf usi API ka chehra hai (Chapter 08 ka usool).
- **Atomic operator, apna check nahi.** Like par
  check-then-push race hai; `$addToSet` aur `$inc` database
  ke andar aik hi qadam mein hote hain. Parallel test ne
  saboot diya: 20 likes → 1, 50 views → 50.
- **Count list se nikalo, alag counter mat rakho** — jahan
  list maujood hai. `likes_count = len(liked_by)` kabhi
  drift nahi karta. Views ke liye list nahi hai, is liye
  wahan counter hi hai, aur wahi us ki kamzori hai (unique
  nahi hai).
- **Limit lazmi hai, index lazmi hai.** Baghair limit feed
  lakhon posts bhej de gi; baghair index har request sort
  kare gi. 1005 posts par 20 keys examined is ka saboot hai.
  Pagination (cursor) aage aaye ga, limit us ka badal nahi,
  sirf pehli hifazat hai.
- **Comments document ke andar — abhi.** Chhotay size par
  join bach jata hai. Document phoolnay lagay (16MB limit)
  to alag collection. Pehle masla, phir auzaar.
- **`textContent` hamesha.** User ka text kabhi HTML nahi
  banta. Ye aik line Chapter 11 ke hamlay ko pehle din se
  rok rahi hai.

## Kamzoriyan baaki

- **Session nahi hai.** Username request body/form se aata
  hai — koi bhi kisi ke naam se post, like, comment kar sakta
  hai, test mein 201 ke saath saboot diya. Ye Chapter 10 ka
  kaam hai.
- Views total hain, unique nahi — refresh ginna jata hai.
  HyperLogLog wala chapter aage hai.
- Followers nahi hain — feed sab ki posts dikhati hai,
  sirf followed users ki nahi.
- Pagination nahi, sirf limit 20 hai. Edit/delete nahi hai.
- Like wapas lena (unlike) nahi hai.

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
k6 stress VM 172.31.24.157 se, users 110,002 base,
`FILTER_CAPACITY=120000`.

| Flow | Jawab | Waqt/Number |
|---|---|---|
| Post ×3 / feed newest-first | 201 / 200 | ~3.1–3.5ms / 2.7ms |
| Like / dobara like (idempotent) | count 1 / 1 | 6.8ms / 3.4ms |
| 20 parallel likes, 1 user | likes_count 1 | exact |
| 50 parallel views | views 50 | exact |
| 1000 seed posts, feed (limit 20) | 200, 3561B | ~3.3ms, explain keys 20/1007 |
| k6 feed, stress VM, 20 VU 30s | 5,627 req, error 0% | avg 6.11ms, p90 10.15ms, p95 12.64ms, 186.9 req/s |
| Baghair login post (kamzori) | 201 | 3.6ms — Chapter 10 band kare ga |

![Feed browser](screenshots/browser-feed.png)
