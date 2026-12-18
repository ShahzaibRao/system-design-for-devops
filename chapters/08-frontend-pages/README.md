# Chapter 08 — Frontend Pages

Saat chapters tak app sirf curl se chalti thi. API sahi thi,
lekin insaan ke liye chehra nahi tha — recruiter ya user curl
nahi kholta, browser kholta hai. Ye chapter app ko chehra deta
hai: signup page, login page, plain HTML, CSS aur JavaScript.
Koi React nahi, koi Node app nahi, koi build step nahi.

Pages naye backend nahi banate. Wo unhi endpoints ko bulate
hain jo pehle chapters mein banay thay:

- Live username check → Chapter 04 ka Bloom filter endpoint
- Signup → Chapter 02 ka bcrypt, Chapter 03 ka MongoDB
- Login → bcrypt + Chapter 07 ka rate limit, ab screen par

## Code mein kya badla

- `frontend/signup.html`, `frontend/login.html`,
  `frontend/style.css`, `frontend/signup.js`,
  `frontend/login.js` — naye files.
- `main.py` mein sirf static serving juda hai: `/` par signup
  page (`FileResponse`), `/static/` ke neeche frontend folder
  (`StaticFiles`). `FRONTEND_DIR` `__file__` se banta hai,
  working directory se nahi — uvicorn kahin se bhi chalao,
  frontend mil jaye ga.
- **Same origin:** page bhi wahi app deti hai, API bhi wahi.
  JavaScript seedha `/api/v1/...` bulata hai, CORS ki setting
  hi nahi chahiye. Alag frontend server hota to CORS, alag
  deploy aur alag domain, sab sambhalna parta.
- Baaki jawab bilkul nahi badlay: signup 201, duplicate 400,
  login 200, ghalat password 401, block mein 429.

### Signup page: live username check, debounce ke saath

Username likhte hi check nahi jata. User rukay, 300
millisecond guzrein, phir aik hi request jati hai:

```javascript
clearTimeout(checkTimer);
checkTimer = setTimeout(function () {
  fetch('/api/v1/auth/check-username?username=' + encodeURIComponent(username))
    .then(function (res) { return res.json(); })
    .then(function (data) {
      if (data.available) {
        statusDiv.textContent = 'Username available';
        statusDiv.className = 'available';
        signupButton.disabled = false;
      } else {
        statusDiv.textContent = 'Username taken';
        statusDiv.className = 'taken';
        signupButton.disabled = true;
      }
    });
}, 300);
```

Isay debounce kehte hain. Baghair is ke har harf aik request
bhejta: `a`, `al`, `ali`, `alic` — chaar requestein, teen
bekar. Debounce server ka bojh bhi kam karta hai aur screen
par puranay jawabon ki jhalak bhi.

Do aur hifazatein code mein hain:

- **Purana jawab phenk do.** Har check ka sequence number hai.
  Jawab dair se aaye aur username tab tak badal chuka ho, to
  jawab ignore ho jata hai, warna screen jhoot bole gi.
- **`textContent`, `innerHTML` nahi.** Username user ka likha
  hua hai. Usay HTML samajh kar chalana XSS ka darwaza hai
  (Chapter 11 mein is par hamla aur patch aaye ga).

### Login page: 401 aur 429 screen par

- Sahi login: `Login successful, welcome <username>` green.
- Ghalat login (401): server ka jumla jaisa hai waisa —
  `invalid username or password`. Page ye nahi batata ke
  username sahi tha ya password ghalat. Wo maloomat hamlaawar
  ke kaam ki hai, user ke nahi.
- Block (429): `too many login attempts, try again later
  (rate limit, try again after 60 seconds)`. Seconds
  `Retry-After` header se aate hain — server batata hai, page
  andaza nahi lagata.

### JavaScript ka qaaida: concatenation, backtick nahi

Purani koshish mein signup page khamosh khara tha: button
dabao, kuch nahi hota. Browser console ne wajah batayi —
`Uncaught SyntaxError`, aur aik parse error poori script rok
deta hai: na input listener, na fetch, na message. Backend
curl se bilkul theek tha, masla sirf page ki script mein tha.

Is liye is chapter ka JavaScript saada rakha hai: string
concatenation sirf, backtick template literal nahi,
interpolation nahi, function handlers, `.then()` chains.
Copy-paste mein yehi cheezein sab se pehle tootti hain.

## Chalana

```bash
cd chapters/08-frontend-pages
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
FILTER_ENABLED=true BCRYPT_ROUNDS=12 RATE_LIMIT_ENABLED=true \
  MONGO_URI=mongodb://localhost:27017 \
  .venv/bin/uvicorn main:app --host 0.0.0.0 --port 8000
# browser mein: http://127.0.0.1:8000/          (signup page)
#               http://127.0.0.1:8000/static/login.html
```

Curl se wahi cheez jo page karta hai:

```bash
curl -s -o /dev/null -w "%{http_code}\n" http://127.0.0.1:8000/
curl -s "http://127.0.0.1:8000/api/v1/auth/check-username?username=ali"
curl -s -X POST http://127.0.0.1:8000/api/v1/auth/signup \
  -H 'Content-Type: application/json' \
  -d '{"username":"ali","email":"ali@test.com","password":"secret123"}'
curl -s -X POST http://127.0.0.1:8000/api/v1/auth/login \
  -H 'Content-Type: application/json' \
  -d '{"username":"ali","password":"secret123"}'
```

Prometheus/Grafana Chapter 5 wala hi setup hai
(`docker-compose.yml`, password env se, ports sirf 127.0.0.1).

## Asal test (fleet par verify kiya gaya, 2026-12-17)

App app-server (2 CPU, 913Mi RAM) par thi, MongoDB
database-server par alag machine mein, 10,002 users pehle se
thay. Test curl se hua — browser interaction curl se test
nahi hoti, ye hadd saaf likhi hai neeche.

### Pages aur static files

| Path | Code | Type | Size | Waqt |
|---|---|---|---|---|
| `/` | 200 | text/html | 1081 | 12.7ms |
| `/static/signup.html` | 200 | text/html | 1081 | 2.4ms |
| `/static/login.html` | 200 | text/html | 910 | 1.9ms |
| `/static/style.css` | 200 | text/css | 1020 | 2.2ms |
| `/static/signup.js` | 200 | text/javascript | 3784 | 2.1ms |
| `/static/login.js` | 200 | text/javascript | 2162 | 2.1ms |
| `/static/nope.html` | 404 | application/json | — | — |

Root page signup page hi hai (title `Signup - Social Lab`),
dono pages aik doosray ko link karte hain, aur served
JavaScript mein fetch URLs bilkul wahi hain jo backend ke
routes hain: `/api/v1/auth/check-username`,
`/api/v1/auth/signup`, `/api/v1/auth/login`.

### Page walay API flows

| Flow | Jawab | Waqt |
|---|---|---|
| Check available (`ep08frontend1`, signup se pehle) | 200 `available:true` | 2.5ms |
| Signup | 201 | 301ms |
| Check taken (signup ke baad) | 200 `available:false` | 3.0ms |
| Duplicate signup | 400 `username taken` | 2.9ms |
| Login sahi | 200 `login successful` | 298ms |
| Login ghalat password | 401 `invalid username or password` | 293ms |
| Login ghost user (hai hi nahi) | 401, wahi generic jumla | 3.3ms |

Signup/login ke ~300ms bcrypt hain (Chapter 02/06), check ke
~3ms Bloom filter (Chapter 04). Page sust nahi hai, password
wala kaam jaan boojh kar sust hai.

### Rate limit, UI walay rastay se

App restart kar ke hisaab saaf kiya, phir 5 ghalat login:

```
wrong 1: 0.300614s 401 {"detail":"invalid username or password"}
wrong 2: 0.299569s 401
wrong 3: 0.307717s 401
wrong 4: 0.336870s 401
wrong 5: 0.300450s 401
wrong 6: 0.001743s 429 retry-after=60 {"detail":"too many login attempts, try again later"}
sahi password block mein: 429, retry-after: 60, 1.7ms
```

Metrics mein `sociallab_login_total{result="failed"} 5.0` aur
`{result="blocked"} 2.0` scrape hue. Login page yehi 429
aur `Retry-After` utha kar screen par dikhata hai.

### Browser wali hadd, imaandari se

Curl page ka HTML, CSS aur JavaScript la sakta hai, lekin
button dabana, typing par debounce chalna, green/red message
dikhna — ye browser interaction hai, curl se verify nahi
hoti. Is ki jagah ye verify kiya gaya:

- Dono JavaScript files `node --check` se pass (syntax theek
  hai — wahi SyntaxError wala masla dobara nahi).
- Served files mein fetch URLs backend routes se exact miltay
  hain, debounce `}, 300);` served file mein maujood hai,
  429/`Retry-After`/`textContent` wali lines bhi.
- Page jin API flows ko bulata hai, wo sab curl se chalaye
  gaye, upar walay numbers unhi ke hain.

Asal browser mein dekhna recording par ho ga. Test user
delete kar diya, count wapas 10,002, app band, MongoDB
database-server par chalta raha.

## Architect ka faisla

- **Frontend API se baat karta hai, database se kabhi nahi.**
  Page sirf HTTP request bhejta hai; bcrypt, Bloom filter,
  rate limit, sab server par hai. Browser user ke haath mein
  hai — wahan rakhi koi bhi cheez user parh bhi sakta hai,
  badal bhi sakta hai. Hifazat hamesha server par.
- **Same origin, CORS nahi.** Aik hi app page bhi de, API
  bhi, to browser ko koi aitraaz nahi. Frontend alag domain
  par jaye to CORS setting lazmi ho jati hai, aur ghalat CORS
  khud aik kamzori hai. Abhi ke size par same origin sahi
  faisla hai; bara system ho to CDN + alag frontend sochna
  pare ga.
- **Debounce sahulat hai, hifazat nahi.** 300ms rukna server
  ki requestein kam karta hai, lekin hamlaawar browser hi
  nahi istemal karta — wo seedha API bulata hai. Isi liye
  username ka asal check signup par server dobara karta hai,
  page ke "available" par bharosa nahi karta.
- **Error dikhao, lekin maloomat mat leak karo.** User ko
  pata chalna chahiye ke hua kya: username taken, login fail,
  rate limit, kitna rukna hai. Lekin login par "password
  ghalat hai" kabhi mat kaho — us se hamlaawar ko pata chal
  jata hai username sahi hai. Aik generic jumla, dono halaton
  mein. Ghost user par bhi wahi jumla aaya, sirf waqt farq
  tha (3.3ms vs 293ms — timing wala masla baaki hai).
- **Username check khud maloomat deta hai.** "Available /
  taken" batana matlab koi bhi jaan sakta hai kaun sa
  username maujood hai. Ye sahulat ki qeemat hai, har bari
  site yehi karti hai — lekin ye jaan kar karo, ghalti se
  nahi. Is endpoint par bhi rate limit aage lagna chahiye.
- **Plain HTML/JS, framework nahi — abhi.** Do pages ke liye
  React aur build step bojh hai. Jab feed, session aur bohat
  se pages aayen ge, tab framework ka sawal asal ho ga.
  Pehle masla, phir auzaar.

## Kamzoriyan baaki

- **Session nahi hai.** Login success sirf screen par message
  hai — user logged-in nahi rehta, koi page protected nahi,
  logout nahi. Ye Chapter 10 ka kaam hai, feed (Chapter 09)
  ke baad.
- Browser interaction is test mein curl se verify nahi hui
  (syntax, URLs aur API flows verify hue). Recording par
  asal browser mein dikhana hai.
- Username check endpoint par rate limit nahi — enumeration
  tez ho sakti hai.
- Ghost user ka 401 3.3ms mein aata hai, asal user ka 293ms
  mein. Timing se username ka maujood hona pata chalta hai.
  Dummy bcrypt hash chahiye.
- Signup par rate limit abhi nahi hai (Chapter 07 se baaki).
- Password reset nahi, email verification nahi.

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

7 VM topology: app 172.31.24.99 (--workers 2), MongoDB
172.31.18.35 + replica 172.31.28.7, monitoring 172.31.25.94,
stress 172.31.24.157, cache 172.31.27.91, kafka 172.31.20.52.
Users 110,002 base, `FILTER_CAPACITY=120000` (code mein ab env
se aata hai — 10,000 hardcoded capacity 110k users par saturate
ho jati thi). Browser SSH tunnel + headless Chromium se verify,
app public nahi kholi.

| Flow | Jawab | Waqt |
|---|---|---|
| Pages/static (/, signup, login, css, js) | 200 | 1.3–1.7ms, root pehli 9.6ms |
| Missing file | 404 | 1.1ms |
| Username check available / taken | true / false | 1.9ms / 2.6ms |
| Signup / duplicate | 201 / 400 | 316.6ms / 2.3ms |
| Login sahi / ghost user | 200 / 401 generic | 292.8ms / 3.0ms |
| 5 ghalat → 6th | 401 ×5 → 429 Retry-After 60 | ~291ms → 1.9ms |
| Sahi password block mein | 429 | 1.4ms |

Browser mein taken par button disabled, available green, login
success, aur 429 message 60 seconds ke saath screen par dekha.

![Signup taken](screenshots/browser-signup-taken.png)
![Login 429](screenshots/browser-login-429.png)
