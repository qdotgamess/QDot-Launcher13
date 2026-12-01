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
from fastapi import APIRouter, Depends, FastAPI, Header, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from supabase import Client, create_client

from qdot_launcher_app import main as flet_main

# ==============================================================================
# QDOT LAUNCHER v2.0 - UNIFIED RENDER WEB + CLOUD API (OPTION B)
# QDot Games | Internal Division: QDot Studio | contact.qdotgames@gmail.com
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


app = FastAPI(title="QDot Cloud API & Web Launcher", version="2.0.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

api_router = APIRouter()
from fastapi.responses import JSONResponse
@app.exception_handler(Exception)
async def _global_err(request, exc):
    return JSONResponse(status_code=500, content={"detail": f"{type(exc).__name__}: {str(exc)[:220]}"})



# ------------------------------------------------------------------------------
# SECURITY & HELPER UTILITIES
# ------------------------------------------------------------------------------
def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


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


def compute_sha256(payload: Any) -> str:
    serialized = json.dumps(payload, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(serialized.encode("utf-8")).hexdigest()


def compute_rank(xp: int) -> str:
    if xp >= 10000:
        return "Apex Sovereign"
    if xp >= 5000:
        return "Obsidian Elite"
    if xp >= 2000:
        return "Neon Tactician"
    if xp >= 500:
        return "Studio Vanguard"
    return "Initiate"


def require_operator(x_operator_key: Optional[str] = Header(default=None)) -> str:
    if not OPERATOR_KEY:
        raise HTTPException(status_code=503, detail="Operator authentication is not configured.")
    if not x_operator_key or not hmac.compare_digest(x_operator_key, OPERATOR_KEY):
        raise HTTPException(status_code=403, detail="Forbidden: Invalid Operator Key.")
    return x_operator_key


def get_remote_config_row() -> Dict[str, Any]:
    res = supabase.table("remote_config").select("*").limit(1).execute()
    if res.data:
        return res.data[0]
    default_row = {
        "id": 1,
        "broadcast_active": False,
        "broadcast_message": "",
        "broadcast_level": "info",
        "min_launcher_version": "2.0.0",
        "games_override": {},
        "updated_at": utc_now_iso(),
    }
    supabase.table("remote_config").upsert(default_row).execute()
    return default_row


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


class CreateTicketRequest(BaseModel):
    username: str
    recovery_email: str


class ApproveResetRequest(BaseModel):
    ticket_id: Any


class ResetByApprovalRequest(BaseModel):
    username: str
    new_password: str = Field(min_length=6, max_length=128)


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
    client_checksum: Optional[str] = None
    net_worth: Optional[float] = None
    xp_delta: Optional[int] = 0


class BroadcastPayload(BaseModel):
    active: bool
    message: str = ""
    level: str = "info"


class OtaConfigPayload(BaseModel):
    min_launcher_version: str = "2.0.0"
    games_override: Dict[str, Any] = Field(default_factory=dict)


class SnapshotRestorePayload(BaseModel):
    players: List[Dict[str, Any]] = Field(default_factory=list)
    friendships: List[Dict[str, Any]] = Field(default_factory=list)
    messages: List[Dict[str, Any]] = Field(default_factory=list)
    cloud_saves: List[Dict[str, Any]] = Field(default_factory=list)
    remote_config: List[Dict[str, Any]] = Field(default_factory=list)


# ------------------------------------------------------------------------------
# HEALTH & PUBLIC REMOTE CONFIG (/api/*)
# ------------------------------------------------------------------------------
@api_router.get("/health")
def health_check() -> Dict[str, Any]:
    return {"status": "online", "service": "qdot-cloud", "timestamp": utc_now_iso()}


@api_router.get("/config/remote")
def get_public_remote_config() -> Dict[str, Any]:
    row = get_remote_config_row()
    return {
        "broadcast_active": bool(row.get("broadcast_active", False)),
        "broadcast_message": row.get("broadcast_message", "") or "",
        "broadcast_level": row.get("broadcast_level", "info") or "info",
        "min_launcher_version": row.get("min_launcher_version", "2.0.0") or "2.0.0",
        "games_override": row.get("games_override") or {},
        "updated_at": row.get("updated_at"),
    }


# ------------------------------------------------------------------------------
# AUTH & DUAL-ID SECURITY (/api/auth/*)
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
        "secret_code": secret_code,
        "recovery_email": None,
        "xp": 100,
        "rank": compute_rank(100),
        "net_worth": 10000.0,
        "status": "In Hub",
        "is_operator": False,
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
        "xp": 100,
        "rank": compute_rank(100),
        "net_worth": 10000.0,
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
                "secret_code": generate_secret_code(),
                "recovery_email": "contact.qdotgames@gmail.com",
                "xp": 99999,
                "rank": "Studio Operator",
                "net_worth": 1000000.0,
                "status": "In Hub",
                "is_operator": True,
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
            "rank": op_row.get("rank", "Studio Operator"),
            "net_worth": op_row.get("net_worth", 1000000.0),
            "is_operator": True,
        }

    res = supabase.table("players").select("*").eq("username", username).execute()
    if not res.data:
        raise HTTPException(status_code=401, detail="Invalid username or password.")

    player = res.data[0]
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
        "rank": player.get("rank") or compute_rank(player.get("xp", 0)),
        "net_worth": player.get("net_worth", 10000.0),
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
    return {"status": "saved"}


# ------------------------------------------------------------------------------
# 3-TIER HUMAN-VERIFIED ACCOUNT RECOVERY (/api/auth/*)
# ------------------------------------------------------------------------------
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


@api_router.post("/auth/create-ticket")
def create_recovery_ticket(payload: CreateTicketRequest) -> Dict[str, Any]:
    username = strip_non_text(payload.username).lower()
    email = strip_non_text(payload.recovery_email).lower()

    res = supabase.table("players").select("*").eq("username", username).execute()
    if not res.data:
        raise HTTPException(status_code=404, detail="Account not found.")

    player = res.data[0]
    stored_email = (player.get("recovery_email") or "").lower()
    if not stored_email or not hmac.compare_digest(email, stored_email):
        raise HTTPException(
            status_code=403,
            detail="Recovery email does not match our records for this username.",
        )

    ticket = {
        "username": username,
        "friend_id": player["friend_id"],
        "recovery_email": email,
        "status": "pending",
        "created_at": utc_now_iso(),
        "updated_at": utc_now_iso(),
    }
    inserted = supabase.table("recovery_tickets").insert(ticket).execute()
    return {
        "status": "pending",
        "ticket": inserted.data[0] if inserted.data else ticket,
        "message": "Recovery ticket submitted. Watch your recovery email for Operator verification.",
    }


@api_router.get("/auth/ticket-status")
def check_ticket_status(username: str = Query(...)) -> Dict[str, Any]:
    uname = strip_non_text(username).lower()
    res = (
        supabase.table("recovery_tickets")
        .select("*")
        .eq("username", uname)
        .order("created_at", desc=True)
        .limit(1)
        .execute()
    )
    if not res.data:
        return {"status": "none"}
    return {"status": res.data[0].get("status", "pending"), "ticket": res.data[0]}


@api_router.post("/auth/reset-by-approval")
def reset_by_approval(payload: ResetByApprovalRequest) -> Dict[str, Any]:
    username = strip_non_text(payload.username).lower()
    res = (
        supabase.table("recovery_tickets")
        .select("*")
        .eq("username", username)
        .eq("status", "approved")
        .order("created_at", desc=True)
        .limit(1)
        .execute()
    )
    if not res.data:
        raise HTTPException(
            status_code=403,
            detail="No Operator-approved recovery ticket found for this account.",
        )

    ticket = res.data[0]
    new_hash = hash_password(payload.new_password)
    supabase.table("players").update({"password_hash": new_hash}).eq("username", username).execute()
    supabase.table("recovery_tickets").update(
        {"status": "completed", "updated_at": utc_now_iso()}
    ).eq("id", ticket["id"]).execute()

    return {"status": "password_reset", "message": "Password reset successfully."}


# ------------------------------------------------------------------------------
# FRIENDS & LIVE PRESENCE (/api/friends/*, /api/presence/*)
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

    res = (
        supabase.table("friendships")
        .select("*")
        .eq("id", payload.friendship_id)
        .execute()
    )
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
                "rank": "Initiate",
                "net_worth": 0.0,
            },
        )
        entry = {
            "friendship_id": r["id"],
            "friend_id": other["friend_id"],
            "username": other["username"],
            "status": other.get("status", "Offline"),
            "xp": other.get("xp", 0),
            "rank": other.get("rank") or compute_rank(other.get("xp", 0)),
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
# PURE-TEXT COMMS (/api/chat/*)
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
# SHA-256 VERIFIED CLOUD SAVES & LEADERBOARD (/api/saves/*, /api/leaderboard)
# ------------------------------------------------------------------------------
@api_router.post("/saves/upload")
def upload_cloud_save(payload: SaveUploadPayload) -> Dict[str, Any]:
    fid = payload.friend_id.strip().upper()
    gid = strip_non_text(payload.game_id)
    server_checksum = compute_sha256(payload.save_data)

    if payload.client_checksum and not hmac.compare_digest(payload.client_checksum, server_checksum):
        raise HTTPException(status_code=400, detail="Cloud save checksum verification failed.")

    existing = (
        supabase.table("cloud_saves")
        .select("id")
        .eq("friend_id", fid)
        .eq("game_id", gid)
        .execute()
    )
    record = {
        "friend_id": fid,
        "game_id": gid,
        "save_data": payload.save_data,
        "checksum": server_checksum,
        "updated_at": utc_now_iso(),
    }
    if existing.data:
        supabase.table("cloud_saves").update(record).eq("id", existing.data[0]["id"]).execute()
    else:
        supabase.table("cloud_saves").insert(record).execute()

    p_res = supabase.table("players").select("xp,net_worth").eq("friend_id", fid).execute()
    if p_res.data:
        cur_xp = int(p_res.data[0].get("xp") or 0)
        new_xp = cur_xp + max(0, int(payload.xp_delta or 0))
        updates: Dict[str, Any] = {"xp": new_xp, "rank": compute_rank(new_xp), "last_seen": utc_now_iso()}
        if payload.net_worth is not None:
            updates["net_worth"] = float(payload.net_worth)
        supabase.table("players").update(updates).eq("friend_id", fid).execute()

    return {"status": "synced", "checksum": server_checksum}


@api_router.get("/saves/download")
def download_cloud_save(friend_id: str = Query(...), game_id: str = Query(...)) -> Dict[str, Any]:
    fid = friend_id.strip().upper()
    gid = strip_non_text(game_id)
    res = (
        supabase.table("cloud_saves")
        .select("*")
        .eq("friend_id", fid)
        .eq("game_id", gid)
        .limit(1)
        .execute()
    )
    if not res.data:
        return {"found": False, "save_data": None}

    row = res.data[0]
    save_data = row.get("save_data") or {}
    expected_checksum = row.get("checksum") or ""
    actual_checksum = compute_sha256(save_data)
    verified = hmac.compare_digest(expected_checksum, actual_checksum) if expected_checksum else True

    return {
        "found": True,
        "verified": verified,
        "checksum": actual_checksum,
        "save_data": save_data,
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
            .select("friend_id,username,xp,rank,net_worth,status")
            .in_("friend_id", list(ids))
            .order("xp", desc=True)
            .execute()
        )
        return {"scope": "friends", "entries": p_res.data or []}

    p_res = (
        supabase.table("players")
        .select("friend_id,username,xp,rank,net_worth,status")
        .eq("is_operator", False)
        .order("xp", desc=True)
        .limit(50)
        .execute()
    )
    return {"scope": "global", "entries": p_res.data or []}


# ------------------------------------------------------------------------------
# STEALTH OPERATOR CONTROL DECK (/api/operator/*)
# ------------------------------------------------------------------------------
@api_router.get("/operator/tickets", dependencies=[Depends(require_operator)])
def operator_list_tickets() -> Dict[str, Any]:
    res = (
        supabase.table("recovery_tickets")
        .select("*")
        .order("created_at", desc=True)
        .execute()
    )
    return {"tickets": res.data or []}


@api_router.post("/operator/approve-reset", dependencies=[Depends(require_operator)])
def operator_approve_reset(payload: ApproveResetRequest) -> Dict[str, Any]:
    res = (
        supabase.table("recovery_tickets")
        .update({"status": "approved", "updated_at": utc_now_iso()})
        .eq("id", payload.ticket_id)
        .execute()
    )
    if not res.data:
        raise HTTPException(status_code=404, detail="Ticket not found.")
    return {"status": "approved", "ticket": res.data[0]}


@api_router.post("/operator/broadcast", dependencies=[Depends(require_operator)])
def operator_update_broadcast(payload: BroadcastPayload) -> Dict[str, Any]:
    row = get_remote_config_row()
    updated = {
        "broadcast_active": payload.active,
        "broadcast_message": strip_non_text(payload.message),
        "broadcast_level": payload.level,
        "updated_at": utc_now_iso(),
    }
    supabase.table("remote_config").update(updated).eq("id", row["id"]).execute()
    return {"status": "updated", **updated}


@api_router.post("/operator/ota-config", dependencies=[Depends(require_operator)])
def operator_update_ota(payload: OtaConfigPayload) -> Dict[str, Any]:
    row = get_remote_config_row()
    updated = {
        "min_launcher_version": strip_non_text(payload.min_launcher_version) or "2.0.0",
        "games_override": payload.games_override,
        "updated_at": utc_now_iso(),
    }
    supabase.table("remote_config").update(updated).eq("id", row["id"]).execute()
    return {"status": "updated", **updated}


@api_router.get("/operator/players", dependencies=[Depends(require_operator)])
def operator_list_players() -> Dict[str, Any]:
    res = (
        supabase.table("players")
        .select("id,username,friend_id,secret_code,recovery_email,xp,rank,net_worth,status,is_operator,last_seen")
        .order("created_at", desc=True)
        .execute()
    )
    return {"players": res.data or []}


@api_router.get("/operator/snapshot/export", dependencies=[Depends(require_operator)])
def operator_export_snapshot() -> Dict[str, Any]:
    players = supabase.table("players").select("*").execute().data or []
    friendships = supabase.table("friendships").select("*").execute().data or []
    messages = supabase.table("messages").select("*").execute().data or []
    cloud_saves = supabase.table("cloud_saves").select("*").execute().data or []
    remote_config = supabase.table("remote_config").select("*").execute().data or []
    return {
        "exported_at": utc_now_iso(),
        "players": players,
        "friendships": friendships,
        "messages": messages,
        "cloud_saves": cloud_saves,
        "remote_config": remote_config,
    }


@api_router.post("/operator/snapshot/restore", dependencies=[Depends(require_operator)])
def operator_restore_snapshot(payload: SnapshotRestorePayload) -> Dict[str, Any]:
    counts = {}
    if payload.players:
        supabase.table("players").upsert(payload.players).execute()
        counts["players"] = len(payload.players)
    if payload.friendships:
        supabase.table("friendships").upsert(payload.friendships).execute()
        counts["friendships"] = len(payload.friendships)
    if payload.messages:
        supabase.table("messages").upsert(payload.messages).execute()
        counts["messages"] = len(payload.messages)
    if payload.cloud_saves:
        supabase.table("cloud_saves").upsert(payload.cloud_saves).execute()
        counts["cloud_saves"] = len(payload.cloud_saves)
    if payload.remote_config:
        supabase.table("remote_config").upsert(payload.remote_config).execute()
        counts["remote_config"] = len(payload.remote_config)
    return {"status": "restored", "counts": counts}


# ------------------------------------------------------------------------------
# REGISTER /api ROUTER FIRST, THEN MOUNT FLET WEB UI AT ROOT "/"
# ------------------------------------------------------------------------------
app.include_router(api_router)

ASSETS_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets")
os.makedirs(ASSETS_DIR, exist_ok=True)






app.include_router(api_router, prefix="/api")
app.include_router(api_router)


app.include_router(api_router, prefix="/api")
app.include_router(api_router)
app.mount("/", flet_fastapi.app(flet_main, assets_dir=ASSETS_DIR))
