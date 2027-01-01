"""Local browser sessions and one-time desktop pairing, backed by PostgreSQL."""
import hashlib
import secrets
from uuid import uuid4, UUID
from urllib.parse import quote
from fastapi import APIRouter, Request, Response, HTTPException
from fastapi.responses import JSONResponse, RedirectResponse
from starlette.concurrency import run_in_threadpool
from pydantic import Field, SecretStr
from ai.memory import store
from shared.strategy import Contract

router=APIRouter(prefix="/api/account")
COOKIE="zentrix_session"
LOCAL={"localhost","127.0.0.1","::1","testserver"}


def install():
    store.install()
    with store.db() as db:
        db.execute("""
        CREATE TABLE IF NOT EXISTS z_users(
          id uuid PRIMARY KEY, username text UNIQUE NOT NULL, salt bytea NOT NULL,
          password_hash bytea NOT NULL, created timestamptz DEFAULT now());
        CREATE TABLE IF NOT EXISTS z_sessions(
          digest text PRIMARY KEY, owner_id uuid REFERENCES z_users ON DELETE CASCADE,
          expires timestamptz NOT NULL);
        CREATE TABLE IF NOT EXISTS z_devices(
          id uuid PRIMARY KEY, digest text UNIQUE NOT NULL, code_hash text UNIQUE,
          owner_id uuid REFERENCES z_users ON DELETE CASCADE,
          expires timestamptz NOT NULL, paired timestamptz);
        ALTER TABLE z_devices ADD COLUMN IF NOT EXISTS client text NOT NULL DEFAULT 'claude';
        """)


def identify(token):
    if not token or len(token)>100:
        return None
    with store.db() as db:
        return db.execute("""SELECT u.id::text,u.username FROM z_sessions s JOIN z_users u
          ON s.owner_id=u.id WHERE s.digest=%s AND expires>now()""",(store.digest(token),)).fetchone()


async def guard(req,call_next):
    path=req.url.path
    if not (path.startswith("/api/") or path=="/strategy.html"):
        return await call_next(req)
    if req.url.hostname not in LOCAL or req.client.host not in LOCAL|{"testclient"}:
        return JSONResponse({"detail":"Local access only"},403)
    if req.method not in ("GET","HEAD") and (
        req.headers.get("origin",str(req.base_url).rstrip("/"))!=str(req.base_url).rstrip("/")
        or req.headers.get("sec-fetch-site")=="cross-site"
        or req.headers.get("content-type","").split(";")[0]!="application/json"):
        return JSONResponse({"detail":"Use the signed-in Zentrix site."},403)
    if path not in ("/api/days","/api/account/login","/api/account/register"):
        try:
            user=await run_in_threadpool(identify,req.cookies.get(COOKIE))
        except Exception:
            return JSONResponse({"detail":"PostgreSQL unavailable"},503)
        if not user:
            if path=="/strategy.html":
                return RedirectResponse("/account.html?next="+quote(path+("?"+req.url.query if req.url.query else ""),safe=""))
            return JSONResponse({"detail":"Sign in to Zentrix."},401)
        if req.headers.get("x-zentrix-owner",user[0])!=user[0]:
            return JSONResponse({"detail":"Account changed. Reload the workspace."},403)
        req.state.user=user
    response=await call_next(req)
    response.headers["Cache-Control"]="no-store"
    return response


class Credentials(Contract):
    username: str = Field(pattern=r"^[a-zA-Z0-9_.-]{3,40}$")
    password: SecretStr = Field(min_length=12,max_length=128)
    legacy: SecretStr | None = None


def derive(password,salt):
    return hashlib.scrypt(password.get_secret_value().encode(),salt=salt,n=2**15,r=8,p=3,maxmem=64*1024*1024)


@router.post("/register")
@router.post("/login")
def enter(data:Credentials,request:Request,response:Response):
    name=data.username.lower()
    try:
        store.limit(request.client.host,"signin",20)
        store.limit(name,"account-attempt",8)
    except ValueError:
        raise HTTPException(429,"Try again in one minute.")
    with store.db() as db:
        if request.url.path.endswith("/register"):
            owner=str(uuid4())
            if data.legacy:
                row=db.execute("SELECT owner_id::text FROM z_keys WHERE digest=%s AND scope='write' FOR UPDATE",
                    (store.digest(data.legacy.get_secret_value()),)).fetchone()
                if not row:
                    raise HTTPException(409,"Previous workspace unavailable. Uncheck import to create a new account.")
                owner=row[0]
            salt=secrets.token_bytes(16)
            if not db.execute("INSERT INTO z_users(id,username,salt,password_hash) VALUES (%s,%s,%s,%s) ON CONFLICT DO NOTHING RETURNING id",
                              (owner,name,salt,derive(data.password,salt))).fetchone():
                raise HTTPException(409,"Username or workspace already registered.")
            if data.legacy:
                db.execute("DELETE FROM z_keys WHERE owner_id=%s",(owner,))
        else:
            row=db.execute("SELECT id::text,salt,password_hash FROM z_users WHERE username=%s",(name,)).fetchone()
            calculated=derive(data.password,row[1] if row else bytes(16))
            if not row or not secrets.compare_digest(calculated,row[2]):
                raise HTTPException(401,"Incorrect username or password.")
            owner=row[0]
        token=secrets.token_urlsafe(32)
        db.execute("DELETE FROM z_sessions WHERE expires<=now() OR digest=%s",(store.digest(request.cookies.get(COOKIE,"")),))
        db.execute("INSERT INTO z_sessions VALUES (%s,%s,now()+interval '12 hours')",(store.digest(token),owner))
    response.set_cookie(COOKIE,token,httponly=True,samesite="strict",secure=request.url.scheme=="https",max_age=43200)
    return dict(username=name,id=owner)


@router.post("/logout")
def logout(request:Request,response:Response):
    with store.db() as db:
        db.execute("DELETE FROM z_sessions WHERE digest=%s",(store.digest(request.cookies[COOKIE]),))
    response.delete_cookie(COOKIE)
    return dict(ok=True)


@router.get("/me")
def me(request:Request):
    owner,name=request.state.user
    with store.db() as db:
        devices=db.execute("SELECT id::text,paired,expires,client FROM z_devices WHERE owner_id=%s AND expires>now() ORDER BY paired DESC",(owner,)).fetchall()
    return dict(id=owner,username=name,devices=[dict(id=i,paired=p,expires=e,client=c) for i,p,e,c in devices])


def begin_pair(secret,client="claude"):
    code=secrets.token_hex(5).upper()
    with store.db() as db:
        db.execute("DELETE FROM z_devices WHERE expires<=now() OR (digest=%s AND owner_id IS NULL)",(store.digest(secret),))
        db.execute("""INSERT INTO z_devices(id,digest,code_hash,client,expires) VALUES (%s,%s,%s,%s,now()+interval '5 minutes')""",
            (uuid4(),store.digest(secret),store.digest(code),client))
    return code


def device_user(secret):
    with store.db() as db:
        row=db.execute("SELECT owner_id::text FROM z_devices WHERE digest=%s AND owner_id IS NOT NULL AND expires>now()",(store.digest(secret),)).fetchone()
    if not row:
        raise ValueError("Call connect_zentrix, then approve its code in the signed-in Zentrix account.")
    return row[0]


class Pair(Contract):
    code:str=Field(pattern=r"^[A-Fa-f0-9]{10}$")


@router.post("/pair")
def pair(request:Request,data:Pair):
    owner=request.state.user[0]
    try:
        store.limit(owner,"pair",6)
    except ValueError:
        raise HTTPException(429,"Try again in one minute.")
    with store.db() as db:
        ok=db.execute("""UPDATE z_devices SET owner_id=%s,code_hash=NULL,paired=now(),expires=now()+interval '30 days'
           WHERE code_hash=%s AND expires>now() AND owner_id IS NULL RETURNING id""",(owner,store.digest(data.code.upper()))).fetchone()
    if not ok:
        raise HTTPException(400,"Invalid or expired code.")
    return dict(ok=True)


@router.post("/revoke/{device}")
def revoke(request:Request,device:UUID):
    with store.db() as db:
        db.execute("DELETE FROM z_devices WHERE owner_id=%s AND id=%s",(request.state.user[0],device))
    return dict(ok=True)
