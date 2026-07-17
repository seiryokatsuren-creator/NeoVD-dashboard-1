import os
import requests
from fastapi import FastAPI, Request, Form, Depends
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from supabase import create_client, Client

# ==================== 【設定値の一括指定】 ====================
CLIENT_ID = "1526876534009368676"
CLIENT_SECRET = "XPDZzTpijSxujIB9eaMmcG94yCFbE2lr"
REDIRECT_URI = "http://localhost:8000/callback"

SUPABASE_URL = "https://ygppvtvgavkhiinkswttc.supabase.co"
SUPABASE_KEY = "sb_publishable_JZ1ausfpZExCVYnQAhGMgg_YGG10oXf"
# ==============================================================

app = FastAPI()
supabase: Client = create_client(SUPABASE_URL, SUPABASE_KEY)
templates = Jinja2Templates(directory=".")

# 🔒 Discord OAuth2 ログインURLの自動生成
DISCORD_LOGIN_URL = f"https://discord.com{CLIENT_ID}&redirect_uri={requests.utils.quote(REDIRECT_URI)}&response_type=code&scope=identify%20guilds"

# 🌐 ログイン前のトップ画面（完全に白を基調とした美しいフロント）
@app.get("/", response_class=HTMLResponse)
async def read_index(request: Request):
    return templates.TemplateResponse("index.html", {"request": request, "login_url": DISCORD_LOGIN_URL})

# 🔄 Discordからの認証コールバック処理
@app.get("/callback")
async def discord_callback(code: str):
    data = {
        'client_id': CLIENT_ID,
        'client_secret': CLIENT_SECRET,
        'grant_type': 'authorization_code',
        'code': code,
        'redirect_uri': REDIRECT_URI
    }
    headers = {'Content-Type': 'application/x-www-form-urlencoded'}

    # トークン取得
    r = requests.post('%s/oauth2/token' % "https://discord.com", data=data, headers=headers)
    if r.status_code != 200:
        return "ログイン認証に失敗しました。再度お試しください。"

    token_json = r.json()
    access_token = token_json['access_token']

    # ログイン中のユーザーが管理しているサーバー一覧（Guilds）を取得
    g_headers = {'Authorization': f'Bearer {access_token}'}
    guilds_r = requests.get("https://discord.com/users/@me/guilds", headers=g_headers)

    # 💡 本来はここでセッションに保存しますが、今回は「ふわっと」体験してもらうため
    # 管理権限（ADMINISTRATOR = 0x8）を持つサーバーのIDをダッシュボードへ渡します
    admin_guilds = [g for g in guilds_r.json() if (int(g['permissions']) & 0x8) == 0x8]

    if not admin_guilds:
        return "管理者権限を持っているサーバーがありません。"

    # 一番最初の管理サーバーのダッシュボードへ自動遷移
    target_guild_id = admin_guilds[0]['id']
    return RedirectResponse(url=f"/dashboard/{target_guild_id}", status_code=303)

# 📊 管理者用メインダッシュボード画面
@app.get("/dashboard/{guild_id}", response_class=HTMLResponse)
async def view_dashboard(request: Request, guild_id: str):
    # クラウド（Supabase）から現在の各種設定をふわっとまとめて取得
    sec_res = supabase.table("antiraid_settings").select("*").eq("guild_id", guild_id).execute()
    v_res = supabase.table("vending_machines").select("*").eq("guild_id", guild_id).execute()
    t_res = supabase.table("ticket_panels").select("*").eq("guild_id", guild_id).execute()

    sec_data = sec_res.data[0] if sec_res.data else {"enable_antispam": 0, "enable_antilink": 0, "enable_antibot": 0}
    v_data = v_res.data if v_res.data else []
    t_data = t_res.data[0] if t_res.data else {"title": "未設定", "description": "未設定"}

    return templates.TemplateResponse(
        "dashboard.html", 
        {
            "request": request, 
            "guild_id": guild_id, 
            "security": sec_data, 
            "vending": v_data, 
            "ticket": t_data
        }
    )

# 💾 各種設定をWebから保存してSupabaseへ自動同期するAPI
@app.post("/api/save-settings/{guild_id}")
async def save_settings(
    guild_id: str,
    antispam: int = Form(0),
    antilink: int = Form(0),
    antibot: int = Form(0)
):
    # Supabaseへ設定を直接保存（これでボット側も一瞬で反映）
    supabase.table("antiraid_settings").upsert({
        "guild_id": guild_id,
        "enable_antispam": antispam,
        "enable_antilink": antilink,
        "enable_antibot": antibot
    }).execute()
    return RedirectResponse(url=f"/dashboard/{guild_id}", status_code=303)
