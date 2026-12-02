import hashlib
import hmac
import json
import os
import re
import secrets
import string
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from typing import Any, AsyncIterator, Dict, List, Optional

import flet.fastapi as flet_fastapi
from fastapi import APIRouter, Depends, FastAPI, Header, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from supabase import Client, create_client

from qdot_launcherapp import main as flet_main

# ==============================================================================
# QDOT LAUNCHER v3.0 - AAA CONSOLE EDITION (UNIFIED RENDER API + WEB HOST)
# QDot Games | Internal Division: QDot Studuo | contact.qdotgames@gmail.com
# ==============================================================================

SUPABASE_URL = os.environ.get("SUPABASE_URL", "").strip()
SUPABASE_KEY = os.environ.get("SUPABASE_KEY", "").strip()
OPERATOR_KEY = os.environ.get("OPERATOR_KEY", "").strip()

if not SUPABASE_URL or not SUPABASE_KEY:
    raise RuntimeError("Missing SUPABASE_URL or SUPABASE_KEY in environment variables.")

supabase: Client = create_client(SUPABASE_URL, SUPABASE_KEY)


@asynccontextmanager
async def lifespan(app_instance: FastAPI) -> AsyncIterator[None]:
    if hasattr(flet_fastapi, "app_manager"):
        await flet_fastapi.app_manager.start()
    try:
        yield
    finally:
        if hasattr(flet_fastapi, "app_manager"):
            await flet_fastapi.app_manager.shutdown()


app = FastAPI(title="QDot Launcher v3.0 Cloud API", version="3.0.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    return JSONResponse(
        status_code=500,
        content={"detail": f"{type(exc).__name__}: {str(exc)}"},
    )


api_router = APIRouter()


# ------------------------------------------------------------------------------
# SECURITY & HELPER UTILITIES
# ------------------------------------------------------------------------------
def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def utc_today_str() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d")


def hash_password(password: str, salt: Optional[str] = None) -> str:
    if not salt:
        salt = secrets.token_hex(16)
    digest = hashlib.sha256(f"{salt}:{password}".encode("utf-8")).hexdigest()
    return f"{salt}${digest}"


def verify_password(password: str, stored_hash: str) -> bool:
    if not stored_hash or "$" not in stored_hash:
        return False
    salt, expected = stored_hash.split("$", 1)
    actual = hashlib.sha256(f"{salt}:{password}".encode("utf-8")).hexdigest()
    return hmac.compare_digest(actual, expected)


def generate_friend_id() -> str:
    alphabet = string.ascii_uppercase + string.digits
    for _ in range(25):
        candidate = "QD-" + "".join(secrets.choice(alphabet) for _ in range(4))
        existing = (
            supabase.table("players")
            .select("friend_id")
            .eq("friend_id", candidate)
            .execute()
        )
        if not existing.data:
            return candidate
    raise HTTPException(status_code=500, detail="Unable to allocate unique Friend ID.")


def generate_secret_code() -> str:
    alphabet = string.ascii_uppercase + string.digits
    groups = ["".join(secrets.choice(alphabet) for _ in range(4)) for _ in range(4)]
    return "-".join(groups)


def strip_non_text(text: str) -> str:
    cleaned = re.sub(r"[^\x20-\x7E]", "", text or "")
    return cleaned.strip()


def normalize_dm_channel(id_a: str, id_b: str) -> str:
    pair = sorted([id_a.strip().upper(), id_b.strip().upper()])
    return f"dm_{pair[0]}_{pair[1]}"


def compute_rank(xp: int) -> str:
    if xp >= 5000:
        return "Legend"
    if xp >= 2000:
        return "Syndicate"
    if xp >= 500:
        return "Agent"
    return "Rookie"


def require_operator(x_operator_key: Optional[str] = Header(default=None)) -> str:
    if not OPERATOR_KEY:
        raise HTTPException(status_code=503, detail="Operator authentication is not configured.")
    if not x_operator_key or not hmac.compare_digest(x_operator_key, OPERATOR_KEY):
        raise HTTPException(status_code=403, detail="Forbidden: Invalid Operator Key.")
    return x_operator_key


def get_system_config_value(key: str, default: Any) -> Any:
    res = supabase.table("system_config").select("value").eq("key", key).limit(1).execute()
    if res.data and res.data[0].get("value") is not None:
        return res.data[0]["value"]
    return default


def set_system_config_value(key: str, value: Any) -> None:
    supabase.table("system_config").upsert(
        {"key": key, "value": value, "updated_at": utc_now_iso()},
        on_conflict="key",
    ).execute()


# ------------------------------------------------------------------------------
# PYDANTIC SCHEMAS
# ------------------------------------------------------------------------------
class SignupRequest(BaseModel):
    username: str = Field(min_length=3, max_length=32)
    password: str = Field(min_length=6, max_length=128)


class LoginRequest(BaseModel):
    username: str = Field(min_length=1, max_length=64)
    password: str = Field(min_length=1, max_length=128)


class RecoveryEmailRequest(BaseModel):
    username: str
    recovery_email: str


class RecoverByCodeRequest(BaseModel):
    username: str
    secret_code: str
    new_password: str = Field(min_length=6, max_length=128)


class DailyClaimRequest(BaseModel):
    friend_id: str


class PromoRedeemRequest(BaseModel):
    friend_id: str
    code: str


class PromoCreateRequest(BaseModel):
    code: str
    reward_xp: int = Field(ge=0, default=500)
    reward_cash: float = Field(ge=0.0, default=2500.0)
    max_uses: int = Field(ge=1, default=50)


class FriendRequestPayload(BaseModel):
    requester_friend_id: str
    target_friend_id: str


class FriendRespondPayload(BaseModel):
    friendship_id: Any
    friend_id: str
    action: str


class PresenceUpdatePayload(BaseModel):
    friend_id: str
    status: str
    xp: Optional[int] = None
    net_worth: Optional[float] = None


class ChatSendPayload(BaseModel):
    sender_friend_id: str
    sender_username: str
    channel: str
    message: str = Field(min_length=1, max_length=1000)


class SaveUploadPayload(BaseModel):
    friend_id: str
    game_id: str
    save_data: Dict[str, Any]
    net_worth: Optional[float] = None
    xp_delta: Optional[int] = 0


class FeedbackSubmitPayload(BaseModel):
    sender_friend_id: str
    sender_username: str
    message: str = Field(min_length=3, max_length=2000)


class MaintenancePayload(BaseModel):
    active: bool
    message: str = "QDot Cloud Services are undergoing scheduled maintenance."


class BroadcastPayload(BaseModel):
    active: bool
    message: str = ""
    level: str = "info"


class OtaConfigPayload(BaseModel):
    min_launcher_version: str = "3.0.0"
    games_override: Dict[str, Any] = Field(default_factory=dict)


class PlayerActionPayload(BaseModel):
    friend_id: str
    action: str  # "ban", "unban", "gift"
    xp_amount: int = 0
    cash_amount: float = 0.0


class SnapshotRestorePayload(BaseModel):
    players: List[Dict[str, Any]] = Field(default_factory=list)
    friendships: List[Dict[str, Any]] = Field(default_factory=list)
    messages: List[Dict[str, Any]] = Field(default_factory=list)
    game_saves: List[Dict[str, Any]] = Field(default_factory=list)
    system_config: List[Dict[str, Any]] = Field(default_factory=list)
    promo_codes: List[Dict[str, Any]] = Field(default_factory=list)
    bug_reports: List[Dict[str, Any]] = Field(default_factory=list)


# ------------------------------------------------------------------------------
# HEALTH & REMOTE CONFIG
# ------------------------------------------------------------------------------
@api_router.get("/health")
def health_check() -> Dict[str, Any]:
    return {"status": "online", "service": "qdot-cloud-v3", "timestamp": utc_now_iso()}


@api_router.get("/config/remote")
def get_public_remote_config() -> Dict[str, Any]:
    broadcast = get_system_config_value(
        "broadcast", {"active": False, "message": "", "level": "info"}
    )
    maintenance = get_system_config_value(
        "maintenance",
        {"active": False, "message": "QDot Cloud Services are undergoing scheduled maintenance."},
    )
    ota = get_system_config_value(
        "ota_games", {"min_launcher_version": "3.0.0", "games_override": {}}
    )
    return {
        "broadcast_active": bool(broadcast.get("active", False)),
        "broadcast_message": broadcast.get("message", "") or "",
        "broadcast_level": broadcast.get("level", "info") or "info",
        "maintenance_active": bool(maintenance.get("active", False)),
        "maintenance_message": maintenance.get("message", "") or "",
        "min_launcher_version": ota.get("min_launcher_version", "3.0.0") or "3.0.0",
        "games_override": ota.get("games_override") or {},
    }


# ------------------------------------------------------------------------------
# AUTH & RECOVERY
# ------------------------------------------------------------------------------
@api_router.post("/auth/signup")
def auth_signup(payload: SignupRequest) -> Dict[str, Any]:
    username = strip_non_text(payload.username).lower()
    if not re.match(r"^[a-z0-9_.-]{3,32}$", username):
        raise HTTPException(
            status_code=400,
            detail="Username must be 3-32 characters (letters, numbers, _, ., -).",
        )
    if username == "loyalwq":
        raise HTTPException(status_code=403, detail="Reserved username.")

    existing = supabase.table("players").select("id").eq("username", username).execute()
    if existing.data:
        raise HTTPException(status_code=409, detail="Username already exists.")

    friend_id = generate_friend_id()
    secret_code = generate_secret_code()
    password_hash = hash_password(payload.password)

    new_player = {
        "username": username,
        "password_hash": password_hash,
        "friend_id": friend_id,
        "is_operator": False,
        "secret_code": secret_code,
        "recovery_email": None,
        "net_worth": 10000.0,
        "xp": 100,
        "rank": compute_rank(100),
        "status": "In Hub",
        "is_banned": False,
        "last_daily_claim": None,
        "daily_streak": 0,
        "last_seen": utc_now_iso(),
        "created_at": utc_now_iso(),
    }
    res = supabase.table("players").insert(new_player).execute()
    if not res.data:
        raise HTTPException(status_code=500, detail="Failed to create player account.")

    return {
        "username": username,
        "friend_id": friend_id,
        "secret_code": secret_code,
        "recovery_email": None,
        "xp": 100,
        "rank": compute_rank(100),
        "net_worth": 10000.0,
        "daily_streak": 0,
        "last_daily_claim": None,
        "is_operator": False,
    }


@api_router.post("/auth/login")
def auth_login(payload: LoginRequest) -> Dict[str, Any]:
    username = strip_non_text(payload.username).lower()

    if username == "loyalwq":
        if not OPERATOR_KEY or not hmac.compare_digest(payload.password, OPERATOR_KEY):
            raise HTTPException(status_code=401, detail="Invalid credentials.")

        op_res = supabase.table("players").select("*").eq("username", "loyalwq").execute()
        if op_res.data:
            op_row = op_res.data[0]
            supabase.table("players").update(
                {"status": "In Hub", "last_seen": utc_now_iso(), "is_operator": True}
            ).eq("friend_id", op_row["friend_id"]).execute()
        else:
            friend_id = "QD-OPER"
            existing_fid = (
                supabase.table("players").select("friend_id").eq("friend_id", friend_id).execute()
            )
            if existing_fid.data:
                friend_id = generate_friend_id()
            op_row = {
                "username": "loyalwq",
                "password_hash": hash_password(OPERATOR_KEY),
                "friend_id": friend_id,
                "is_operator": True,
                "secret_code": generate_secret_code(),
                "recovery_email": "contact.qdotgames@gmail.com",
                "net_worth": 1000000.0,
                "xp": 99999,
                "rank": "Legend",
                "status": "In Hub",
                "is_banned": False,
                "last_daily_claim": None,
                "daily_streak": 0,
                "last_seen": utc_now_iso(),
                "created_at": utc_now_iso(),
            }
            supabase.table("players").insert(op_row).execute()

        return {
            "username": "loyalwq",
            "friend_id": op_row["friend_id"],
            "secret_code": op_row.get("secret_code", ""),
            "recovery_email": op_row.get("recovery_email"),
            "xp": op_row.get("xp", 99999),
            "rank": op_row.get("rank", "Legend"),
            "net_worth": op_row.get("net_worth", 1000000.0),
            "daily_streak": op_row.get("daily_streak", 0),
            "last_daily_claim": op_row.get("last_daily_claim"),
            "is_operator": True,
        }

    res = supabase.table("players").select("*").eq("username", username).execute()
    if not res.data:
        raise HTTPException(status_code=401, detail="Invalid username or password.")

    player = res.data[0]
    if player.get("is_banned"):
        raise HTTPException(status_code=403, detail="This account has been suspended by QDot Operations.")

    if not verify_password(payload.password, player.get("password_hash", "")):
        raise HTTPException(status_code=401, detail="Invalid username or password.")

    supabase.table("players").update(
        {"status": "In Hub", "last_seen": utc_now_iso()}
    ).eq("friend_id", player["friend_id"]).execute()

    return {
        "username": player["username"],
        "friend_id": player["friend_id"],
        "secret_code": player.get("secret_code", ""),
        "recovery_email": player.get("recovery_email"),
        "xp": player.get("xp", 0),
        "rank": player.get("rank") or compute_rank(int(player.get("xp", 0))),
        "net_worth": player.get("net_worth", 10000.0),
        "daily_streak": player.get("daily_streak", 0),
        "last_daily_claim": player.get("last_daily_claim"),
        "is_operator": False,
    }


@api_router.post("/auth/set-recovery-email")
def set_recovery_email(payload: RecoveryEmailRequest) -> Dict[str, Any]:
    username = strip_non_text(payload.username).lower()
    email = strip_non_text(payload.recovery_email).lower()
    if not re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", email):
        raise HTTPException(status_code=400, detail="Please enter a valid email address.")

    res = supabase.table("players").select("friend_id").eq("username", username).execute()
    if not res.data:
        raise HTTPException(status_code=404, detail="Account not found.")

    supabase.table("players").update({"recovery_email": email}).eq("username", username).execute()
    return {"status": "saved", "recovery_email": email}


@api_router.post("/auth/recover-code")
def recover_by_secret_code(payload: RecoverByCodeRequest) -> Dict[str, Any]:
    username = strip_non_text(payload.username).lower()
    code = strip_non_text(payload.secret_code).upper()

    res = supabase.table("players").select("*").eq("username", username).execute()
    if not res.data:
        raise HTTPException(status_code=404, detail="Account not found.")

    player = res.data[0]
    stored_code = (player.get("secret_code") or "").upper()
    if not stored_code or not hmac.compare_digest(code, stored_code):
        raise HTTPException(status_code=403, detail="Invalid 16-character Secret Recovery Code.")

    new_hash = hash_password(payload.new_password)
    supabase.table("players").update({"password_hash": new_hash}).eq("username", username).execute()
    return {"status": "password_reset", "message": "Password updated via Secret Recovery Code."}


# ------------------------------------------------------------------------------
# DAILY CHECK-IN STREAK & PROMO CODES
# ------------------------------------------------------------------------------
@api_router.post("/daily/claim")
def claim_daily_reward(payload: DailyClaimRequest) -> Dict[str, Any]:
    fid = payload.friend_id.strip().upper()
    res = supabase.table("players").select("*").eq("friend_id", fid).limit(1).execute()
    if not res.data:
        raise HTTPException(status_code=404, detail="Player not found.")

    player = res.data[0]
    today = utc_today_str()
    last_claim = (player.get("last_daily_claim") or "")[:10]
    if last_claim == today:
        raise HTTPException(status_code=409, detail="Daily check-in already claimed today (UTC).")

    streak = int(player.get("daily_streak") or 0) + 1
    xp_award = 250 + streak * 50
    cash_award = 1000.0 + streak * 250.0

    new_xp = int(player.get("xp") or 0) + xp_award
    new_net_worth = float(player.get("net_worth") or 0.0) + cash_award
    new_rank = compute_rank(new_xp)

    supabase.table("players").update(
        {
            "xp": new_xp,
            "net_worth": new_net_worth,
            "rank": new_rank,
            "daily_streak": streak,
            "last_daily_claim": today,
            "last_seen": utc_now_iso(),
        }
    ).eq("friend_id", fid).execute()

    return {
        "status": "claimed",
        "streak": streak,
        "xp_awarded": xp_award,
        "cash_awarded": cash_award,
        "xp": new_xp,
        "net_worth": new_net_worth,
        "rank": new_rank,
        "last_daily_claim": today,
    }


@api_router.post("/promo/redeem")
def redeem_promo_code(payload: PromoRedeemRequest) -> Dict[str, Any]:
    fid = payload.friend_id.strip().upper()
    code = strip_non_text(payload.code).upper()
    if not code:
        raise HTTPException(status_code=400, detail="Enter a promo code.")

    p_res = supabase.table("promo_codes").select("*").eq("code", code).limit(1).execute()
    if not p_res.data:
        raise HTTPException(status_code=404, detail="Invalid promo code.")

    promo = p_res.data[0]
    claimed_by = list(promo.get("claimed_by") or [])
    used_count = int(promo.get("used_count") or 0)
    max_uses = int(promo.get("max_uses") or 1)

    if fid in claimed_by:
        raise HTTPException(status_code=409, detail="You have already redeemed this code.")
    if used_count >= max_uses:
        raise HTTPException(status_code=410, detail="Promo code has reached maximum redemptions.")

    player_res = supabase.table("players").select("*").eq("friend_id", fid).limit(1).execute()
    if not player_res.data:
        raise HTTPException(status_code=404, detail="Player not found.")

    player = player_res.data[0]
    reward_xp = int(promo.get("reward_xp") or 0)
    reward_cash = float(promo.get("reward_cash") or 0.0)

    new_xp = int(player.get("xp") or 0) + reward_xp
    new_nw = float(player.get("net_worth") or 0.0) + reward_cash
    new_rank = compute_rank(new_xp)

    claimed_by.append(fid)
    supabase.table("promo_codes").update(
        {"used_count": used_count + 1, "claimed_by": claimed_by}
    ).eq("code", code).execute()

    supabase.table("players").update(
        {"xp": new_xp, "net_worth": new_nw, "rank": new_rank}
    ).eq("friend_id", fid).execute()

    return {
        "status": "redeemed",
        "code": code,
        "reward_xp": reward_xp,
        "reward_cash": reward_cash,
        "xp": new_xp,
        "net_worth": new_nw,
        "rank": new_rank,
    }


# ------------------------------------------------------------------------------
# FRIENDS & LIVE PRESENCE
# ------------------------------------------------------------------------------
@api_router.post("/friends/request")
def send_friend_request(payload: FriendRequestPayload) -> Dict[str, Any]:
    req_id = payload.requester_friend_id.strip().upper()
    tgt_id = payload.target_friend_id.strip().upper()
    if req_id == tgt_id:
        raise HTTPException(status_code=400, detail="You cannot add yourself as a friend.")

    target_player = supabase.table("players").select("friend_id,username").eq("friend_id", tgt_id).execute()
    if not target_player.data:
        raise HTTPException(status_code=404, detail=f"Player {tgt_id} not found.")

    existing = (
        supabase.table("friendships")
        .select("*")
        .or_(
            f"and(requester_id.eq.{req_id},addressee_id.eq.{tgt_id}),"
            f"and(requester_id.eq.{tgt_id},addressee_id.eq.{req_id})"
        )
        .execute()
    )
    if existing.data:
        row = existing.data[0]
        if row["status"] == "accepted":
            raise HTTPException(status_code=409, detail="Already friends with this player.")
        if row["status"] == "pending":
            raise HTTPException(status_code=409, detail="Friend request already pending.")

    new_row = {
        "requester_id": req_id,
        "addressee_id": tgt_id,
        "status": "pending",
        "created_at": utc_now_iso(),
    }
    res = supabase.table("friendships").insert(new_row).execute()
    return {"status": "pending", "friendship": res.data[0] if res.data else new_row}


@api_router.post("/friends/respond")
def respond_friend_request(payload: FriendRespondPayload) -> Dict[str, Any]:
    action = payload.action.strip().lower()
    if action not in ("accept", "decline"):
        raise HTTPException(status_code=400, detail="Action must be 'accept' or 'decline'.")

    res = supabase.table("friendships").select("*").eq("id", payload.friendship_id).execute()
    if not res.data:
        raise HTTPException(status_code=404, detail="Friend request not found.")

    row = res.data[0]
    if row["addressee_id"] != payload.friend_id.strip().upper():
        raise HTTPException(status_code=403, detail="Only the recipient can respond to this request.")

    if action == "accept":
        supabase.table("friendships").update({"status": "accepted"}).eq("id", row["id"]).execute()
        return {"status": "accepted"}
    else:
        supabase.table("friendships").delete().eq("id", row["id"]).execute()
        return {"status": "declined"}


@api_router.get("/friends/list")
def list_friends(friend_id: str = Query(...)) -> Dict[str, Any]:
    fid = friend_id.strip().upper()
    rel_res = (
        supabase.table("friendships")
        .select("*")
        .or_(f"requester_id.eq.{fid},addressee_id.eq.{fid}")
        .execute()
    )
    relations = rel_res.data or []
    related_ids = set()
    for r in relations:
        related_ids.add(r["requester_id"])
        related_ids.add(r["addressee_id"])
    related_ids.discard(fid)

    players_map: Dict[str, Dict[str, Any]] = {}
    if related_ids:
        p_res = (
            supabase.table("players")
            .select("friend_id,username,status,xp,rank,net_worth,last_seen")
            .in_("friend_id", list(related_ids))
            .execute()
        )
        for p in p_res.data or []:
            players_map[p["friend_id"]] = p

    friends: List[Dict[str, Any]] = []
    incoming: List[Dict[str, Any]] = []
    outgoing: List[Dict[str, Any]] = []

    for r in relations:
        other_id = r["addressee_id"] if r["requester_id"] == fid else r["requester_id"]
        other = players_map.get(
            other_id,
            {
                "friend_id": other_id,
                "username": other_id,
                "status": "Offline",
                "xp": 0,
                "rank": "Rookie",
                "net_worth": 0.0,
            },
        )
        entry = {
            "friendship_id": r["id"],
            "friend_id": other["friend_id"],
            "username": other["username"],
            "status": other.get("status", "Offline"),
            "xp": other.get("xp", 0),
            "rank": other.get("rank") or compute_rank(int(other.get("xp", 0))),
            "net_worth": other.get("net_worth", 0.0),
        }
        if r["status"] == "accepted":
            friends.append(entry)
        elif r["status"] == "pending":
            if r["addressee_id"] == fid:
                incoming.append(entry)
            else:
                outgoing.append(entry)

    return {"friends": friends, "incoming": incoming, "outgoing": outgoing}


@api_router.post("/presence/update")
def update_presence(payload: PresenceUpdatePayload) -> Dict[str, Any]:
    fid = payload.friend_id.strip().upper()
    update_fields: Dict[str, Any] = {
        "status": strip_non_text(payload.status) or "In Hub",
        "last_seen": utc_now_iso(),
    }
    if payload.xp is not None:
        update_fields["xp"] = payload.xp
        update_fields["rank"] = compute_rank(payload.xp)
    if payload.net_worth is not None:
        update_fields["net_worth"] = payload.net_worth

    supabase.table("players").update(update_fields).eq("friend_id", fid).execute()
    return {"status": "updated"}


# ------------------------------------------------------------------------------
# PURE-TEXT COMMS
# ------------------------------------------------------------------------------
@api_router.post("/chat/send")
def chat_send(payload: ChatSendPayload) -> Dict[str, Any]:
    clean_text = strip_non_text(payload.message)
    if not clean_text:
        raise HTTPException(
            status_code=400,
            detail="Only pure text messages are permitted in QDot Comms.",
        )

    channel = strip_non_text(payload.channel)
    if channel != "global":
        if channel.startswith("dm_"):
            parts = channel.split("_")
            if len(parts) == 3:
                channel = normalize_dm_channel(parts[1], parts[2])
        else:
            channel = normalize_dm_channel(payload.sender_friend_id, channel)

    row = {
        "channel": channel,
        "sender_friend_id": payload.sender_friend_id.strip().upper(),
        "sender_username": strip_non_text(payload.sender_username),
        "message": clean_text,
        "created_at": utc_now_iso(),
    }
    res = supabase.table("messages").insert(row).execute()
    return {"status": "sent", "message": res.data[0] if res.data else row}


@api_router.get("/chat/history")
def chat_history(channel: str = Query("global"), limit: int = Query(50, ge=1, le=200)) -> Dict[str, Any]:
    ch = strip_non_text(channel) or "global"
    if ch.startswith("dm_"):
        parts = ch.split("_")
        if len(parts) == 3:
            ch = normalize_dm_channel(parts[1], parts[2])

    res = (
        supabase.table("messages")
        .select("*")
        .eq("channel", ch)
        .order("created_at", desc=True)
        .limit(limit)
        .execute()
    )
    items = list(reversed(res.data or []))
    return {"channel": ch, "messages": items}


# ------------------------------------------------------------------------------
# CLOUD SAVES (game_saves), LEADERBOARD & BUG REPORTS
# ------------------------------------------------------------------------------
@api_router.post("/saves/upload")
def upload_cloud_save(payload: SaveUploadPayload) -> Dict[str, Any]:
    fid = payload.friend_id.strip().upper()
    gid = strip_non_text(payload.game_id)

    existing = (
        supabase.table("game_saves")
        .select("id")
        .eq("friend_id", fid)
        .eq("game_id", gid)
        .execute()
    )
    record = {
        "friend_id": fid,
        "game_id": gid,
        "save_data": payload.save_data,
        "updated_at": utc_now_iso(),
    }
    if existing.data:
        supabase.table("game_saves").update(record).eq("id", existing.data[0]["id"]).execute()
    else:
        supabase.table("game_saves").insert(record).execute()

    p_res = supabase.table("players").select("xp,net_worth").eq("friend_id", fid).execute()
    if p_res.data:
        cur_xp = int(p_res.data[0].get("xp") or 0)
        new_xp = cur_xp + max(0, int(payload.xp_delta or 0))
        updates: Dict[str, Any] = {
            "xp": new_xp,
            "rank": compute_rank(new_xp),
            "last_seen": utc_now_iso(),
        }
        if payload.net_worth is not None:
            updates["net_worth"] = float(payload.net_worth)
        supabase.table("players").update(updates).eq("friend_id", fid).execute()

    return {"status": "synced"}


@api_router.get("/saves/download")
def download_cloud_save(friend_id: str = Query(...), game_id: str = Query(...)) -> Dict[str, Any]:
    fid = friend_id.strip().upper()
    gid = strip_non_text(game_id)
    res = (
        supabase.table("game_saves")
        .select("*")
        .eq("friend_id", fid)
        .eq("game_id", gid)
        .limit(1)
        .execute()
    )
    if not res.data:
        return {"found": False, "save_data": None}

    row = res.data[0]
    return {
        "found": True,
        "save_data": row.get("save_data") or {},
        "updated_at": row.get("updated_at"),
    }


@api_router.get("/leaderboard")
def get_leaderboard(scope: str = Query("global"), friend_id: Optional[str] = Query(None)) -> Dict[str, Any]:
    if scope == "friends" and friend_id:
        fid = friend_id.strip().upper()
        rel_res = (
            supabase.table("friendships")
            .select("requester_id,addressee_id")
            .eq("status", "accepted")
            .or_(f"requester_id.eq.{fid},addressee_id.eq.{fid}")
            .execute()
        )
        ids = {fid}
        for r in rel_res.data or []:
            ids.add(r["requester_id"])
            ids.add(r["addressee_id"])

        p_res = (
            supabase.table("players")
            .select("friend_id,username,xp,rank,net_worth,status,is_operator")
            .in_("friend_id", list(ids))
            .order("xp", desc=True)
            .limit(10)
            .execute()
        )
        return {"scope": "friends", "entries": p_res.data or []}

    p_res = (
        supabase.table("players")
        .select("friend_id,username,xp,rank,net_worth,status,is_operator")
        .eq("is_banned", False)
        .order("xp", desc=True)
        .limit(10)
        .execute()
    )
    return {"scope": "global", "entries": p_res.data or []}


@api_router.post("/feedback/submit")
def submit_bug_report(payload: FeedbackSubmitPayload) -> Dict[str, Any]:
    clean_msg = strip_non_text(payload.message)
    if not clean_msg:
        raise HTTPException(status_code=400, detail="Report message cannot be empty.")

    row = {
        "sender_friend_id": payload.sender_friend_id.strip().upper(),
        "sender_username": strip_non_text(payload.sender_username),
        "message": clean_msg,
        "status": "open",
        "created_at": utc_now_iso(),
    }
    res = supabase.table("bug_reports").insert(row).execute()
    return {"status": "submitted", "report": res.data[0] if res.data else row}


# ------------------------------------------------------------------------------
# STEALTH OPERATOR GOD-MODE DECK (/operator/* & /api/operator/*)
# ------------------------------------------------------------------------------
@api_router.post("/operator/maintenance", dependencies=[Depends(require_operator)])
def operator_toggle_maintenance(payload: MaintenancePayload) -> Dict[str, Any]:
    val = {
        "active": bool(payload.active),
        "message": strip_non_text(payload.message) or "Scheduled maintenance in progress.",
    }
    set_system_config_value("maintenance", val)
    return {"status": "updated", "maintenance_active": val["active"], "maintenance_message": val["message"]}


@api_router.post("/operator/broadcast", dependencies=[Depends(require_operator)])
def operator_update_broadcast(payload: BroadcastPayload) -> Dict[str, Any]:
    val = {
        "active": bool(payload.active),
        "message": strip_non_text(payload.message),
        "level": strip_non_text(payload.level) or "info",
    }
    set_system_config_value("broadcast", val)
    return {
        "status": "updated",
        "broadcast_active": val["active"],
        "broadcast_message": val["message"],
        "broadcast_level": val["level"],
    }


@api_router.post("/operator/ota-config", dependencies=[Depends(require_operator)])
def operator_update_ota(payload: OtaConfigPayload) -> Dict[str, Any]:
    val = {
        "min_launcher_version": strip_non_text(payload.min_launcher_version) or "3.0.0",
        "games_override": payload.games_override,
    }
    set_system_config_value("ota_games", val)
    return {"status": "updated", **val}


@api_router.post("/operator/promo/create", dependencies=[Depends(require_operator)])
def operator_create_promo(payload: PromoCreateRequest) -> Dict[str, Any]:
    code = strip_non_text(payload.code).upper()
    if not code:
        raise HTTPException(status_code=400, detail="Promo code cannot be empty.")

    row = {
        "code": code,
        "reward_xp": payload.reward_xp,
        "reward_cash": payload.reward_cash,
        "max_uses": payload.max_uses,
        "used_count": 0,
        "claimed_by": [],
        "created_at": utc_now_iso(),
    }
    supabase.table("promo_codes").upsert(row, on_conflict="code").execute()
    return {"status": "created", "promo": row}


@api_router.post("/operator/player/action", dependencies=[Depends(require_operator)])
def operator_player_action(payload: PlayerActionPayload) -> Dict[str, Any]:
    fid = payload.friend_id.strip().upper()
    act = payload.action.strip().lower()

    res = supabase.table("players").select("*").eq("friend_id", fid).limit(1).execute()
    if not res.data:
        raise HTTPException(status_code=404, detail=f"Player {fid} not found.")

    player = res.data[0]
    if act == "ban":
        supabase.table("players").update({"is_banned": True, "status": "Banned"}).eq("friend_id", fid).execute()
        return {"status": "banned", "friend_id": fid}
    if act == "unban":
        supabase.table("players").update({"is_banned": False, "status": "Offline"}).eq("friend_id", fid).execute()
        return {"status": "unbanned", "friend_id": fid}
    if act == "gift":
        new_xp = int(player.get("xp") or 0) + max(0, payload.xp_amount)
        new_nw = float(player.get("net_worth") or 0.0) + max(0.0, payload.cash_amount)
        new_rank = compute_rank(new_xp)
        supabase.table("players").update(
            {"xp": new_xp, "net_worth": new_nw, "rank": new_rank}
        ).eq("friend_id", fid).execute()
        return {"status": "gifted", "friend_id": fid, "xp": new_xp, "net_worth": new_nw}

    raise HTTPException(status_code=400, detail="Unknown player action.")


@api_router.get("/operator/feedback", dependencies=[Depends(require_operator)])
def operator_list_feedback() -> Dict[str, Any]:
    res = supabase.table("bug_reports").select("*").order("created_at", desc=True).limit(50).execute()
    return {"reports": res.data or []}


@api_router.get("/operator/players", dependencies=[Depends(require_operator)])
def operator_list_players() -> Dict[str, Any]:
    res = (
        supabase.table("players")
        .select(
            "id,username,friend_id,secret_code,recovery_email,xp,rank,net_worth,status,is_operator,is_banned,last_seen"
        )
        .order("created_at", desc=True)
        .execute()
    )
    return {"players": res.data or []}


@api_router.get("/operator/snapshot/export", dependencies=[Depends(require_operator)])
def operator_export_snapshot() -> Dict[str, Any]:
    return {
        "exported_at": utc_now_iso(),
        "players": supabase.table("players").select("*").execute().data or [],
        "friendships": supabase.table("friendships").select("*").execute().data or [],
        "messages": supabase.table("messages").select("*").execute().data or [],
        "game_saves": supabase.table("game_saves").select("*").execute().data or [],
        "system_config": supabase.table("system_config").select("*").execute().data or [],
        "promo_codes": supabase.table("promo_codes").select("*").execute().data or [],
        "bug_reports": supabase.table("bug_reports").select("*").execute().data or [],
    }


@api_router.post("/operator/snapshot/restore", dependencies=[Depends(require_operator)])
def operator_restore_snapshot(payload: SnapshotRestorePayload) -> Dict[str, Any]:
    counts: Dict[str, int] = {}
    if payload.players:
        supabase.table("players").upsert(payload.players).execute()
        counts["players"] = len(payload.players)
    if payload.friendships:
        supabase.table("friendships").upsert(payload.friendships).execute()
        counts["friendships"] = len(payload.friendships)
    if payload.messages:
        supabase.table("messages").upsert(payload.messages).execute()
        counts["messages"] = len(payload.messages)
    if payload.game_saves:
        supabase.table("game_saves").upsert(payload.game_saves).execute()
        counts["game_saves"] = len(payload.game_saves)
    if payload.system_config:
        supabase.table("system_config").upsert(payload.system_config, on_conflict="key").execute()
        counts["system_config"] = len(payload.system_config)
    if payload.promo_codes:
        supabase.table("promo_codes").upsert(payload.promo_codes, on_conflict="code").execute()
        counts["promo_codes"] = len(payload.promo_codes)
    if payload.bug_reports:
        supabase.table("bug_reports").upsert(payload.bug_reports).execute()
        counts["bug_reports"] = len(payload.bug_reports)
    return {"status": "restored", "counts": counts}


# ------------------------------------------------------------------------------
# MOUNT API ROUTER ON BOTH /api AND ROOT "", THEN MOUNT FLET WEB UI AT "/"
# ------------------------------------------------------------------------------
app.include_router(api_router, prefix="/api")
app.include_router(api_router)

ASSETS_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets")
os.makedirs(ASSETS_DIR, exist_ok=True)

app.mount("/", flet_fastapi.app(flet_main, assets_dir=ASSETS_DIR))