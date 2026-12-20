"""Profiles: a named set of sites, programs, folders and subnets, and where they go.

target:
  server — through your server. Sites work always (PAC + SSH); programs, folders and subnets need the
           routing mode (they go by Shadowsocks then).
  vpn    — through your VPN client's adapter; needs the routing mode.
  direct — your normal connection; needs the routing mode (useful when everything else goes elsewhere).
  block  — refused (ads, trackers, telemetry); needs the routing mode.

An entry «list:<id>» is a ready-made list (routing.LISTS), downloaded and updated by itself.

entries are the user's lines as typed (comments kept); domains are derived from them for the PAC file.
Apps are watched for leaks (server profiles only). Presets are just ready-made profiles.

App methods:
  system       — the app follows the Windows proxy settings (browsers on Chromium, Electron apps).
                 Covered by the PAC file, nothing to configure per app.
  claude_code  — Claude Code CLI reads proxy settings from ~/.claude/settings.json (env block).
"""

from __future__ import annotations

import copy
import ipaddress
import re

METHODS = ("system", "claude_code")
TARGETS = ("server", "vpn", "direct", "block")

PRESET_GROUPS = (
    ("General", ("custom", "blocked", "ru-blocked", "ru-sites")),
    ("Messaging", ("discord", "telegram", "whatsapp")),
    ("Video and music", ("youtube", "spotify", "twitch")),
    ("Games", ("steam", "roblox")),
    ("Privacy", ("ads",)),
    ("AI services", ("claude", "chatgpt", "gemini", "grok", "perplexity")),
    ("Development", ("antigravity", "cursor", "windsurf", "copilot")),
)


def _vpn_preset(pid: str, name: str, *entries: str) -> dict:
    return {"id": pid, "name": name, "target": "vpn", "entries": list(entries),
            "domains": [], "nets": [], "check_url": "", "apps": []}


PRESETS = [
    _vpn_preset("discord", "Discord", "Discord.exe", "discord.com", "discord.gg", "discordapp.com",
                "discordapp.net", "discord.media"),
    _vpn_preset("telegram", "Telegram", "Telegram.exe", "telegram.org", "t.me", "telegram.me"),
    _vpn_preset("whatsapp", "WhatsApp", "WhatsApp.exe", "whatsapp.com", "whatsapp.net", "wa.me"),
    _vpn_preset("youtube", "YouTube", "youtube.com", "youtu.be", "googlevideo.com", "ytimg.com", "ggpht.com",
                "youtube-nocookie.com", "youtubei.googleapis.com"),
    _vpn_preset("spotify", "Spotify", "Spotify.exe", "spotify.com", "scdn.co", "spotifycdn.com"),
    _vpn_preset("twitch", "Twitch", "twitch.tv", "ttvnw.net", "jtvnw.net", "twitchcdn.net"),
    _vpn_preset("steam", "Steam", "steam.exe", "steamwebhelper.exe", "steampowered.com", "steamcommunity.com",
                "steamstatic.com", "steamcontent.com"),
    _vpn_preset("roblox", "Roblox", "RobloxPlayerBeta.exe", "roblox.com", "rbxcdn.com"),
    {
        "id": "claude",
        "name": "Claude",
        "domains": ["claude.ai", "claude.com", "anthropic.com", "claudeusercontent.com", "clau.de"],
        "nets": ["160.79.104.0/23"],
        "check_url": "https://claude.ai/cdn-cgi/trace",
        "apps": [
            {"name": "Claude (desktop)", "match": r"\\(WindowsApps\\Claude_[^\\]*|AnthropicClaude)\\.*\\claude\.exe$",
             "method": "system"},
            {"name": "Claude Code", "match": r"\\(claude-code\\.*|\.local\\bin|npm)\\claude\.exe$",
             "method": "claude_code"},
        ],
    },
    {
        "id": "chatgpt",
        "name": "ChatGPT",
        "domains": ["chatgpt.com", "openai.com", "oaistatic.com", "oaiusercontent.com", "chat.com"],
        "nets": [],
        "check_url": "https://chatgpt.com/cdn-cgi/trace",
        "apps": [{"name": "ChatGPT (desktop)", "match": r"\\ChatGPT\.exe$", "method": "system"}],
    },
    {
        "id": "gemini",
        "name": "Gemini",
        # Web Gemini, AI Studio, NotebookLM, Google Labs, Gemini API and Gemini CLI backends.
        "domains": ["gemini.google.com", "aistudio.google.com", "makersuite.google.com", "notebooklm.google.com",
                    "notebooklm.google", "labs.google", "jules.google.com", "generativelanguage.googleapis.com",
                    "alkalimakersuite-pa.clients6.google.com", "cloudcode-pa.googleapis.com",
                    "daily-cloudcode-pa.googleapis.com"],
        "nets": [],
        "check_url": "",
        "apps": [],
    },
    {
        "id": "antigravity",
        "name": "Antigravity",
        # antigravity.google/docs/enterprise: global endpoints cloudcode-pa and businessaicode must be reachable.
        "domains": ["antigravity.google", "cloudcode-pa.googleapis.com", "daily-cloudcode-pa.googleapis.com",
                    "businessaicode.googleapis.com", "generativelanguage.googleapis.com"],
        "nets": [],
        "check_url": "",
        "apps": [{"name": "Antigravity", "match": r"\\Antigravity\.exe$", "method": "system"}],
    },
    {
        "id": "grok",
        "name": "Grok",
        "domains": ["grok.com", "x.ai"],
        "nets": [],
        "check_url": "https://grok.com/cdn-cgi/trace",
        "apps": [],
    },
    {
        "id": "perplexity",
        "name": "Perplexity",
        "domains": ["perplexity.ai", "pplx.ai"],
        "nets": [],
        "check_url": "https://www.perplexity.ai/cdn-cgi/trace",
        "apps": [{"name": "Perplexity (desktop)", "match": r"\\Perplexity\.exe$", "method": "system"}],
    },
    {
        "id": "cursor",
        "name": "Cursor",
        # Cursor network help: *.cursor.sh (api2 = main API), *.cursor-cdn.com, *.cursorapi.com.
        "domains": ["cursor.com", "cursor.sh", "cursorapi.com", "cursor-cdn.com"],
        "nets": [],
        "check_url": "",
        "apps": [{"name": "Cursor", "match": r"\\Cursor\.exe$", "method": "system"}],
    },
    {
        "id": "windsurf",
        "name": "Windsurf",
        # server.codeium.com / inference.codeium.com (API), *.codeiumdata.com (downloads), windsurf.com (site).
        "domains": ["windsurf.com", "codeium.com", "codeiumdata.com"],
        "nets": [],
        "check_url": "",
        "apps": [{"name": "Windsurf", "match": r"\\Windsurf\.exe$", "method": "system"}],
    },
    {
        "id": "copilot",
        "name": "GitHub Copilot",
        # docs.github.com Copilot allowlist: *.githubcopilot.com (+ individual/business/enterprise), copilot-* hosts.
        # api.github.com is left out on purpose: it would send all GitHub API traffic through the tunnel.
        "domains": ["githubcopilot.com", "copilot-proxy.githubusercontent.com",
                    "copilot-telemetry.githubusercontent.com", "origin-tracker.githubusercontent.com"],
        "nets": [],
        "check_url": "",
        "apps": [],
    },
    {
        "id": "blocked",
        "name": "Often blocked",
        "target": "vpn",
        "entries": [
            "# YouTube", "youtube.com", "youtu.be", "googlevideo.com", "ytimg.com", "ggpht.com",
            "youtube-nocookie.com", "youtubei.googleapis.com",
            "# Discord (the whole app, so voice works too)", "Discord.exe", "discord.com", "discord.gg",
            "discordapp.com", "discordapp.net", "discord.media",
            "# Telegram", "Telegram.exe", "telegram.org", "t.me",
            "# Meta / X", "instagram.com", "cdninstagram.com", "facebook.com", "fbcdn.net", "whatsapp.com",
            "x.com", "twitter.com", "twimg.com",
            "# Other", "linkedin.com", "medium.com", "patreon.com", "soundcloud.com", "spotify.com", "scdn.co",
        ],
        "domains": [],
        "nets": [],
        "check_url": "",
        "apps": [],
    },
    {
        "id": "ru-blocked",
        "name": "Blocked in Russia (list)",
        "target": "vpn",
        "entries": ["list:ru-blocked"],
        "domains": [], "nets": [], "check_url": "", "apps": [],
    },
    {
        "id": "ru-sites",
        "name": "Russian sites (list)",
        "target": "direct",
        "entries": ["list:ru", "list:ru-inside"],
        "domains": [], "nets": [], "check_url": "", "apps": [],
    },
    {
        "id": "ads",
        "name": "Ads and trackers",
        "target": "block",
        "entries": ["list:ads", "list:win-spy"],
        "domains": [], "nets": [], "check_url": "", "apps": [],
    },
    {
        "id": "custom",
        "target": "vpn",
        "name": "Empty profile",
        "domains": [],
        "nets": [],
        "check_url": "",
        "apps": [],
    },
]

# presets whose names are words, not brands: shown translated
TRANSLATED = ("custom", "blocked", "ru-blocked", "ru-sites", "ads")

_DOMAIN = re.compile(r"^(?=.{1,253}$)([a-z0-9-]{1,63}\.)+[a-z]{2,63}$")


def preset(pid: str) -> dict:
    return copy.deepcopy(next(p for p in PRESETS if p["id"] == pid))


def clean_domain(text: str) -> str | None:
    """'https://www.Example.com/path' -> 'www.example.com'; garbage -> None."""
    d = text.strip().lower()
    d = re.sub(r"^[a-z]+://", "", d).split("/")[0].split(":")[0].lstrip("*.").strip(".")
    return d if _DOMAIN.match(d) else None


def parse_domains(text: str) -> tuple[list[str], list[str]]:
    """Split user input (lines, commas, spaces) into (valid domains, rejected entries)."""
    ok, bad = [], []
    for raw in re.split(r"[\s,;]+", text):
        if not raw:
            continue
        d = clean_domain(raw)
        if d and d not in ok:
            ok.append(d)
        elif not d:
            bad.append(raw)
    return ok, bad


def normalize(p: dict) -> dict:
    """Fill missing keys so old or hand-edited configs still load (0.1 profiles had only domains)."""
    from xmeltunnel.routing import parse_list

    out = {"id": str(p.get("id") or "custom"), "name": str(p.get("name") or "Profile"),
           "enabled": bool(p.get("enabled", False)), "check_url": str(p.get("check_url") or "")}
    out["target"] = p.get("target") if p.get("target") in TARGETS else "server"
    if out["target"] == "vpn" and isinstance(p.get("vpn_server"), str) and p["vpn_server"]:
        out["vpn_server"] = p["vpn_server"]
    entries = p.get("entries")
    if not isinstance(entries, list):
        entries = list(p.get("domains", []))
    out["entries"] = [str(x).rstrip() for x in entries]
    parsed = parse_list(out["entries"])
    out["domains"] = [d for d in (clean_domain(x) for x in parsed["domains"]) if d]
    nets = []
    for n in p.get("nets", []):
        try:
            nets.append(str(ipaddress.ip_network(n, strict=False)))
        except ValueError:
            pass
    out["nets"] = nets
    apps = []
    for a in p.get("apps", []):
        try:
            re.compile(a.get("match", ""))
        except re.error:
            continue
        if a.get("match") and a.get("method", "system") in METHODS:
            apps.append({"name": str(a.get("name") or "App"), "match": a["match"], "method": a.get("method", "system")})
    out["apps"] = apps
    return out


def watched_apps(profile: dict) -> list[dict]:
    """Preset watchers first, then program names entered in the routing rules."""
    from xmeltunnel.routing import parse_list

    apps = list(profile["apps"])
    names = {app["name"].casefold() for app in apps}
    parsed = parse_list(profile["entries"])
    for exe in parsed["procs"]:
        if exe.casefold() not in names and not any(app_matches(app, "\\\\" + exe) for app in profile["apps"]):
            apps.append({"name": exe, "match": r"(?:^|[\\\\/])" + re.escape(exe) + "$"})
            names.add(exe.casefold())
    for path in dict.fromkeys(parsed["paths"]):
        apps.append({"name": path.split("\\")[-1], "match": "^" + re.escape(path) + "$", "path": path})
    for folder in dict.fromkeys(parsed["folders"]):
        name = folder.rstrip("\\").split("\\")[-1] or folder
        apps.append({"name": name + "\\", "match": "^" + re.escape(folder), "folder": folder})
    return apps


def app_matches(app: dict, exe_path: str) -> bool:
    if not exe_path:
        return False
    if "\\" not in exe_path and "/" not in exe_path and "method" in app:
        # Protected processes may expose a basename only. Path-specific watchers still require a path.
        exe_path = "\\" + exe_path
    return re.search(app["match"], exe_path, re.I) is not None


def matches_domain(host: str, domains: list[str]) -> bool:
    host = host.lower().rstrip(".")
    return any(host == d or host.endswith("." + d) for d in domains)


def counts(p: dict) -> dict:
    """How many sites, programs (incl. folders) and subnets a profile holds."""
    from xmeltunnel.routing import parse_list

    parsed = parse_list(p["entries"])
    return {"sites": len(parsed["domains"]), "apps": sum(len(parsed[k]) for k in ("procs", "paths", "folders")),
            "nets": len(parsed["cidrs"]), "lists": len(parsed["lists"])}


def needs_routing(p: dict) -> bool:
    """True if part of this profile works only while the routing mode is on."""
    from xmeltunnel.routing import parse_list

    if p["target"] != "server":
        return True
    parsed = parse_list(p["entries"])
    return bool(parsed["procs"] or parsed["paths"] or parsed["folders"] or parsed["cidrs"] or parsed["lists"])
