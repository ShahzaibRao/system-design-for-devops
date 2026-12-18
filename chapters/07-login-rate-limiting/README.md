# Chapter 07 — Login Rate Limiting

Episode 6 mein naapa tha: login 6.37 request har second,
average 1.45 second. Wajah bcrypt hai, aur susti jaan boojh kar
hai. Lekin usi susti ka doosra rukh ye hai: hamlaawar ki har
ghalat koshish bhi tumhari CPU khaati hai, aur baghair rok ke
wo jitni dafa chahe koshish kar sakta hai. Episode 2 mein
credential stuffing ki baat hui thi — chori shuda password ki
listain, combo lists, tools jo hazaron koshishein khud karte
hain. Ye chapter usi hamlay ko darwazay par rokta hai.

Is chapter mein teen kaam hain:

1. **Baseline hamla** — rate limit band kar ke apnay hi test
   user par 100 ghalat koshishein, k6 se, naap kar.
2. **Rate limit** — per username 5 koshishon ke baad 60 second
   ka block, jawab 429. Phir wahi hamla dobara.
3. **Race fix** — pehli koshish parallel hamlay mein phisalti
   hai. Wajah dhoondo, theek karo, dobara naapo.

## Code mein kya badla (main.py)

- `RATE_LIMIT_ENABLED` env, default **true**. Band kar ke
  baseline naap sakte ho, warna farq ka saboot kaisay do ge.
- `RATE_LIMIT_MAX_ATTEMPTS` default **5**,
  `RATE_LIMIT_BLOCK_SECONDS` default **60**. Test mein window
  chhoti kar ke block ka khatam hona bhi naap sakte ho.
- Har username ka hisaab RAM mein:
  `{"count": ..., "blocked_until": ...}`.
- **Count bcrypt se pehle barhta hai, `threading.Lock` ke
  andar.** Ye is chapter ka dil hai, wajah neeche hai.
- Block ho to jawab **429** hai:
  `{"detail": "too many login attempts, try again later"}`,
  saath `Retry-After` header batata hai kitne second rukna hai.
  Blocked request na database tak jati hai, na bcrypt chalati
  hai — CPU bachta hai, yehi asal faida hai.
- Sahi password hisaab mita deta hai. 5th koshish par sahi
  password lag jaye to user band nahi hota.
- Block khatam ho to hisaab saaf, nayi shuruaat.
- Login metric mein naya result: `result="blocked"`.
  Grafana dashboard mein 2 naye panels (kul 10): blocked logins
  per second, aur login outcomes total.

Bahar ka baaki jawab nahi badla: signup 201, duplicate 400,
login 200, ghalat password 401. Naya sirf 429 hai.

### Race: count pehle kyun, baad mein kyun nahi

Pehli koshish aam wali thi: block check pehle, count ghalat
password ke **baad** barhao. Aik aik kar ke bhejo to bilkul
theek: 5 ghalat, phir 429. Lekin 10 parallel hamlaawaron ki
100 koshishon mein **10 koshishein bcrypt tak ghus gayin, sirf
90 rukein** — limit dugni phisal gayi.

Wajah: 10 koshishein block-check se guzar gayin jab count abhi
zero tha, kyunke pehli koshishon ka bcrypt (har aik ~300ms,
qataar mein 1.5s tak) abhi chal raha tha aur count barha hi
nahi tha. Check pehle, amal baad mein, darmiyan mein duniya
badal gayi. Isay race kehte hain.

Hal: darwazay par pehle gin lo, phir andar bhejo. Check aur
count aik lock ke andar hote hain taake do parallel requestein
aik hi count parh kar dono "5 se kam hai" na samajh lein.
Lock sirf is chhotay hisay par hai, bcrypt lock ke **bahar**
chalta hai — warna saaray login aik qataar mein kharay ho
jayen ge. Fix ke baad wahi hamla exact **5 failed / 95 blocked**
aaya.

## Hamla script (load-testing/login-attack.js)

10 virtual users, 100 iterations, aik hi username par ghalat
password, har jawab check hota hai. Status ki ginti summary
mein alag dikhti hai (`status_401`, `status_429`) taake farq
andazay se na bolna pare.

Do dafa chalao, wahi script: pehle app
`RATE_LIMIT_ENABLED=false` par (baseline), phir
`login-attack-after.js` limit ON par. Doosray script mein sirf
check badla hai (401 ya 429 dono sahi), hamla bilkul wahi hai.
Muqabla tabhi imaandaar hai jab sirf hifazat badli ho.

```bash
docker run --rm --network host \
  -v "$PWD/load-testing:/scripts:ro" \
  -e BASE_URL=http://127.0.0.1:8000 \
  -e USERNAME=<apna test user> \
  grafana/k6:latest run /scripts/login-attack.js
```

**Topology ki imaandari:** test mein k6 app-server par hi chala
(stress-testing server band tha). Recording mein k6 alag
stress-testing server par chalega aur `BASE_URL` app-server ka
private IP ho ga, jaise `http://172.31.24.99:8000`. Neeche
walay numbers "app-server par naapay gaye" hain — alag machine
se numbers dobara naapo.

**Test users ki safai:** hamla apnay test user par karo, asal
user par nahi, aur baad mein delete karo:

```bash
.venv/bin/python -c "from pymongo import MongoClient; \
c=MongoClient('mongodb://localhost:27017').social_lab.users; \
print(c.delete_many({'username': {'\$regex': '^loadtest7_'}}).deleted_count)"
```

## Chalana

```bash
cd chapters/07-login-rate-limiting
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
FILTER_ENABLED=true BCRYPT_ROUNDS=12 RATE_LIMIT_ENABLED=true \
  MONGO_URI=mongodb://localhost:27017 \
  .venv/bin/uvicorn main:app --host 0.0.0.0 --port 8000
# startup par: Bloom filter loaded: ... usernames / bcrypt rounds: 12
#              rate limit: enabled=True max_attempts=5 block_seconds=60

# doosri terminal mein: 5 ghalat, 6th par 429
for i in 1 2 3 4 5 6; do
  curl -s -o /dev/null -w "%{time_total}s %{http_code}\n" \
    -X POST http://127.0.0.1:8000/api/v1/auth/login \
    -H 'Content-Type: application/json' \
    -d '{"username":"ali","password":"ghalat"}'
done
curl -s http://127.0.0.1:8000/metrics | grep sociallab_login_total
```

Prometheus/Grafana Chapter 5 wala hi setup hai
(`docker-compose.yml`, password env se, ports sirf 127.0.0.1).

## Asal measurement (fleet par verify kiya gaya, 2026-12-17)

App aur k6 app-server (2 CPU, 913Mi RAM) par thay, MongoDB
database-server par alag machine mein, 10,002 users pehle se
thay. Test user `loadtest7_victim` par hamla, ghalat password.

### Wahi hamla, teen halatein (10 VU, 100 koshishein)

| Hamla | 401 | 429 | Rate | Avg | Median | p95 | Kul waqt |
|---|---|---|---|---|---|---|---|
| Limit OFF (baseline) | 100 | 0 | 6.40 req/s | 1.49s | 1.50s | 1.56s | 15.6s |
| Naive limit (count baad mein) | 10 | 90 | 46.89 req/s | 159.79ms | 2.23ms | 1.57s | 2.1s |
| Fixed limit (count pehle + lock) | 5 | 95 | 98.41 req/s | 47.1ms | 5.71ms | 56.96ms | 1.0s |

- Baseline mein 100 ghalat koshishon ke baad sahi login foran
  200 aaya. Koi rok nahi, koi block nahi — hamlaawar hamesha
  koshish kar sakta hai, aur har koshish poora bcrypt kharcha
  khaati hai.
- Fixed limit mein avg 1.49s se 47.1ms (takreeban 32 guna kam)
  aur kul waqt 15.6s se 1.0s. Lekin asal baat speed nahi hai:
  **95 koshishon ne bcrypt chalaya hi nahi.** CPU bacha.
- Blocked jawab akela **1.7ms** mein aata hai, ghalat password
  wala **~296ms** mein. `Retry-After: 60` header bhi aata hai.

### Hamlay ke darmiyan asal user

| Halat | Doosray user ka sahi login |
|---|---|
| Limit OFF, 100 koshishon ka hamla chal raha | 1.64s, 1.70s |
| Limit ON, 500 blocked koshishein (178 req/s, avg 4.94ms) | 0.303s |

Rate limit hamlay ko rokta nahi — koshishein aati rehti hain.
Wo hamlay ko **sasta** kar deta hai: jawab darwazay se jata
hai, CPU asal users ke liye bachta hai.

### Baaki verify kiya gaya

- Sahi password block ke darmiyan bhi **429** khata hai.
  Doosra user bilkul mutasir nahi (per-username limit).
- Block expiry: 10 second wali test window par 11 second baad
  sahi login **200**, count reset. Default window 60s hai.
- 5th koshish par sahi password **200** — kamyabi hisaab mita
  deti hai, user band nahi hota.
- **Side effect:** aik hi user ke 100 parallel **sahi** login
  mein **66 success, 34 blocked**. Count har koshish par
  barhta hai kyunke ginna bcrypt se pehle hai, us waqt pata
  nahi password sahi hai ya ghalat. Shared account par ye
  qeemat deni pare gi.
- Jo username hai hi nahi, us ka 401 sirf **3.2ms** mein aaya,
  maujooda user ke ghalat password par ~296ms. Waqt se pata
  chal jata hai username maujood hai ya nahi.
- Prometheus mein `sociallab_login_total` ke teenon result
  (`failed 5, blocked 2, success 1`) scrape hue, Grafana
  dashboard 10 panels ke saath verify hua.
- Test users delete kiye, count wapas 10,002.

Purani single-machine measurement (sab kuch aik hi machine
par) mein baseline avg 819.79ms, 11.04 req/s aaya tha, race
wali halat mein 12 invalid / 88 blocked, fix ke baad avg
23.05ms, 129.80 req/s, 5 / 95. Fleet ki machine chhoti hai aur
k6 bhi usi par tha, is liye yahan baseline aur sust aaya aur
race 12 ki jagah 10 par ruka. Race ki miqdaar concurrency aur
bcrypt ke waqt par hai — exact number machine ke saath badalta
hai, lekin phisalna har jagah hota hai jab tak count pehle na
barhao.

## Architect ka faisla

- **Rate limit ka kaam hamla rokna nahi, hamlay ko sasta karna
  hai.** Koshishein aati rahen gi. Sawal ye hai ke har koshish
  tumhari CPU khaye gi ya darwazay se wapas jaye gi. Block
  check hamesha mehngay kaam (bcrypt, database) se pehle rakho.
- **Per-username ya per-IP? Dono ke apnay maslay hain.**
  Per-username aik account bachata hai, baaki users mutasir
  nahi hote — lekin hamlaawar asal user ko band kar sakta hai
  (lockout DoS: 5 ghalat koshishein, asal user 60 second
  bahar). Per-IP hamlaawar ko rokta hai, lekin aik daftar ya
  mobile network ke peeche hazaron asal users aik hi IP se
  aate hain, aik ki ghalti sab ko band kar deti hai, aur
  hamlaawar IP badal kar wapas aa jata hai. Asal system dono
  lagata hai, saath CAPTCHA ya progressive delay — pehli
  ghalti par halki rok, baar baar par sakht.
- **Limit ki miqdaar trade-off hai.** 5 koshish / 60 second
  demo ki values hain. Bohat sakht: asal user apna password
  bhool kar bahar band. Bohat naram: hamlaawar ko har minute
  nayi koshishein milti rahen. Aur upar naapa gaya side effect
  yaad rakho: parallel sahi login bhi ruk sakte hain.
- **Count pehle, lock ke andar.** Jo cheez ginni hai, wo
  mehngay kaam se pehle gino, warna parallel hamlay mein limit
  sirf kagaz par hai. Lock chhota rakho, mehnga kaam lock ke
  bahar.
- **Hisaab RAM mein hai, ye kamzori hai.** Restart par block
  saaf, har worker/machine ka apna hisaab. Do machinein hon to
  hamlaawar har aik se 5, 5 koshishein free le jaye ga. Zyada
  machineon par hisaab shared jagah chahiye (Redis ka atomic
  INCR jaisi cheez) — ye aage ka chapter hai.
- **Blocked ka metric lazmi hai.** Baghair ginti ke pata hi
  nahi chale ga hamla ho raha hai. `result="blocked"` ka graph
  uthna hi pehli khabar hai.

## Kamzoriyan baaki

- Hisaab RAM mein hai: restart par saaf, multi-worker /
  multi-machine par har aik ka alag.
- Lockout DoS: hamlaawar asal user ko 60 second band kar sakta
  hai. Per-IP limit, CAPTCHA, progressive delay abhi nahi.
- Parallel sahi login bhi 429 kha sakte hain (100 mein 34
  naapay gaye).
- Ghost username ka jawab 3.2ms mein aata hai — timing se
  username enumeration mumkin hai. Dummy bcrypt hash chahiye.
- Signup par rate limit abhi nahi hai.
- Alerts nahi hain, graph dekhna abhi insaan ka kaam hai.


## Scale measurement — asal headline (fresh fleet, 2026-12-18)

Har VM **2 core / 913MB RAM**: app 172.31.24.99 (`--workers 2`),
database 172.31.18.35, monitoring 172.31.25.94, stress
172.31.24.157. Hamla: aik victim user par ghalat password, 30s.

| Rate limit | Hamlaawar (VU) | Koshishein | Rate | Avg | p95 | 401 / 429 | Asal user login (hamlay ke darmiyan) |
|---|---|---|---|---|---|---|---|
| OFF | 50 | 200 | 6.41/s | 7.74s | 8.11s | 200 / 0 | **7.72s** |
| **ON** | 50 | 53,085 | 1,768.6/s | 28.1ms | 80.2ms | **10 / 53,075** | **0.55s** |
| **ON** | 200 | 46,509 | 1,547.9/s | 128.8ms | 241.8ms | 10 ke qareeb / baaki 429 | **0.57s** |

401 sirf 10 aaye: limit 5 hai aur workers 2 hain, har worker ki
apni ginti — ye per-process limit ki hadd hai, chhupayi nahi.
Baaki 53,075 koshishon ne bcrypt chalaya hi nahi.

### Data / bandwidth

OFF: k6 received 35 kB / sent 44 kB (200 koshishein, har aik ne
poora bcrypt CPU khaya). ON: received 11 MB / sent 12 MB (53,085
koshishein) — data zyada kyunke koshishein 265 guna zyada aayein,
lekin har 429 jawab darwazay se gaya, CPU asal users ke liye bacha.
Masla bandwidth nahi tha, CPU tha; rate limit ne CPU bachaya.

### Cost framing

Rate limit security ki sajawat nahi: baghair limit ke 50 hamlaawar
chhoti machine ki saari CPU kha gaye aur asal user 7.7 second qataar
mein khara raha. Limit ke saath wahi machine 200 hamlaawaron ke
saath bhi asal user ko 0.57 second mein andar le gayi — bari machine
khareedne ki zaroorat nahi pari.

### Commands, tartib se, har VM labelled

**Ye main app wali VM ke terminal par run kar raha hun** (172.31.24.99):

```bash
FILTER_ENABLED=true FILTER_CAPACITY=120000 BCRYPT_ROUNDS=12 RATE_LIMIT_ENABLED=true MONGO_URI=mongodb://172.31.18.35:27017 .venv/bin/uvicorn main:app --host 0.0.0.0 --port 8000 --workers 2
```

**Ye mera stress server hai, yahan main k6 ki command run kar raha hun** (172.31.24.157):

```bash
BASE_URL=http://172.31.24.99:8000 VUS=50 DURATION=30s k6 run --quiet load-testing/login-attack.js
```

**Database wali VM ka terminal** (172.31.18.35):

```bash
docker compose -f docker-compose.database-server.yml up -d
```

**Ye Grafana wali VM ka terminal hai** (172.31.25.94):

```bash
GRAFANA_ADMIN_PASSWORD=apna-password docker compose -f docker-compose.monitoring-server.yml up -d
```

Cleanup: victim/legit test users delete, count wapas 110,002.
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
