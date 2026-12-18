import os
import time
from contextlib import asynccontextmanager

import bcrypt
from fastapi import FastAPI, HTTPException
from fastapi.responses import Response
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Histogram, generate_latest
from pydantic import BaseModel
from pymongo import MongoClient
from pymongo.errors import DuplicateKeyError

from bloom import BloomFilter

MONGO_URI = os.environ.get("MONGO_URI", "mongodb://localhost:27017")
FILTER_ENABLED = os.environ.get("FILTER_ENABLED", "true").lower() == "true"
# Filter ka size users ke hisaab se rakho: capacity se zyada naam
# daalo ge to false positive barhta jaye ga aur faida khatam ho jaye ga.
FILTER_CAPACITY = int(os.environ.get("FILTER_CAPACITY", "10000"))
# Chapter 6: bcrypt cost. Default 12 hai, yehi production wali setting hai.
# Cost 1 barhana matlab kaam dugna. Env se sirf is liye diya hai taake
# load test mein naap saken ke cost badalne se throughput par kya asar
# parta hai. Production mein cost ghata kar speed lena password ki
# hifazat bechna hai — ye switch tajurbay ke liye hai, shortcut ke liye nahi.
BCRYPT_ROUNDS = int(os.environ.get("BCRYPT_ROUNDS", "12"))
client = MongoClient(MONGO_URI)
db = client["social_lab"]
users_collection = db["users"]
users_collection.create_index("username", unique=True)
users_collection.create_index("email", unique=True)

# Filter RAM mein rehta hai. Database asal sach hai, filter sirf pehla jawab hai.
username_filter = BloomFilter(capacity=FILTER_CAPACITY, error_rate=0.01)
stats = {"usernames_loaded": 0, "db_queries": 0, "db_queries_saved": 0}

# Chapter 5: metrics. Counter sirf barhta hai, kabhi kam nahi hota.
# result label batata hai jawab kahan se aaya:
#   filter_no_db  = filter ne pakka nahi kaha, database tak gaye hi nahi
#   db_taken      = filter ne shayad kaha, database ne liya hua confirm kiya
#   db_available  = filter ne shayad kaha, database ne khaali kaha
#                   (false positive, database ne jawab durust kar diya;
#                    filter band ho to har khaali naam yahin aata hai)
USERNAME_CHECK_TOTAL = Counter(
    "sociallab_username_check_total",
    "Username availability checks by outcome",
    ["result"],
)
# Histogram har check ka waqt naapta hai, taake p95 nikaal saken.
# Sirf average mat dekho: average chhupa deta hai ke kuch users
# kitna zyada intezaar karte hain.
USERNAME_CHECK_DURATION = Histogram(
    "sociallab_username_check_duration_seconds",
    "Username availability check duration in seconds",
)

# Chapter 6: signup aur login ke metrics bhi. Chapter 5 mein sirf
# username check naap rahe thay, signup andhere mein tha.
# Buckets jaan boojh kar baray rakhe hain: bcrypt wala kaam
# millisecondon mein nahi, second ke hison mein hota hai.
# Default buckets (5ms, 10ms...) yahan sab aik hi dabay mein girte.
AUTH_BUCKETS = (0.05, 0.1, 0.25, 0.5, 0.75, 1.0, 1.5, 2.0, 3.0, 5.0, float("inf"))
SIGNUP_TOTAL = Counter(
    "sociallab_signup_total",
    "Signup attempts by outcome",
    ["result"],
)
SIGNUP_DURATION = Histogram(
    "sociallab_signup_duration_seconds",
    "Signup duration in seconds",
    buckets=AUTH_BUCKETS,
)
LOGIN_TOTAL = Counter(
    "sociallab_login_total",
    "Login attempts by outcome",
    ["result"],
)
LOGIN_DURATION = Histogram(
    "sociallab_login_duration_seconds",
    "Login duration in seconds",
    buckets=AUTH_BUCKETS,
)


@asynccontextmanager
async def lifespan(app):
    # Restart par RAM saaf ho jati hai, is liye startup par saaray
    # usernames database se filter mein dobara load karte hain.
    # Note: counters bhi RAM mein hain, restart par zero se shuru hote
    # hain. Ye normal hai — Prometheus purani history sambhaal kar
    # rakhta hai, app ko yaad rakhne ki zaroorat nahi.
    count = 0
    for user in users_collection.find({}, {"username": 1}):
        username_filter.add(user["username"])
        count += 1
    stats["usernames_loaded"] = count
    print(f"Bloom filter loaded: {count} usernames from MongoDB (FILTER_ENABLED={FILTER_ENABLED})", flush=True)
    print(f"bcrypt rounds: {BCRYPT_ROUNDS}", flush=True)
    yield


app = FastAPI(title="social-lab", lifespan=lifespan)


class SignupRequest(BaseModel):
    username: str
    email: str
    password: str


class LoginRequest(BaseModel):
    username: str
    password: str


@app.get("/health")
def health():
    return {"status": "ok", "app": "social-lab"}


@app.get("/metrics")
def metrics():
    # Prometheus har chand second baad yahan aata hai aur ye numbers
    # utha kar le jata hai. Isay scrape kehte hain.
    # Khaas baat: app Prometheus ko kuch bhejti nahi, Prometheus
    # khud aa kar leta hai (pull model).
    return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)


@app.get("/api/v1/auth/check-username")
def check_username(username: str):
    start_time = time.time()
    if FILTER_ENABLED and username not in username_filter:
        # Pakka jawab: ye username nahi hai. Database tak gaye hi nahi.
        stats["db_queries_saved"] += 1
        USERNAME_CHECK_TOTAL.labels(result="filter_no_db").inc()
        USERNAME_CHECK_DURATION.observe(time.time() - start_time)
        return {"username": username, "available": True}
    # Filter band hai, ya jawab "shayad hai" hai: database se pakka karo.
    stats["db_queries"] += 1
    user = users_collection.find_one({"username": username})
    result = "db_taken" if user else "db_available"
    USERNAME_CHECK_TOTAL.labels(result=result).inc()
    USERNAME_CHECK_DURATION.observe(time.time() - start_time)
    return {"username": username, "available": user is None}


@app.get("/api/v1/auth/filter-stats")
def filter_stats():
    return {"filter_enabled": FILTER_ENABLED, **stats}


@app.post("/api/v1/auth/signup", status_code=201)
def signup(data: SignupRequest):
    start_time = time.time()
    result_label = "taken"
    try:
        if FILTER_ENABLED:
            if data.username in username_filter:
                if users_collection.find_one({"username": data.username}):
                    raise HTTPException(status_code=400, detail="username taken")
        else:
            if users_collection.find_one({"username": data.username}):
                raise HTTPException(status_code=400, detail="username taken")
        if users_collection.find_one({"email": data.email}):
            raise HTTPException(status_code=400, detail="email taken")
        # Yehi wo line hai jo signup ko sust karti hai, aur jaan boojh kar.
        # bcrypt ka cost jitna zyada, hash utna sust, password guess karna
        # utna mehnga. Susti yahan bug nahi, hifazat hai.
        password_hash = bcrypt.hashpw(
            data.password.encode(), bcrypt.gensalt(rounds=BCRYPT_ROUNDS)
        )
        try:
            result = users_collection.insert_one({
                "username": data.username,
                "email": data.email,
                "password_hash": password_hash,
            })
        except DuplicateKeyError:
            raise HTTPException(status_code=400, detail="username or email taken")
        # Pehle database mein likha, phir filter mein. Order ulta mat karo.
        username_filter.add(data.username)
        result_label = "created"
        return {"id": str(result.inserted_id), "username": data.username, "email": data.email}
    finally:
        SIGNUP_TOTAL.labels(result=result_label).inc()
        SIGNUP_DURATION.observe(time.time() - start_time)


@app.post("/api/v1/auth/login")
def login(data: LoginRequest):
    start_time = time.time()
    result_label = "failed"
    try:
        user = users_collection.find_one({"username": data.username})
        # Login par bhi bcrypt ka wahi kharcha hai: checkpw hash ko
        # dobara bana kar milata hai. Is liye login bhi sust hai,
        # aur is liye login par rate limit agla chapter hai.
        if not user or not bcrypt.checkpw(data.password.encode(), user["password_hash"]):
            raise HTTPException(status_code=401, detail="invalid username or password")
        result_label = "success"
        return {"message": "login successful", "username": user["username"]}
    finally:
        LOGIN_TOTAL.labels(result=result_label).inc()
        LOGIN_DURATION.observe(time.time() - start_time)
