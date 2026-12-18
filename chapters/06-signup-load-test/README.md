# Chapter 06 — Signup Load Test (bcrypt cost)

Episode 5 mein username check naapa tha: 96.5 request har second,
average 2.56ms. Lekin signup abhi tak andhere mein tha. Signup aur
check aik jaisay kaam nahi hain. Check sirf parhta hai. Signup
password ko bcrypt se hash karta hai, aur bcrypt jaan boojh kar
sust hai.

Is chapter mein teen kaam hain:

1. **Signup load test** — k6 se 150 asal signups, har iteration ka
   username unique, taake bcrypt wala raasta har dafa chale.
2. **Signup/login metrics** — Chapter 5 ke metrics ke saath ab
   signup aur login ki ginti aur waqt bhi naapay jate hain.
3. **bcrypt cost ka tajurba** — cost ghatao/barhao to throughput
   par kya hota hai, aur ye qeemat kyun deni parti hai.

## Code mein kya badla (main.py)

- `BCRYPT_ROUNDS` env, default **12** — yehi production wali
  setting hai. Cost 1 barhana matlab kaam dugna. Env sirf is liye
  hai taake load test mein naap saken. Production mein cost ghata
  kar speed lena password ki hifazat bechna hai.
- Signup ab `bcrypt.gensalt(rounds=BCRYPT_ROUNDS)` istemal karta hai.
- Naye metrics: `sociallab_signup_total{result=created|taken}`,
  `sociallab_signup_duration_seconds`,
  `sociallab_login_total{result=success|failed}`,
  `sociallab_login_duration_seconds`.
- Histogram buckets jaan boojh kar baray hain
  (0.05s se 5s tak). Default buckets millisecondon ke hain,
  bcrypt wala kaam second ke hison mein hota hai — default rakhtay
  to saaray signup aik hi dabay mein girte aur p95 bekaar ho jata.
- Grafana dashboard mein 4 naye panels (kul 8): signups per second,
  signup duration p95, logins per second, login duration p95.
  Dashboard as code hai, `observability/grafana/dashboards/` mein.

Bahar ka jawab nahi badla: signup 201, duplicate 400, login 200,
ghalat password 401 — sab waisa hi hai.

## Load test (load-testing/signup.js, login.js)

Signup script: 10 virtual users, kul 150 iterations, har iteration
ke baad 0.1s sleep. Har username unique hai:
`loadtest6_<RUN_ID>_<VU>_<ITER>`, email bhi unique, password sab ka
`12345`. Har jawab check hota hai: status 201 aur username wahi
jo bheja tha.

Unique username zaroori hai. Naam dobara istemal karo to signup
"username taken" par ruk jaye ga, bcrypt chale ga hi nahi, aur tum
signup nahi sirf inkaar naap rahe ho ge. Saboot neeche hai:
duplicate signup sirf 4.3ms mein wapas aaya, asal signup 308ms mein.

`RUN_ID` har run par badlo, maslan `RUN_ID=$(date +%s)`, warna
doosra run pehle run ke naamon se takraye ga.

Login script: aik hi maujooda user (`USERNAME` env se) baar baar
login karta hai, 10 VU, 100 iterations. Login par bhi bcrypt ka
wahi kharcha hai — `checkpw` hash dobara bana kar milata hai.

```bash
docker run --rm --network host \
  -v "$PWD/load-testing:/scripts:ro" \
  -e BASE_URL=http://127.0.0.1:8000 \
  -e RUN_ID=$(date +%s) \
  grafana/k6:latest run /scripts/signup.js
```

**Topology ki imaandari:** test mein k6 app-server par hi chala
(stress-testing server band tha). Recording mein k6 alag
stress-testing server par chalega aur `BASE_URL` app-server ka
private IP ho ga, jaise `http://172.31.24.99:8000`. Load bhejne
wala aur load lene wala aik hi chhoti machine par hon to dono aik
doosray ki CPU khaate hain. Neeche walay numbers is liye
"app-server par naapay gaye" hain — alag machine se numbers dobara
naapo, puranay numbers nayi topology par mat bolo.

**Test users ki safai:** load test ke users asal database mein
bante hain, password sab ko maloom hai (`12345`) aur cost walay
tajurbay mein kuch ke hash kamzor cost par bhi bane. Test ke baad
unhein delete karo:

```bash
.venv/bin/python -c "from pymongo import MongoClient; \
c=MongoClient('mongodb://172.31.18.35:27017').social_lab.users; \
print(c.delete_many({'username': {'\$regex': '^loadtest6_'}}).deleted_count)"
```

## Chalana

```bash
cd chapters/06-signup-load-test
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
FILTER_ENABLED=true BCRYPT_ROUNDS=12 MONGO_URI=mongodb://172.31.18.35:27017 \
  .venv/bin/uvicorn main:app --host 0.0.0.0 --port 8000
# startup par: Bloom filter loaded: ... usernames / bcrypt rounds: 12

# doosri terminal mein
curl -s -o /dev/null -w "%{time_total}s %{http_code}\n" \
  -X POST http://127.0.0.1:8000/api/v1/auth/signup \
  -H 'Content-Type: application/json' \
  -d '{"username":"ali2","email":"ali2@test.com","password":"12345"}'
curl -s http://127.0.0.1:8000/metrics | grep sociallab_signup
```

Prometheus/Grafana Chapter 5 wala hi setup hai
(`docker-compose.yml`, password env se, ports sirf 127.0.0.1).

## Asal measurement (fleet par verify kiya gaya, 2026-12-17)

App aur k6 app-server (2 CPU, 913Mi RAM) par thay, MongoDB
database-server par alag machine mein, 10,002 users pehle se thay.

### bcrypt aik hash kitna waqt leta hai (usi machine par)

| Rounds | Aik hash (avg, 3 dafa) | checkpw |
|---|---|---|
| 10 | 72ms | 72ms |
| 12 | 289ms | 290ms |
| 14 | 1170ms | 1174ms |

Har 2 rounds barhao, waqt chaar guna. Cost ka matlab hi ye hai:
2^cost dafa kaam. Hash ke shuru mein cost likha bhi hota hai,
`$2b$12$` — is liye puranay hash purani cost par hi check hote
hain, cost barhane se puranay password nahi tootte.

### Aik aik request (curl, rounds=12)

| Request | Waqt | Status |
|---|---|---|
| Username check (khaali naam) | 2.9ms | 200 |
| Signup (naya user) | 308ms | 201 |
| Login (sahi password) | 293ms | 200 |
| Login (ghalat password) | 294ms | 401 |
| Signup (duplicate naam) | 4.3ms | 400 |

Ghalat password par bhi utna hi waqt laga — ye achi baat hai.
Jawab ke waqt se pata nahi chalna chahiye ke password ghalat tha
ya user hi nahi tha. Aur duplicate signup tez hai kyunke bcrypt
chala hi nahi.

### Load test: check vs signup vs login (10 VU)

| Test | Iterations | Rate | Avg | p95 | Max | Errors |
|---|---|---|---|---|---|---|
| Username check (Ch5 repeat) | 2897 | 96.25 req/s | 2.83ms | 5.05ms | 40.61ms | 0% |
| Signup rounds=12 | 150 | 6.33 req/s | 1.46s | 1.55s | 1.57s | 0% |
| Login rounds=12 | 100 | 6.37 req/s | 1.45s | 1.53s | 1.56s | 0% |
| Signup rounds=10 | 150 | 24.25 req/s | 305ms | 388ms | 426ms | 0% |
| Signup rounds=12, workers=2 | 150 | 6.36 req/s | 1.44s | 1.55s | 1.59s | 0% |

Chapter 5 ke numbers: check 96.57 req/s, avg 2.56ms, p95 4.52ms —
repeat run unhi ke qareeb aaya, system wahi hai, farq kaam ka hai.

- Signup check se average mein takreeban **515 guna sust** hai
  (1.46s vs 2.83ms), throughput takreeban **15 guna kam**
  (6.33 vs 96.25 req/s). Checks dono taraf 100% pass.
- Wajah CPU hai. Signup load ke darmiyan app-server ki CPU
  97–100% user time par thi, idle 0%. Hisab bhi milta hai:
  2 CPU ÷ 0.289s fi hash = zyada se zyada ~6.9 signup/s,
  naapa 6.33 aaya (k6 bhi usi machine par tha).
- Aik signup akela 308ms ka hai, load mein 1.46s ka ho gaya.
  Kaam nahi barha, qataar barh gayi: 10 users aik saath aaye,
  CPU sirf 2 hain, baaki intezaar karte hain. Latency load mein
  qataar ka waqt bhi shaamil hota hai.
- Login bhi utna hi sust hai (1.45s avg, 6.37 req/s). Yehi wajah
  hai ke login par rate limit agla chapter hai: hamlaawar ke liye
  har koshish tumhari CPU khaati hai.
- **Cost ghatao to speed milti hai, hifazat jati hai.** Rounds 10
  par throughput 24.25 req/s (takreeban 3.8 guna), avg 305ms.
  Lekin hamlaawar ke liye password guess karna bhi 4 guna sasta
  ho gaya. Ye tabadla kabhi chupke se mat karo.
- **Workers barhane se kuch nahi hua.** `--workers 2` par bhi
  6.36 req/s, avg 1.44s. Masla process ki tadaad nahi, CPU hai —
  CPU pehle hi 100% thi. Workers tab kaam aate hain jab CPU khaali
  ho aur kaam ruka hua ho. Aur yaad rakho, har worker ka apna
  Bloom filter hota hai RAM mein — aik worker par signup ho to
  doosray ko restart tak pata nahi chalta.
- Database count saboot hai: 10,002 se 10,153 (150 load test +
  1 single), har signup asal mein database tak gaya. Saaray
  tajurbon ke baad 454 test users delete kiye, count wapas
  10,002.

Purani single-machine measurement (sab kuch aik hi machine par)
mein signup avg 779.73ms, 11.01 req/s aaya tha, check se takreeban
274 guna sust. Fleet ki machine chhoti hai (2 CPU) aur k6 bhi usi
par tha, is liye yahan signup aur sust aaya. Numbers machine ke
saath badalte hain — har number ke saath ye likho ke naapa kahan gaya.

## Architect ka faisla

- bcrypt ki susti bug nahi, feature hai. Cost itna rakho ke aik
  hash takreeban 250ms ke aas paas rahe — user ko signup/login par
  aik dafa mehsoos ho ga, hamlaawar ko har guess par.
- Signup/login ki capacity CPU se ginno: cores ÷ hash ka waqt.
  Is machine par ~6–7 signup/s. Is se zyada chahiye to ya zyada
  CPU wali machine, ya zyada machinein — cost ghatana aakhri
  aur ghalat raasta hai.
- Sust kaam ko qataar mein daalna (async hashing, background job)
  user ko tez jawab de sakta hai, lekin CPU ka kharcha wahi rehta
  hai. Qataar waqt ko idhar udhar karti hai, khatam nahi karti.
- Login aur signup par rate limit zaroori hai, warna susti tumhare
  khilaf istemal ho gi: chand requestein CPU full kar dein gi aur
  asal users qataar mein kharay reh jayen ge. Ye agla chapter hai.

## Kamzoriyan baaki

- Login/signup par rate limit abhi bhi nahi hai.
- Alerts nahi hain, graph dekhna abhi insaan ka kaam hai.
- Aik hi app machine hai. Zyada machinein aayen to har machine ka
  Bloom filter alag ho ga — signup aik par, check doosri par,
  jawab purana ho sakta hai. Ye aage ka masla hai.
- Load test ke users ko haath se saaf karna parta hai.


## Scale measurement — asal headline (fresh fleet, 2026-12-18)

Har VM **2 core / 913MB RAM**: app 172.31.24.99 (sirf app,
`--workers 2`), database 172.31.18.35 (sirf MongoDB, 110,002 users),
monitoring 172.31.25.94 (Prometheus+Grafana), stress 172.31.24.157
(sirf k6). Har run 30 second, unique usernames.

### Capacity: signup ki hadd CPU hai

| Bcrypt rounds | Users (VU) | Signups/s | Avg | p90 | p95 | Errors |
|---|---|---|---|---|---|---|
| 12 | 10 | 6.46 | 1.54s | 1.56s | 1.59s | 0% |
| 12 | 25 | 6.44 | 3.84s | 4.01s | 4.03s | 0% |
| 12 | 50 | 6.39 | 7.69s | 8.08s | 8.20s | 0% |
| 10 | 25 | **25.08** | 0.99s | 1.03s | 1.04s | 0% |
| 14 | 25 | **1.62** | 14.10s | 15.89s | 16.15s | 0% |

Wahi machine username check par 1,846 req/s deti thi (Chapter 5),
signup par sirf **6.4/s** — takreeban 290 guna kam, kyunke har
signup bcrypt hash ka CPU kharcha hai. Users barhane se rate nahi
barhta, sirf qataar barhti hai: 10→50 VU par avg 1.54s→7.69s.
Har +2 rounds = 4 guna sust (25.1 → 6.4 → 1.6/s), dono taraf:
user ke liye bhi, hamlaawar ke guess ke liye bhi.

### Data / bandwidth

Signup payload chhota hai, masla data nahi CPU hai — numbers yehi
kehte hain: rounds12 25VU k6 received 47 kB / sent 49 kB (200
signups); rounds10 received 181 kB / sent 188 kB (764 signups).
Data signup count ke saath barha, bandwidth kabhi hadd nahi bani.

### Cost framing

Client kahe "signup slow hai, rounds kam kar do ya bari machine lo".
Numbers se jawab: rounds kam karna hifazat bechna hai (guess 4 guna
sasta). Asal capacity hisaab hai cores ÷ hash waqt = is machine par
6-7 signup/s. Is se zyada chahiye to CPU barhao, cost mat ghatao.

### Grafana asal screenshots

![Grafana before signup load](images/grafana-before-signup.png)

![Grafana after signup load](images/grafana-after-signup.png)

### Commands, tartib se, har VM labelled

**Ye main app wali VM ke terminal par run kar raha hun** (172.31.24.99):

```bash
FILTER_ENABLED=true FILTER_CAPACITY=120000 BCRYPT_ROUNDS=12 MONGO_URI=mongodb://172.31.18.35:27017 .venv/bin/uvicorn main:app --host 0.0.0.0 --port 8000 --workers 2
```

**Ye mera stress server hai, yahan main k6 ki command run kar raha hun** (172.31.24.157):

```bash
BASE_URL=http://172.31.24.99:8000 VUS=25 DURATION=30s RUN_ID=run1 k6 run --quiet load-testing/signup.js
```

**Ye Grafana wali VM ka terminal hai** (172.31.25.94), yahan dashboard ke metrics aa rahe hain:

```bash
GRAFANA_ADMIN_PASSWORD=apna-password docker compose -f docker-compose.monitoring-server.yml up -d
```

**Database wali VM ka terminal** (172.31.18.35):

```bash
docker compose -f docker-compose.database-server.yml up -d
```

Cleanup: 1,423 test users delete, count wapas 110,002.
Raw supporting evidence: [`results/`](results/).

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
