import hashlib
import json
import hmac
import os
import secrets
import threading
import time
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone

import bcrypt
from pathlib import Path

from fastapi import Cookie, FastAPI, Header, HTTPException
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Histogram, generate_latest
from pydantic import BaseModel
from pymongo import MongoClient
from pymongo.read_preferences import ReadPreference
from bson import ObjectId
from pymongo.errors import DuplicateKeyError

from bloom import BloomFilter
import redis

MONGO_URI = os.environ.get("MONGO_URI", "mongodb://localhost:27017")
# Chapter 22: app-level read/write split. Faisla replication
# nahi karti, driver karta hai: write hamesha primary par,
# read kahan se aaye ye readPreference tay karta hai.
# URI mein replicaSet=rs0 ho to driver teeno members ko
# janta hai — primary gir jaye to naya primary khud dhoond
# leta hai (Chapter 21 mein URI purani thi, is liye election
# ke bawajood feed 500 thi). readPreference=secondaryPreferred
# URI mein lagao to aam reads secondary se aati hain, primary
# writes ke liye halka rehta hai. Qeemat: secondary peeche ho
# sakta hai (lag), is liye jo read apni hi write ke foran
# baad hai (read-after-write) wo neeche PRIMARY override se
# primary se parhi jati hai — warna taaza post secondary par
# na milne se 500/404 aata hai, fleet par naapa gaya tha.
# Chapter 24: Kafka async likes. Flag off ho to like sync
# hai (MongoDB update request ke andar), flag on ho to like
# aik event ban kar post-likes topic mein jata hai aur
# consumer usay baad mein lagata hai. Jawab mein count purana
# aata hai (eventual consistency) — ye async ki qeemat hai.
# Auth, CSRF aur post-exists check dono raaston par pehle
# hote hain, security nahi badalti, sirf write badalti hai.
# Producer lazy hai: flag off ho to Kafka se rabta hi nahi
# banta, app broker ke baghair bhi chalti hai.
KAFKA_LIKES_ENABLED = os.environ.get("KAFKA_LIKES_ENABLED", "false").lower() == "true"
KAFKA_BOOTSTRAP_SERVERS = os.environ.get("KAFKA_BOOTSTRAP_SERVERS", "localhost:9092")
KAFKA_LIKES_TOPIC = "post-likes"
_kafka_producer = None


def get_kafka_producer():
    global _kafka_producer
    if _kafka_producer is None:
        from kafka import KafkaProducer

        _kafka_producer = KafkaProducer(
            bootstrap_servers=KAFKA_BOOTSTRAP_SERVERS,
            value_serializer=lambda v: json.dumps(v).encode("utf-8"),
            # acks=1: leader broker likh le to jawab. Single
            # broker par acks=all bhi yehi hai. Production
            # (3 brokers, RF3) mein acks=all rakho warna
            # leader girne par ack shuda event gum sakta hai.
            acks=1,
            retries=3,
            linger_ms=5,
        )
    return _kafka_producer


FILTER_ENABLED = os.environ.get("FILTER_ENABLED", "true").lower() == "true"
# Chapter 6: bcrypt cost. Default 12 hai, yehi production wali setting hai.
# Cost 1 barhana matlab kaam dugna. Env se sirf is liye diya hai taake
# load test mein naap saken ke cost badalne se throughput par kya asar
# parta hai. Production mein cost ghata kar speed lena password ki
# hifazat bechna hai — ye switch tajurbay ke liye hai, shortcut ke liye nahi.
BCRYPT_ROUNDS = int(os.environ.get("BCRYPT_ROUNDS", "12"))
# Chapter 7: login rate limit. Default ON hai: 5 koshishon ke baad
# 60 second ka block, per username. Env se is liye diya hai taake
# pehle limit band kar ke hamla naap saken, phir limit on kar ke
# wahi hamla dobara naap saken — farq hi saboot hai.
# RATE_LIMIT_BLOCK_SECONDS test mein chhota kar ke block ka khatam
# hona bhi naap sakte hain, warna har tajurbay mein 60 second rukna
# pare ga. Production mein ye values apni marzi se nahi, soch kar
# rakho: bohat sakht limit asal user ko bahar band kar deti hai,
# bohat naram limit hamlaawar ko raasta de deti hai.
RATE_LIMIT_ENABLED = os.environ.get("RATE_LIMIT_ENABLED", "true").lower() == "true"
RATE_LIMIT_MAX_ATTEMPTS = int(os.environ.get("RATE_LIMIT_MAX_ATTEMPTS", "5"))
RATE_LIMIT_BLOCK_SECONDS = int(os.environ.get("RATE_LIMIT_BLOCK_SECONDS", "60"))
client = MongoClient(MONGO_URI)
db = client["social_lab"]
users_collection = db["users"]
users_collection.create_index("username", unique=True)
users_collection.create_index("email", unique=True)

# Chapter 9: feed. Posts alag collection mein hain, users se alag.
# Har post aik document hai: username, content, created_at,
# liked_by (list), comments (list, post ke andar hi), views (count).
# created_at par descending index hai taake feed "newest first"
# baghair poori collection sort kiye mil jaye. Index na ho to
# MongoDB har feed request par saaray posts sort kare ga —
# posts barhtay jayen ge, feed sust hoti jaye gi.
posts_collection = db["posts"]
# Chapter 20: compound indexes. Pehle sirf created_at par
# index tha, lekin queries badal gayin:
#   global feed:   sort (created_at desc, _id desc)
#   followed feed: username IN (...) + wahi sort
# Sort do fields ka tha aur index aik ka, is liye planner
# ko COLLSCAN + memory SORT karna parta tha — Chapter 19
# mein naapa tha: 20 posts ke liye 2,005 examined.
# Index sort tabhi bachata hai jab sort keys index ka
# prefix hon, usi order mein.
# ESR rule: Equality pehle, phir Sort, phir Range.
# Followed feed mein username equality ($in) hai, phir sort
# (created_at, _id) usi order mein — is liye pehla index
# (username, created_at, _id) hai. Global feed ke liye
# (created_at, _id) hai.
# Purana single-field index hata diya: wo (created_at, _id)
# ka prefix hai, compound wahi query bhi serve kar leta
# hai. Do index rakhna har write par double maintenance aur
# storage hai. Migration note: code purana index dobara
# nahi banata, lekin maujooda database se usay haath se
# drop karna parta hai (db.posts.drop_index("created_at_-1"))
# — create_index sirf jorta hai, purana khud nahi hatata.
# Index ki qeemat bhi hai: har insert/update par har index
# update hota hai, storage aur memory lagti hai. Is liye
# har field par index nahi lagate, sirf un queries par jo
# asal mein chalti hain, unhi ke order mein.
posts_collection.create_index(
    [("username", 1), ("created_at", -1), ("_id", -1)]
)
posts_collection.create_index([("created_at", -1), ("_id", -1)])

# Chapter 10: sessions. Login par server aik random token banata
# hai (secrets.token_hex(32) = 64 hex characters, 256-bit random,
# guess karna practically impossible) aur MongoDB ki sessions
# collection mein rakhta hai. Token hi "main logged in hoon" ka
# saboot hai — password har request par nahi bhejna parta.
# Expiry 24 ghantay demo value hai; production mein 1-2 ghantay
# plus refresh token hota hai (aage ka chapter).
# TTL index expires_at par hai: MongoDB expired sessions khud
# delete kar deta hai. Lekin code bhi har request par expiry
# check karta hai, kyunke TTL cleanup dair se chal sakta hai —
# expired token aik minute bhi zyada nahi chalna chahiye.
# Chapter 11 patch, do hisay:
#  3a: database mein token ka sirf SHA256 hash hai, token khud
#      nahi. Database leak ho to hash se session nahi banta,
#      bilkul password hashing ki tarah (Chapter 02).
#  3b: token browser mein localStorage ki jagah HttpOnly cookie
#      mein hai. Browser cookie khud bhejta hai, lekin JavaScript
#      usay parh nahi sakta — page par script chal bhi jaye to
#      token ki value chori nahi hoti.
# Migration note: purani plaintext sessions delete karni parti
# hain. Un documents mein token_hash field hai hi nahi, MongoDB
# missing field ko null samajhta hai, aur unique index par saaray
# null takra jate hain — app startup par crash ho jati hai.
# Naya unique field + purana data = migration lazmi hai.
sessions_collection = db["sessions"]
sessions_collection.create_index("token_hash", unique=True)
sessions_collection.create_index("expires_at", expireAfterSeconds=0)
# Chapter 14: refresh tokens bhi sessions ki tarah sirf SHA256
# hash mein store hote hain, token khud kabhi database mein
# nahi. used_refresh_tokens mein istemal ho chuke refresh
# tokens ke hash rehte hain (TTL se saaf) — purana token
# dobara aaye to ye chori ka saboot hai, dekho refresh().
refresh_tokens_collection = db["refresh_tokens"]
refresh_tokens_collection.create_index("token_hash", unique=True)
refresh_tokens_collection.create_index("expires_at", expireAfterSeconds=0)
used_refresh_tokens_collection = db["used_refresh_tokens"]
used_refresh_tokens_collection.create_index("token_hash", unique=True)
used_refresh_tokens_collection.create_index("expires_at", expireAfterSeconds=0)
# Chapter 19: follows. Har follow aik document hai:
# {follower, following, created_at}. Unique compound index
# database level par rokta hai ke aik user doosray ko do
# dafa follow karay — app ka check bhool bhi jaye to
# database duplicate nahi banne de ga. Ye Chapter 16 ka
# sabak hai: hifazat wahan lagao jahan chook na sakay.
follows_collection = db["follows"]
follows_collection.create_index(
    [("follower", 1), ("following", 1)], unique=True
)
SESSION_EXPIRY_HOURS = 24
SESSION_COOKIE = "social_lab_session"
# secure=True sirf HTTPS par chalta hai. Localhost HTTP demo mein
# False hai, warna browser cookie bhejay ga hi nahi. Production
# mein COOKIE_SECURE=true lazmi hai — ye env is liye hai taake
# demo aur production ka farq code mein saaf dikhe, chhupa na ho.
COOKIE_SECURE = os.environ.get("COOKIE_SECURE", "false").lower() == "true"
# Chapter 12: CSRF double-submit. Cookie browser khud bhejta hai,
# is liye cookie akeli ye nahi bata sakti request apni site se
# aayi ya doosri site ne karwayi. Doosri value chahiye jo sirf
# apni site ka JavaScript bhej sakay: login par aik csrf_token
# cookie bhi milti hai jo HttpOnly NAHI hai (JavaScript parh kar
# X-CSRF-Token header mein bhejta hai). Doosri site cookie ki
# value parh nahi sakti (same-origin policy), is liye matching
# header bhej hi nahi sakti; custom header CORS preflight bhi
# mangta hai jo ye server allow nahi karta.
# CSRF token session token nahi hai — is ke leak honay se session
# nahi milta, ye sirf saboot hai request apni page se aayi.
CSRF_COOKIE = "csrf_token"
# Chapter 14: session (access token) ab 15 minute ka hai,
# refresh token 7 din ka. Chori hua access cookie sirf
# 15 minute chale ga, chaubees ghantay nahi. User ko har
# 15 minute login nahi karna parta kyunke page refresh
# token se chup chaap naya access le leta hai (silent
# refresh). Refresh har istemal par badal jata hai
# (rotation): purana mar jata hai, naya milta hai.
# Flag off ho to purana behaviour: 24 ghantay session,
# refresh cookie nahi, refresh endpoint 404.
ACCESS_TOKEN_TTL_SECONDS = int(os.environ.get("ACCESS_TOKEN_TTL_SECONDS", "900"))
REFRESH_TOKEN_TTL_DAYS = int(os.environ.get("REFRESH_TOKEN_TTL_DAYS", "7"))
REFRESH_TOKENS_ENABLED = os.environ.get("REFRESH_TOKENS_ENABLED", "true").lower() == "true"
REFRESH_COOKIE = "social_lab_refresh"
# Refresh cookie ka path sirf auth tak mehdood hai: feed/post
# wali har request ke saath ye lamba token safar hi nahi
# karta, sirf refresh/logout par jata hai. Jo cheez jahan
# chahiye hi nahi, wahan bhejo hi mat.
REFRESH_COOKIE_PATH = "/api/v1/auth"

# Chapter 13: unique views Redis HyperLogLog mein hain.
# Total views MongoDB mein rehte hain (asal sach, permanent),
# unique ka sketch Redis mein hai (RAM, tez, chhota: har post
# ka sketch ~12KB, chahe 100 log dekhen ya 100,000).
# HyperLogLog naam store nahi karta, hash ka sketch rakhta hai,
# is liye ginti taqreeban hai (~0.81% error) aur "kis ne dekha"
# ka jawab ye de hi nahi sakta. Exact list chahiye to Set rakho
# aur RAM ki qeemat do — ye trade-off hai, jaadu nahi.
# Fail-open qaaida: Redis band ho to view phir bhi kamyab ho,
# total barhay, unique_views null aaye (jhoota 0 nahi). Redis
# accelerator hai, source of truth nahi — us ke girnay se app
# nahi girni chahiye.
REDIS_URL = os.environ.get("REDIS_URL", "redis://localhost:6379/0")
UNIQUE_VIEWS_ENABLED = os.environ.get("UNIQUE_VIEWS_ENABLED", "true").lower() == "true"
try:
    redis_client = redis.Redis.from_url(
        REDIS_URL, decode_responses=True, socket_connect_timeout=2,
        socket_timeout=2,
    )
    redis_client.ping()
except Exception:
    # Startup par Redis na milay to app phir bhi chale gi,
    # unique_views null aaye ga. Restart par dobara koshish ho gi.
    redis_client = None


def track_unique_view(post_id, username):
    # PFADD: username pehle se sketch mein ho to kuch nahi
    # badalta, naya ho to sketch update hota hai. Isi liye
    # refresh unique nahi barhata.
    if not UNIQUE_VIEWS_ENABLED or redis_client is None:
        return
    try:
        redis_client.pfadd("uv:post:" + post_id, username)
    except Exception:
        pass  # fail-open: Redis ki ghalti view ko nahi rokti


def get_unique_views(post_id):
    # PFCOUNT: sketch se taqreeban ginti. Key na ho to 0.
    # Redis band/flag off ho to None — "maloom nahi" aur
    # "zero" do alag baatein hain, inhein milao mat.
    if not UNIQUE_VIEWS_ENABLED or redis_client is None:
        return None
    try:
        return redis_client.pfcount("uv:post:" + post_id)
    except Exception:
        return None

# Filter RAM mein rehta hai. Database asal sach hai, filter sirf pehla jawab hai.
username_filter = BloomFilter(capacity=10000, error_rate=0.01)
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

# Chapter 9: feed ke metrics. Chapter 5 ka sabak yahan bhi:
# jo cheez naapi nahi, wo production mein andhere mein hai.
POST_TOTAL = Counter(
    "sociallab_post_total", "Posts created",
)
FEED_REQUEST_TOTAL = Counter(
    "sociallab_feed_request_total", "Feed requests",
)
FEED_DURATION = Histogram(
    "sociallab_feed_duration_seconds", "Feed duration in seconds",
)

# Chapter 7: har username ki koshishon ka hisaab RAM mein.
#   {"count": kitni koshishein ho chuki, "blocked_until": kab tak block}
# Ye RAM mein hai, is liye restart par saaf ho jata hai, aur har
# worker/machine ka apna hisaab ho ga. Aik machine par theek hai.
# Zyada machinein aayen to ye hisaab shared jagah par rakhna pare ga
# (maslan Redis ka atomic INCR), warna hamlaawar har machine se
# 5, 5 koshishein free mein le jaye ga.
login_attempts = {}
# Lock sirf "check + count barhao" walay chhotay se hisay ke gird hai.
# Wajah neeche login() mein likhi hai: count bcrypt se PEHLE barhana
# hai, warna parallel hamlay mein limit phisal jati hai.
login_lock = threading.Lock()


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
    print(
        f"rate limit: enabled={RATE_LIMIT_ENABLED} "
        f"max_attempts={RATE_LIMIT_MAX_ATTEMPTS} "
        f"block_seconds={RATE_LIMIT_BLOCK_SECONDS}",
        flush=True,
    )
    yield


app = FastAPI(title="social-lab", lifespan=lifespan)

# Chapter 15: CSP (Content-Security-Policy) header har jawab
# par. Chapter 11 mein textContent ne script ko page mein
# ghusne se roka tha, HttpOnly ne token chhupaya tha,
# Chapter 12 ne doosri site ko roka tha. CSP agli parat hai:
# script kisi tarah page tak pohanch bhi jaye to browser
# usay chalaye hi na, jab tak wo apni site ki file se na aaya
# ho. Policy browser ko diya gaya qaaida hai, server ka
# check nahi — is liye is ka asal saboot browser mein dikhta
# hai, curl sirf header ki maujoodgi sabit karta hai.
#   default-src 'self'  : sab kuch sirf apni site se
#   script-src 'self'   : script sirf apni .js files se,
#                         inline script aur bahar ki script band
#   style-src 'self'    : style sirf apni CSS files se,
#                         inline style= band (JavaScript se
#                         element.style.color lagana CSSOM hai,
#                         wo band nahi hota — app is par chalti hai)
#   connect-src 'self'  : fetch/XHR sirf apni site ko, chori
#                         kiya data bahar bhejna band
#   img-src 'self' data:: tasveer apni site ya data: se
#   object-src 'none'   : plugin/object bilkul band
#   base-uri 'self'     : <base> tag se rasta badalna band
#   frame-ancestors 'none': koi site is page ko iframe mein
#                         nahi daal sakti (clickjacking band)
# Flag off ho to header gayab, purana behaviour — farq live
# dikhane ke liye. Production mein flag off kabhi mat rakho.
CSP_ENABLED = os.environ.get("CSP_ENABLED", "true").lower() == "true"
# Chapter 16: authorization. Authentication batata hai tum
# kaun ho, authorization batata hai tum kis cheez ko haath
# laga sakte ho. Login hona har post ka maalik hona nahi hai.
# Flag sirf demo ke liye hai: off kar ke wahi purani kamzori
# (IDOR) dobara dikha sakte hain. Production mein off kabhi
# mat rakho — flag off matlab koi bhi kisi ki post delete
# kar sakta hai.
OWNER_CHECK_ENABLED = os.environ.get("OWNER_CHECK_ENABLED", "true").lower() == "true"
# Chapter 17: cursor pagination. Feed pehle sirf newest 20
# deti thi, post 21 tak pohanchne ka rasta hi nahi tha.
# Offset (skip) wala rasta page number ke saath mehnga hota
# hai: page 100 ke liye database pehle 2000 parh kar phenkta
# hai, phir 20 deta hai. Cursor wala rasta marker hai: client
# aakhri dekhi hui post ka nishan wapas bhejta hai, database
# index se seedha wahan seek karta hai. Har page ki qeemat
# aik page jitni, page 1 ho ya page 100.
# Flag sirf demo ke liye hai: off kar ke purani list wali
# feed dobara dikha sakte hain. Production mein off kabhi
# mat rakho, warna post 21 phir ghayab ho jaye gi.
CURSOR_PAGINATION_ENABLED = os.environ.get("CURSOR_PAGINATION_ENABLED", "true").lower() == "true"
# Chapter 18: feed cache (cache-aside). Har feed request
# MongoDB query + 20 PFCOUNT karti thi, chahe wahi page
# sau dafa maanga jaye. Ab app pehle Redis mein dekhti hai:
# mila to HIT, MongoDB chhua hi nahi. Na mila to MISS,
# MongoDB se la kar Redis mein rakh diya, agli dafa HIT.
# Do cheezein cache ko imaandar rakhti hain:
#   TTL (60 second): invalidation kahin chook bhi jaye to
#     jawab TTL se zyada purana nahi ho sakta. Ye safety
#     net hai, asal freshness nahi.
#   Write par invalidation: post bane, like, comment ya
#     delete ho to feed cache foran saaf. Nayi post TTL
#     tak chhupi rahe, ye qabool nahi.
# Views jaan boojh kar stale rehne diye hain TTL tak: view
# har feed load par badalta hai, har view par cache saaf
# karen to HIT kabhi mile ga hi nahi. Views ka number 60
# second peeche ho, chalega. Nayi post chhupi ho, nahi
# chalega. Ye trade-off hai, ghalti nahi.
# Flag sirf demo ke liye hai: off kar ke baseline naap sakte
# hain. Production mein off matlab har request MongoDB par.
FEED_CACHE_ENABLED = os.environ.get("FEED_CACHE_ENABLED", "true").lower() == "true"
FEED_CACHE_TTL_SECONDS = int(os.environ.get("FEED_CACHE_TTL_SECONDS", "60"))
# Chapter 19: followers + followed-only feed. Concept fan-out
# hai: pull (read par) vs push (write par). Hum pull bana
# rahe hain: followed feed read ke waqt query chalti hai,
# username IN following. Write sasta hai, sirf aik follows
# row. Read ki qeemat following aur posts ke saath barhti
# hai. Push is ka ulta hai: har nayi post har follower ke
# inbox mein copy, read tez lekin write mehnga, storage
# zyada, background workers chahiye. Chhoti app ke liye pull
# sahi hai, celebrity scale par push jeetta hai.
# Flag sirf demo ke liye hai: off kar ke chaaron follow
# endpoints 404 dete hain, purani app wali haalat.
FOLLOW_ENABLED = os.environ.get("FOLLOW_ENABLED", "true").lower() == "true"
CSP_POLICY = (
    "default-src 'self'; script-src 'self'; style-src 'self'; "
    "connect-src 'self'; img-src 'self' data:; object-src 'none'; "
    "base-uri 'self'; frame-ancestors 'none'"
)


@app.middleware("http")
async def csp_middleware(request, call_next):
    # Middleware har jawab par chalta hai: page, static file,
    # API JSON sab par. JSON par header bekaar hai (browser
    # CSP sirf documents par lagata hai) lekin is se sabit
    # hota hai koi rasta chhoota nahi — kal koi naya page
    # bane to us par bhi policy khud lag jaye gi.
    response = await call_next(request)
    if CSP_ENABLED:
        response.headers["Content-Security-Policy"] = CSP_POLICY
    return response

# Chapter 8: frontend pages. Wahi FastAPI app ab static files bhi
# deti hai: / par signup page, /static/ ke neeche baaki files.
# Same origin hai, is liye JavaScript seedha /api/v1/... bulata hai
# aur CORS ki setting hi nahi chahiye. Alag frontend server hota
# to CORS, alag deploy, alag domain, sab sambhalna parta.
# Path __file__ se banta hai, working directory se nahi, taake
# uvicorn kahin se bhi chalao, frontend mil jaye.
FRONTEND_DIR = Path(__file__).resolve().parent / "frontend"
app.mount("/static", StaticFiles(directory=FRONTEND_DIR), name="static")


def get_username_from_cookie(social_lab_session):
    # Chapter 11: pehchan cookie se hai, Bearer header se nahi.
    # Cookie ki value hash kar ke database mein dhoondtay hain —
    # asal token database mein hai hi nahi ke leak ho.
    # Jawab har nakami par wahi generic 401 hai.
    if not social_lab_session:
        raise HTTPException(status_code=401, detail="invalid or expired session")
    token_hash = hashlib.sha256(social_lab_session.encode()).hexdigest()
    # Chapter 22: session read PRIMARY se. Login ne session
    # abhi primary par likha hai; secondaryPreferred par ye
    # read lag ki wajah se khaali aa sakti hai aur user
    # login ke foran baad 401 kha jaye ga. Auth read chhoti
    # aur ahem hai, is ki qeemat primary par qabool hai.
    # Feed jaisi bari reads secondary par rehti hain.
    session = sessions_collection.with_options(
        read_preference=ReadPreference.PRIMARY
    ).find_one({"token_hash": token_hash})
    if not session:
        raise HTTPException(status_code=401, detail="invalid or expired session")
    expires_at = session.get("expires_at")
    if expires_at and expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)
    if expires_at and datetime.now(timezone.utc) >= expires_at:
        sessions_collection.delete_one({"token_hash": token_hash})
        raise HTTPException(status_code=401, detail="invalid or expired session")
    return session["username"]


def validate_csrf(csrf_token_cookie, csrf_token_header):
    # Header aur cookie barabar hon to request apni page se hai.
    # hmac.compare_digest istemal karo, == nahi: == pehle farq
    # par ruk jata hai, waqt naap kar token harf ba harf guess
    # ho sakta hai (timing attack). compare_digest hamesha poora
    # muqabla karta hai.
    if not csrf_token_cookie or not csrf_token_header:
        raise HTTPException(status_code=403, detail="csrf token missing")
    if not hmac.compare_digest(csrf_token_cookie, csrf_token_header):
        raise HTTPException(status_code=403, detail="csrf token invalid")


class SignupRequest(BaseModel):
    username: str
    email: str
    password: str


class LoginRequest(BaseModel):
    username: str
    password: str


@app.get("/")
def root():
    return FileResponse(FRONTEND_DIR / "signup.html")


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


def issue_access_and_refresh(response, username):
    # Login aur refresh dono yahin se token lete hain, taake
    # dono jagah cookie flags kabhi alag na ho jayen.
    now = datetime.now(timezone.utc)
    token = secrets.token_hex(32)
    access_ttl = ACCESS_TOKEN_TTL_SECONDS if REFRESH_TOKENS_ENABLED else SESSION_EXPIRY_HOURS * 3600
    sessions_collection.insert_one({
        "token_hash": hashlib.sha256(token.encode()).hexdigest(),
        "username": username,
        "created_at": now,
        "expires_at": now + timedelta(seconds=access_ttl),
    })
    response.set_cookie(
        key=SESSION_COOKIE, value=token, httponly=True,
        samesite="lax", max_age=access_ttl, path="/",
        secure=COOKIE_SECURE,
    )
    if REFRESH_TOKENS_ENABLED:
        refresh_token = secrets.token_hex(32)
        refresh_tokens_collection.insert_one({
            "token_hash": hashlib.sha256(refresh_token.encode()).hexdigest(),
            "username": username,
            "created_at": now,
            "expires_at": now + timedelta(days=REFRESH_TOKEN_TTL_DAYS),
        })
        response.set_cookie(
            key=REFRESH_COOKIE, value=refresh_token, httponly=True,
            samesite="lax", max_age=REFRESH_TOKEN_TTL_DAYS * 24 * 3600,
            path=REFRESH_COOKIE_PATH, secure=COOKIE_SECURE,
        )


@app.post("/api/v1/auth/login")
def login(data: LoginRequest, response: Response):
    start_time = time.time()
    result_label = "failed"
    try:
        if RATE_LIMIT_ENABLED:
            # Chapter 7 ka dil yehi hai. Count bcrypt se PEHLE barhao,
            # aur check + count aik lock ke andar karo.
            #
            # Kyun? Pehli koshish mein count ghalat password ke BAAD
            # barhaya tha. Aik aik kar ke bhejo to bilkul theek chalta
            # hai: 5 ghalat, phir 429. Lekin 10 koshishein aik saath
            # aayen to sab block-check se guzar jati hain jab count
            # abhi zero hai, kyunke pehli 5 ka bcrypt abhi chal raha
            # hota hai (har aik ~300ms). Count barhta hai bohat dair
            # se. Naap kar dekha: 10 parallel hamlaawaron ki 100
            # koshishon mein 5 ki jagah 10 koshishein bcrypt tak
            # ghus gayin, sirf 90 rukein. Limit dugni phisal gayi.
            # Isay race kehte hain:
            # check pehle, amal baad mein, aur darmiyan mein duniya
            # badal gayi.
            #
            # Hal: pehle darwazay par gin lo, phir andar bhejo.
            # Lock is liye hai ke do parallel requestein aik hi count
            # parh kar dono "5 se kam hai" na samajh lein. Lock sirf
            # is chhotay hisay par hai (microseconds), bcrypt lock ke
            # BAHAR chalta hai, warna saaray login aik qataar mein
            # kharay ho jayen ge aur susti dugni ho jaye gi.
            with login_lock:
                now = time.time()
                record = login_attempts.get(data.username)
                if record and record["blocked_until"] > now:
                    # Block hai: database bhi nahi, bcrypt bhi nahi.
                    # Jawab foran jata hai, CPU bachta hai. Yehi
                    # rate limit ka asal faida hai — hamlaawar ki
                    # koshish tumhari CPU nahi khaati.
                    # Note: sahi password bhi yahin ruk jaye ga,
                    # kyunke password check abhi hua hi nahi. Ye
                    # jaan boojh kar hai, lekin is ka matlab hai
                    # hamlaawar asal user ko bhi band kar sakta hai.
                    # Is trade-off par README mein baat hai.
                    result_label = "blocked"
                    retry_after = int(record["blocked_until"] - now) + 1
                    raise HTTPException(
                        status_code=429,
                        detail="too many login attempts, try again later",
                        headers={"Retry-After": str(retry_after)},
                    )
                if record and record["blocked_until"] and now >= record["blocked_until"]:
                    # Block khatam ho gaya: hisaab saaf, nayi shuruaat.
                    login_attempts.pop(data.username, None)
                    record = None
                if record is None:
                    record = {"count": 0, "blocked_until": 0}
                record["count"] += 1
                if record["count"] >= RATE_LIMIT_MAX_ATTEMPTS:
                    # 5th koshish khud andar jaye gi (401 ya 200),
                    # lekin darwaza usi lamhay band ho jata hai.
                    # 6th koshish 429 khaye gi, chahe parallel aaye.
                    record["blocked_until"] = now + RATE_LIMIT_BLOCK_SECONDS
                login_attempts[data.username] = record
        user = users_collection.find_one({"username": data.username})
        # Login par bhi bcrypt ka wahi kharcha hai: checkpw hash ko
        # dobara bana kar milata hai. Blocked request yahan tak
        # pohanchti hi nahi, is liye us ka kharcha zero hai.
        if not user or not bcrypt.checkpw(data.password.encode(), user["password_hash"]):
            raise HTTPException(status_code=401, detail="invalid username or password")
        if RATE_LIMIT_ENABLED:
            # Sahi password: hisaab saaf. Isi liye 5th koshish par
            # sahi password lag jaye to user band nahi hota — block
            # lag chuka tha, lekin kamyabi ne usay mita diya.
            with login_lock:
                login_attempts.pop(data.username, None)
        result_label = "success"
        # Chapter 10: login kamyab, ab session banao. Purane
        # fields (message, username) waisay hi hain, token juda
        # hai — purana frontend tootta nahi, isay backward
        # compatible kehte hain.
        # Chapter 14: access 15 minute, refresh 7 din (helper).
        # CSRF cookie ki umar refresh jitni hai, kyunke silent
        # refresh wali request ko bhi CSRF header chahiye —
        # CSRF cookie pehle mar jaye to refresh 403 khaye ga
        # aur user bila wajah login page par gir jaye ga.
        issue_access_and_refresh(response, user["username"])
        response.set_cookie(
            key=CSRF_COOKIE,
            value=secrets.token_hex(32),
            httponly=False,  # JavaScript parhay ga, ye session token nahi hai
            samesite="lax",
            max_age=(REFRESH_TOKEN_TTL_DAYS * 24 * 3600
                     if REFRESH_TOKENS_ENABLED
                     else SESSION_EXPIRY_HOURS * 3600),
            path="/",
            secure=COOKIE_SECURE,
        )
        return {"message": "login successful", "username": user["username"]}
    finally:
        LOGIN_TOTAL.labels(result=result_label).inc()
        LOGIN_DURATION.observe(time.time() - start_time)


@app.get("/api/v1/auth/me")
def me(social_lab_session: str = Cookie(None)):
    username = get_username_from_cookie(social_lab_session)
    return {"username": username}


@app.post("/api/v1/auth/logout")
def logout(
    response: Response,
    social_lab_session: str = Cookie(None),
    csrf_token: str = Cookie(None),
    x_csrf_token: str = Header(None),
    social_lab_refresh: str = Cookie(None),
):
    # Logout bhi CSRF se band hai — yehi wo endpoint tha jis par
    # hamla sab se pehle kamyab hua tha (body hi nahi chahiye thi).
    # Chapter 14: refresh token bhi server se delete hota hai,
    # warna logout ke baad bhi refresh se naya access ban jata
    # aur logout sirf dikhawa reh jata.
    if social_lab_session:
        validate_csrf(csrf_token, x_csrf_token)
        sessions_collection.delete_one(
            {"token_hash": hashlib.sha256(social_lab_session.encode()).hexdigest()}
        )
    if social_lab_refresh:
        refresh_tokens_collection.delete_one(
            {"token_hash": hashlib.sha256(social_lab_refresh.encode()).hexdigest()}
        )
    response.delete_cookie(key=SESSION_COOKIE, path="/")
    response.delete_cookie(key=CSRF_COOKIE, path="/")
    response.delete_cookie(key=REFRESH_COOKIE, path=REFRESH_COOKIE_PATH)
    return {"message": "logged out"}


@app.post("/api/v1/auth/refresh")
def refresh(
    response: Response,
    social_lab_refresh: str = Cookie(None),
    csrf_token: str = Cookie(None),
    x_csrf_token: str = Header(None),
):
    # Silent refresh: access mar gaya ho to page yahan aata hai,
    # refresh cookie ke badlay naya access + naya refresh milta
    # hai. CSRF check sab se pehle hai (Chapter 12 ka qaaida:
    # authenticated POST, header lazmi) — doosri site tumhare
    # browser se refresh bhi nahi karwa sakti.
    if not REFRESH_TOKENS_ENABLED:
        raise HTTPException(status_code=404, detail="refresh tokens disabled")
    validate_csrf(csrf_token, x_csrf_token)
    if not social_lab_refresh:
        raise HTTPException(status_code=401, detail="invalid or expired refresh token")
    refresh_hash = hashlib.sha256(social_lab_refresh.encode()).hexdigest()
    used = used_refresh_tokens_collection.find_one({"token_hash": refresh_hash})
    if used:
        # Ye token pehle istemal ho chuka hai. Rotation ke baad
        # purana token sirf chori ki copy ke paas ho sakta hai —
        # ye chori ka saboot hai. Us user ke saaray sessions aur
        # refresh tokens khatam: asal user ko dobara login karna
        # pare ga, lekin chor bhi bahar ho gaya. Takleef chhoti,
        # hifazat bari.
        username = used["username"]
        sessions_collection.delete_many({"username": username})
        refresh_tokens_collection.delete_many({"username": username})
        raise HTTPException(
            status_code=401,
            detail="refresh token reuse detected, all sessions revoked",
        )
    record = refresh_tokens_collection.find_one({"token_hash": refresh_hash})
    if not record:
        raise HTTPException(status_code=401, detail="invalid or expired refresh token")
    expires_at = record.get("expires_at")
    if expires_at and expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)
    if expires_at and datetime.now(timezone.utc) >= expires_at:
        refresh_tokens_collection.delete_one({"token_hash": refresh_hash})
        raise HTTPException(status_code=401, detail="invalid or expired refresh token")
    username = record["username"]
    # Rotation: purana refresh used list mein gaya aur asal
    # collection se delete hua, phir naye token issue hue.
    # Tartib ye hai ke beech mein crash ho to bhi purana token
    # dobara nahi chal sakta.
    used_refresh_tokens_collection.insert_one({
        "token_hash": refresh_hash,
        "username": username,
        "created_at": datetime.now(timezone.utc),
        "expires_at": datetime.now(timezone.utc) + timedelta(days=REFRESH_TOKEN_TTL_DAYS),
    })
    refresh_tokens_collection.delete_one({"token_hash": refresh_hash})
    issue_access_and_refresh(response, username)
    return {"message": "refreshed", "username": username}


# Chapter 9 ke models. Chapter 10 ke baad username body se nahi,
# token se aata hai — body wala username ab ignore hota hai
# (purana frontend bhej de to bhi koi farq nahi parta).
class PostCreate(BaseModel):
    # Username field gaya: pehchan cookie se hai, body se nahi.
    # Purana frontend bhej de to extra field ignore ho jata hai.
    content: str


class LikeRequest(BaseModel):
    pass


class CommentRequest(BaseModel):
    text: str


def post_to_dict(post):
    # likes_count alag counter nahi hai, liked_by ki length hai.
    # Alag counter bug se list se alag ho sakta hai (drift),
    # length hamesha sach hai.
    return {
        "id": str(post["_id"]),
        "username": post["username"],
        "content": post["content"],
        "created_at": post["created_at"].isoformat() if post.get("created_at") else None,
        "likes_count": len(post.get("liked_by", [])),
        "liked_by": post.get("liked_by", []),
        "comments": post.get("comments", []),
        "views": post.get("views", 0),
        # Chapter 13: feed/view isay bharte hain, baaki jawabon
        # mein null hai (wahan Redis bulana fazool kharcha hai).
        "unique_views": None,
    }


def get_post_or_404(post_id):
    # Ghalat shakal ki id bhi 404 hai, 500 nahi. User ki ghalti
    # par server ka crash wala jawab kabhi mat do.
    try:
        object_id = ObjectId(post_id)
    except Exception:
        raise HTTPException(status_code=404, detail="post not found")
    # Chapter 22: existence check PRIMARY se. Taaza bani post
    # par foran like/comment aaye to secondary par wo abhi
    # maujood na ho sakti hai aur jhoota 404 milta hai.
    post = posts_collection.with_options(
        read_preference=ReadPreference.PRIMARY
    ).find_one({"_id": object_id})
    if not post:
        raise HTTPException(status_code=404, detail="post not found")
    return post


@app.post("/api/v1/posts", status_code=201)
def create_post(data: PostCreate, social_lab_session: str = Cookie(None), csrf_token: str = Cookie(None), x_csrf_token: str = Header(None)):
    # Chapter 10: username ab token se aata hai, body se nahi.
    # Body mein koi "hacker" likh de to bhi post token walay
    # user ke naam se bane gi. Server apni maloomat par bharosa
    # karta hai, request ke daaway par nahi.
    username = get_username_from_cookie(social_lab_session)
    validate_csrf(csrf_token, x_csrf_token)
    if not data.content.strip():
        raise HTTPException(status_code=400, detail="content is required")
    result = posts_collection.insert_one({
        "username": username,
        "content": data.content.strip(),
        "created_at": datetime.now(timezone.utc),
        "liked_by": [],
        "comments": [],
        "views": 0,
    })
    POST_TOTAL.inc()
    # Chapter 22: read-after-write PRIMARY se. Yehi wo jagah
    # hai jahan stale read ne 500 diya tha: insert primary
    # par hua, re-read secondary se gayi, post wahan abhi
    # nahi thi, post None aaya aur post_to_dict crash ho gaya.
    post = posts_collection.with_options(
        read_preference=ReadPreference.PRIMARY
    ).find_one({"_id": result.inserted_id})
    # Chapter 18: nayi post aayi, purani feed cache saaf.
    # Invalidation write ke BAAD aur sirf kamyabi par hai:
    # nakam write par cache saaf karna fazool hai, dikhane ko
    # kuch naya hai hi nahi.
    invalidate_feed_cache()
    return post_to_dict(post)


def feed_cache_key(limit, cursor):
    # Har page ki apni key: limit + cursor. Page 1 aur page 2
    # alag entries hain, Load More walay pages alag cache hote
    # hain. Pehli page ki key "first" par khatam hoti hai,
    # khaali cursor par nahi.
    return "feed:page:" + str(limit) + ":" + (cursor if cursor else "first")


def invalidate_feed_cache():
    # Write ke baad saari feed pages saaf. Chapter 19 mein
    # pattern feed:* ho gaya hai taake followed-feed keys
    # (feed:following:...) bhi saaf hon. uv:post:* keys is se
    # mutasir nahi hotin, un ka prefix alag hai.
    # Pages kam hain is
    # liye scan kar ke delete karna sasta aur simple hai.
    # Pages lakhon ho jayen to generational key (key mein
    # version number) behtar ho gi, abhi wo complexity
    # zaroorat se zyada hai.
    # Fail-open: Redis band ho to invalidation chup chaap
    # choot jati hai, write phir bhi kamyab rehti hai aur TTL
    # purana jawab khud khatam kar de ga.
    if redis_client is None:
        return
    try:
        for key in redis_client.scan_iter("feed:*"):
            redis_client.delete(key)
    except Exception:
        pass


def make_cursor(post):
    # Cursor = created_at + id. Sirf time kaafi nahi: do posts
    # ka time aik ho sakta hai, tab time akela ye nahi bata
    # sakta agli post kaun si hai. Time + id mil kar marker
    # unique banta hai aur order pakka (deterministic) hota hai.
    return post["created_at"].isoformat() + "_" + str(post["_id"])


def parse_cursor(cursor):
    created_str, post_id = cursor.rsplit("_", 1)
    created_at = datetime.fromisoformat(created_str)
    if created_at.tzinfo is not None:
        # MongoDB mein created_at naive UTC hai (Chapter 9 se).
        # Cursor mein timezone aa jaye to pehle UTC mein badlo,
        # phir naive karo, warna muqabla ghalat ho ga.
        created_at = created_at.astimezone(timezone.utc).replace(tzinfo=None)
    return created_at, ObjectId(post_id)


@app.get("/api/v1/feed")
def get_feed(response: Response, limit: int = 20, cursor: str = None):
    # Chapter 17: jawab ki shakal badal gayi hai. Pehle bare
    # list thi, ab {"posts": [...], "next_cursor": ...} hai.
    # Ye breaking change hai, saaf keh rahe hain: frontend isi
    # patch mein saath update hua hai, is liye kuch tootta
    # nahi. Flag off ho to purani list wali shakal wapas aa
    # jati hai aur frontend usay bhi samajhta hai.
    start_time = time.time()
    if not CURSOR_PAGINATION_ENABLED:
        posts = posts_collection.find().sort("created_at", -1).limit(20)
        result = [post_to_dict(post) for post in posts]
        for item in result:
            item["unique_views"] = get_unique_views(item["id"])
        FEED_REQUEST_TOTAL.inc()
        FEED_DURATION.observe(time.time() - start_time)
        # BYPASS: pagination flag off hai, purana rasta chal
        # raha hai, cache beech mein hai hi nahi. X-Cache
        # header naapne ka auzaar hai: bahar se pata chalta
        # hai MongoDB chhua ya nahi, sirf timing par bharosa
        # nahi karna parta.
        response.headers["X-Cache"] = "BYPASS"
        return result
    # Limit bandhi hui hai 1 se 100 tak: client aik call mein
    # lakhon posts nahi maang sakta. Default 20 hi hai.
    limit = max(1, min(limit, 100))
    cache_key = feed_cache_key(limit, cursor)
    if FEED_CACHE_ENABLED and redis_client is not None:
        try:
            cached = redis_client.get(cache_key)
        except Exception:
            cached = None  # fail-open: Redis ki ghalti feed nahi rokti
        if cached is not None:
            # HIT: MongoDB bhi nahi, 20 PFCOUNT bhi nahi.
            # Yehi poori bachat hai.
            response.headers["X-Cache"] = "HIT"
            FEED_REQUEST_TOTAL.inc()
            FEED_DURATION.observe(time.time() - start_time)
            return json.loads(cached)
    query = {}
    if cursor:
        try:
            cursor_time, cursor_id = parse_cursor(cursor)
        except Exception:
            # Ghalat cursor user ki ghalti hai, 400 hai, 500 nahi.
            # Cursor badal kar koi private data nahi milta, feed
            # public hai. Private feed ho to cursor sign karna
            # pare ga, ye hadd README mein likhi hai.
            raise HTTPException(status_code=400, detail="invalid cursor")
        # Yehi seek hai: cursor se purani posts, aur time barabar
        # ho to id mein chhoti. Kuch skip nahi hota, kuch repeat
        # nahi hota, time ke tie par bhi nahi.
        query = {"$or": [
            {"created_at": {"$lt": cursor_time}},
            {"created_at": cursor_time, "_id": {"$lt": cursor_id}},
        ]}
    # Sort do fields ka hai: created_at desc, phir _id desc
    # tie-breaker. Purana sort sirf created_at tha, tie par
    # order tay nahi tha.
    # limit + 1 maangte hain: extra post "aik aur page hai" ka
    # signal hai. Extra mili to next_cursor aakhri post ka
    # cursor hai, na mili to null aur frontend Load More
    # chhupa deta hai.
    docs = list(
        posts_collection.find(query)
        .sort([("created_at", -1), ("_id", -1)])
        .limit(limit + 1)
    )
    has_more = len(docs) > limit
    docs = docs[:limit]
    result = [post_to_dict(post) for post in docs]
    # Har post ka PFCOUNT alag call hai: 20 posts = 20 chhoti
    # Redis calls. Redis RAM mein hai is liye ye sasta hai,
    # lekin ye N+1 ki shakal hai — posts barhen to pipeline
    # se aik hi round-trip mein maango (aage ka chapter).
    for item in result:
        item["unique_views"] = get_unique_views(item["id"])
    next_cursor = make_cursor(docs[-1]) if has_more and docs else None
    # Poora jawab cache hota hai, unique_views ke snapshot
    # samait. Is liye unique views bhi TTL tak peeche reh
    # sakte hain, views wali hi trade-off hai.
    payload = {"posts": result, "next_cursor": next_cursor}
    if FEED_CACHE_ENABLED and redis_client is not None:
        try:
            redis_client.setex(cache_key, FEED_CACHE_TTL_SECONDS, json.dumps(payload))
        except Exception:
            pass  # fail-open: cache na likha jaye to jawab phir bhi jata hai
    # MISS flag off par bhi aata hai: cache band hai to har
    # request MongoDB tak gayi, yehi sach header batata hai.
    response.headers["X-Cache"] = "MISS"
    FEED_REQUEST_TOTAL.inc()
    FEED_DURATION.observe(time.time() - start_time)
    return payload


@app.post("/api/v1/posts/{post_id}/like")
def like_post(post_id: str, data: LikeRequest, social_lab_session: str = Cookie(None), csrf_token: str = Cookie(None), x_csrf_token: str = Header(None)):
    username = get_username_from_cookie(social_lab_session)
    validate_csrf(csrf_token, x_csrf_token)
    post = get_post_or_404(post_id)
    if KAFKA_LIKES_ENABLED:
        # Chapter 24: write ki jagah event. send().get()
        # broker ke ack ka intezaar karta hai taake event
        # gum ho to pata chale (fire-and-forget mein broker
        # band ho to event chup chaap gum sakta hai).
        # Jawab mein post waisa hi hai jaisa like se pehle
        # tha — count consumer ke lagane ke baad barhe ga.
        get_kafka_producer().send(
            KAFKA_LIKES_TOPIC,
            {"post_id": str(post["_id"]), "username": username},
        ).get(timeout=10)
        return post_to_dict(post)
    # $addToSet atomic hai: username pehle se list mein ho to
    # kuch nahi hota, na ho to jud jata hai — aik hi operation
    # mein. Pehle parho, phir likho (check-then-push) race hai:
    # do parallel like dono "nahi hai" parh kar dono push kar
    # sakte hain aur count 2 ho jaye ga. Chapter 7 mein rate
    # limit par yehi race dekha tha. Database ka atomic operator
    # istemal karo, apna check mat banao.
    posts_collection.update_one(
        {"_id": post["_id"]}, {"$addToSet": {"liked_by": username}}
    )
    # Chapter 22: write ke baad ki re-read PRIMARY se,
    # warna jawab mein purana count/comment/views aaye ga
    # (stale read) ya post hi na mile.
    post = posts_collection.with_options(
        read_preference=ReadPreference.PRIMARY
    ).find_one({"_id": post["_id"]})
    invalidate_feed_cache()  # like count purana na dikhe
    return post_to_dict(post)


@app.post("/api/v1/posts/{post_id}/comment")
def comment_post(post_id: str, data: CommentRequest, social_lab_session: str = Cookie(None), csrf_token: str = Cookie(None), x_csrf_token: str = Header(None)):
    username = get_username_from_cookie(social_lab_session)
    validate_csrf(csrf_token, x_csrf_token)
    if not data.text.strip():
        raise HTTPException(status_code=400, detail="comment text is required")
    post = get_post_or_404(post_id)
    # Comment post document ke andar hi hai, alag collection
    # nahi. Simple version mein ye theek hai: feed ke saath
    # comments muft mil jate hain, join nahi karna parta.
    # Lekin comments lakhon ho jayen to document phool jaye ga
    # (MongoDB ki 16MB document limit) — tab alag collection
    # chahiye ho gi. Pehle masla, phir auzaar.
    comment = {
        "username": username,
        "text": data.text.strip(),
        "created_at": datetime.now(timezone.utc).isoformat(),
    }
    posts_collection.update_one(
        {"_id": post["_id"]}, {"$push": {"comments": comment}}
    )
    # Chapter 22: write ke baad ki re-read PRIMARY se,
    # warna jawab mein purana count/comment/views aaye ga
    # (stale read) ya post hi na mile.
    post = posts_collection.with_options(
        read_preference=ReadPreference.PRIMARY
    ).find_one({"_id": post["_id"]})
    invalidate_feed_cache()  # naya comment purani cache mein chhupa na rahe
    return post_to_dict(post)


@app.post("/api/v1/posts/{post_id}/view")
def view_post(post_id: str, social_lab_session: str = Cookie(None), csrf_token: str = Cookie(None), x_csrf_token: str = Header(None)):
    # Chapter 13: view ab public nahi hai. Unique ginna hai to
    # pehchan chahiye, pehchan cookie se hai, aur Chapter 12 ka
    # qaaida hai ke authenticated POST par CSRF header lazmi
    # hai. Chapter 12 ki exemption yahin khatam hui — jis din
    # view public nahi raha, usi din check lag gaya.
    username = get_username_from_cookie(social_lab_session)
    validate_csrf(csrf_token, x_csrf_token)
    post = get_post_or_404(post_id)
    # Do writes, tartib jaan boojh kar: pehle MongoDB $inc
    # (total, asal sach), phir Redis PFADD (unique sketch).
    # PFADD akela hota to total freeze ho jata, kyunke Redis
    # MongoDB ko kuch nahi batata. Redis gir jaye to bhi total
    # likha ja chuka ho ga.
    posts_collection.update_one({"_id": post["_id"]}, {"$inc": {"views": 1}})
    track_unique_view(post_id, username)
    # Chapter 22: write ke baad ki re-read PRIMARY se,
    # warna jawab mein purana count/comment/views aaye ga
    # (stale read) ya post hi na mile.
    post = posts_collection.with_options(
        read_preference=ReadPreference.PRIMARY
    ).find_one({"_id": post["_id"]})
    result = post_to_dict(post)
    result["unique_views"] = get_unique_views(post_id)
    return result


@app.delete("/api/v1/posts/{post_id}")
def delete_post(post_id: str, social_lab_session: str = Cookie(None), csrf_token: str = Cookie(None), x_csrf_token: str = Header(None)):
    # Chapter 16: delete pehli dafa aaya hai, aur yehi wo jagah
    # hai jahan IDOR ghusta hai. Teen check, tartib ke saath:
    #   1. authentication — login hai? (401)
    #   2. CSRF — request apni page se hai? (403)
    #   3. authorization — ye post tumhari hai? (403)
    # Teesra check na ho to koi bhi logged-in user kisi ki bhi
    # post ka id daal kar delete kar de ga. ID chhupana hifazat
    # nahi hai, feed mein sab ke id dikhte hain.
    # Tartib note: pehle existence (404), phir ownership (403).
    # Is se pata chalta hai post hai ya nahi — yahan posts
    # public hain is liye theek hai. Private cheez ho to dono
    # par 404 do, warna existence leak ho jati hai.
    username = get_username_from_cookie(social_lab_session)
    validate_csrf(csrf_token, x_csrf_token)
    post = get_post_or_404(post_id)
    if OWNER_CHECK_ENABLED and post["username"] != username:
        raise HTTPException(status_code=403, detail="not your post")
    posts_collection.delete_one({"_id": post["_id"]})
    # Chapter 13 ka sketch bhi saaf: post gayi to us ki unique
    # views wali key bhi gayi, warna Redis mein anaath keys
    # jama hoti rahen gi. Fail-open: Redis band ho to delete
    # phir bhi kamyab, key baad mein saaf ho jaye gi.
    if redis_client is not None:
        try:
            redis_client.delete("uv:post:" + post_id)
        except Exception:
            pass
    invalidate_feed_cache()  # deleted post cache se zinda na dikhe
    return {"message": "post deleted", "id": post_id}


# Chapter 19 endpoints. Har authenticated POST par wahi
# tartib hai jo Chapter 12/16 se chali aa rahi hai: pehle
# authentication (cookie), phir CSRF header. Follower hamesha
# token wala user hai, body se kabhi nahi — Chapter 10 ka
# qaaida yahan bhi hai, warna koi doosray ke naam se follow
# kar sakta tha.
def get_following(username):
    return [
        doc["following"]
        for doc in follows_collection.find({"follower": username})
    ]


def follow_target_or_error(username, current):
    if username == current:
        raise HTTPException(status_code=400, detail="cannot follow yourself")
    if users_collection.find_one({"username": username}) is None:
        raise HTTPException(status_code=404, detail="user not found")


@app.post("/api/v1/users/{username}/follow")
def follow_user(username: str, social_lab_session: str = Cookie(None), csrf_token: str = Cookie(None), x_csrf_token: str = Header(None)):
    if not FOLLOW_ENABLED:
        raise HTTPException(status_code=404, detail="follows disabled")
    current = get_username_from_cookie(social_lab_session)
    validate_csrf(csrf_token, x_csrf_token)
    follow_target_or_error(username, current)
    # Upsert idempotent hai: dobara follow karne par wahi
    # jawab, duplicate row nahi. $setOnInsert sirf pehli
    # dafa created_at likhta hai. Unique index peeche khara
    # hai, race ho bhi jaye to duplicate nahi bane ga.
    follows_collection.update_one(
        {"follower": current, "following": username},
        {"$setOnInsert": {"created_at": datetime.now(timezone.utc)}},
        upsert=True,
    )
    # Following badli to followed feed ki cache purani ho
    # gayi. Invalidation na ho to khaali feed TTL tak HIT
    # milti rahe gi aur naye followed ki posts nazar nahi
    # aayen gi.
    invalidate_feed_cache()
    return {"following": username, "status": "following"}


@app.post("/api/v1/users/{username}/unfollow")
def unfollow_user(username: str, social_lab_session: str = Cookie(None), csrf_token: str = Cookie(None), x_csrf_token: str = Header(None)):
    if not FOLLOW_ENABLED:
        raise HTTPException(status_code=404, detail="follows disabled")
    current = get_username_from_cookie(social_lab_session)
    validate_csrf(csrf_token, x_csrf_token)
    follow_target_or_error(username, current)
    follows_collection.delete_one(
        {"follower": current, "following": username}
    )
    invalidate_feed_cache()
    return {"following": username, "status": "not_following"}


@app.get("/api/v1/following")
def list_following(social_lab_session: str = Cookie(None)):
    if not FOLLOW_ENABLED:
        raise HTTPException(status_code=404, detail="follows disabled")
    # Is endpoint mein koi user parameter nahi hai: username
    # sirf cookie se aata hai, is liye koi doosray ki
    # following list nahi dekh sakta. Parameter hai hi nahi
    # to IDOR ki jagah hi nahi hai (Chapter 16).
    current = get_username_from_cookie(social_lab_session)
    return {"following": get_following(current)}


@app.get("/api/v1/feed/following")
def get_following_feed(response: Response, limit: int = 20, cursor: str = None, social_lab_session: str = Cookie(None)):
    # Followed-only feed: wahi cursor (Chapter 17), wahi
    # cache pattern (Chapter 18), aik extra filter:
    # username IN following. Ye pull fan-out hai, query read
    # ke waqt chalti hai.
    if not FOLLOW_ENABLED:
        raise HTTPException(status_code=404, detail="follows disabled")
    current = get_username_from_cookie(social_lab_session)
    start_time = time.time()
    limit = max(1, min(limit, 100))
    following = get_following(current)
    # Cache key mein username lazmi hai: har user ki followed
    # feed alag hai. Key mein username na ho to aik user ki
    # feed doosray ko mil jaye gi, ye privacy bug ho ga,
    # sirf ghalat data nahi.
    cache_key = (
        "feed:following:" + current + ":" + str(limit) + ":"
        + (cursor if cursor else "first")
    )
    if FEED_CACHE_ENABLED and redis_client is not None:
        try:
            cached = redis_client.get(cache_key)
        except Exception:
            cached = None
        if cached is not None:
            response.headers["X-Cache"] = "HIT"
            FEED_REQUEST_TOTAL.inc()
            FEED_DURATION.observe(time.time() - start_time)
            return json.loads(cached)
    query = {"username": {"$in": following}}
    if cursor:
        try:
            cursor_time, cursor_id = parse_cursor(cursor)
        except Exception:
            raise HTTPException(status_code=400, detail="invalid cursor")
        query = {"$and": [query, {"$or": [
            {"created_at": {"$lt": cursor_time}},
            {"created_at": cursor_time, "_id": {"$lt": cursor_id}},
        ]}]}
    # Note: username par index nahi hai, sirf created_at par
    # hai. Ye query poori collection chhaan sakti hai. Aaj
    # naap kar chhoren ge, fix indexing chapter mein ho ga —
    # pehle masla naapo, phir auzaar lagao.
    docs = list(
        posts_collection.find(query)
        .sort([("created_at", -1), ("_id", -1)])
        .limit(limit + 1)
    )
    has_more = len(docs) > limit
    docs = docs[:limit]
    result = [post_to_dict(post) for post in docs]
    for item in result:
        item["unique_views"] = get_unique_views(item["id"])
    next_cursor = make_cursor(docs[-1]) if has_more and docs else None
    payload = {"posts": result, "next_cursor": next_cursor}
    if FEED_CACHE_ENABLED and redis_client is not None:
        try:
            redis_client.setex(cache_key, FEED_CACHE_TTL_SECONDS, json.dumps(payload))
        except Exception:
            pass
    response.headers["X-Cache"] = "MISS"
    FEED_REQUEST_TOTAL.inc()
    FEED_DURATION.observe(time.time() - start_time)
    return payload
