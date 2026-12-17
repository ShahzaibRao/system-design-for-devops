# Chapter 01 — Simple signup/login

Episode 1 ka exact code. `main.py` mein FastAPI app hai: health check, signup aur login.
Users sirf memory (dictionary) mein hain, koi database nahi.

## Chalana
```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/uvicorn main:app --port 8000
```

## Test (curl)
```bash
curl -i http://127.0.0.1:8000/health
# 200 {"status":"ok","app":"social-lab"}

curl -i -X POST http://127.0.0.1:8000/api/v1/auth/signup -H "Content-Type: application/json" -d '{"username":"ali","email":"ali@example.com","password":"secret123"}'
# 201 {"id":1,"username":"ali","email":"ali@example.com"}

# wohi command dobara: 400 {"detail":"username taken"}
# email ke baghair signup: 422, loc ["body","email"]

curl -i -X POST http://127.0.0.1:8000/api/v1/auth/login -H "Content-Type: application/json" -d '{"username":"ali","password":"secret123"}'
# 200 {"message":"login successful","username":"ali"}

# password "wrongpass": 401 {"detail":"invalid username or password"}
```

## Kamzoriyan (jaan boojh kar, aglay chapters mein theek hongi)
- Server restart karo to saaray users ur jate hain (memory only, database nahi).
- Password waisay ka waisa save hota hai (plain text) — Chapter 02 mein hashing.
- Email check har user ko aik aik kar ke dekhta hai, O(n).
- Ghalat password ki koshishon par koi rok nahi (rate limiting baad mein).
