#!/usr/bin/env python3
"""Build the live SOUL.md of every profile from the template in the repo + the client files in data/client/.

    python3 profiles/render_souls.py          (from the repo root; also run by install.sh)

The templates (profiles/<profile>/SOUL.md) hold no client data — only {{CLIENT_*}} placeholders (and
{{IMAGE_GENERATOR}}, read from the designer's config). The client's name and Instagram account come from data/.env
(COMPANY_NAME, INSTAGRAM_USERNAME — change them there and run this again), falling back to data/client/client.json
({"name", "handle"}); the long texts stay in data/client/<profile>.md (brand, audience, services, what works...).
Without a name the agents get a neutral SOUL that asks the user for the client's profile first.
Example files: client.example/, data.env.example."""

import json
import os
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
CLIENT = DATA / "client"
ENV_FILE = DATA / ".env"
TARGETS = {"marketolog": DATA / "SOUL.md",
           "analitik": DATA / "profiles" / "analitik" / "SOUL.md",
           "content-maker": DATA / "profiles" / "content-maker" / "SOUL.md",
           "copywriter": DATA / "profiles" / "copywriter" / "SOUL.md",
           "designer": DATA / "profiles" / "designer" / "SOUL.md",
           "targetolog": DATA / "profiles" / "targetolog" / "SOUL.md",
           "support": DATA / "profiles" / "support" / "SOUL.md"}           # answers the firm's customers (support/)
SUPPORT_NO_FACTS = ("Nothing beyond the guide is written about the firm (data/client/support.md): what is in neither, "
                    "do not invent — say a manager will answer it.")
NO_CLIENT = ("No default client is set yet. Before the first job, ask the user in one message for the client's "
             "profile — what they sell, to whom (audience and its pains), the tone, what is off-limits, their "
             "Instagram account — and save it as a `client_brief` note (`content_note_save`); until then don't "
             "invent brand facts.")


def image_generator() -> str:
    """The designer's image generator, named for people, from the image_gen section of its config.yaml (set by
    install.sh) — so the SOULs never name a service that isn't connected. Plain line parsing, no PyYAML needed."""
    try:
        lines = (DATA / "profiles" / "designer" / "config.yaml").read_text(encoding="utf-8").splitlines()
        start = lines.index("image_gen:")
    except (OSError, ValueError):
        return "none — image generation is not set up"
    conf, sub = {}, ""
    for line in lines[start + 1:]:
        if line and not line.startswith(" "):
            break
        key, _, value = line.strip().partition(":")
        if line.startswith("    ") and sub:
            conf[f"{sub}.{key}"] = value.strip()
        elif line.startswith("  ") and key:
            sub = key if not value.strip() else ""
            conf[key] = value.strip()
    provider = conf.get("provider", "")
    if provider == "openai":
        return f"OpenAI GPT Image ({conf.get('openai.model') or conf.get('model') or 'gpt-image-2-medium'})"
    if provider:
        return f"{provider} ({conf.get('model') or conf.get(provider + '.model') or 'its default model'})"
    return "none — image generation is not set up"


def team_env(*keys: str) -> dict:
    """Only the asked keys from data/.env (it also holds secrets — nothing else is read out)."""
    out = {}
    try:
        for line in ENV_FILE.read_text(encoding="utf-8").splitlines():
            key, sep, value = line.partition("=")
            key = key.strip().removeprefix("export ").strip()
            if sep and key in keys:
                out[key] = value.strip().strip("'\"")
    except OSError:
        pass
    return out


def instagram_handle(value: str) -> str:
    """'name', '@name' or a profile link → '@name'."""
    text = value.strip().split("?")[0].rstrip("/")
    if "instagram.com/" in text:
        text = text.split("instagram.com/", 1)[1].split("/")[0]
    text = text.lstrip("@")
    return f"@{text}" if text else ""


def own_bots() -> str:
    """The agents that have their own Telegram bot (a TELEGRAM_BOT_TOKEN in their profile .env) — for Marketolog's
    "what each bot can do"; the token itself is never read out."""
    names = []
    for p in ("analitik", "content-maker", "copywriter", "designer", "targetolog"):
        try:
            lines = (DATA / "profiles" / p / ".env").read_text(encoding="utf-8").splitlines()
        except OSError:
            continue
        if any(line.startswith("TELEGRAM_BOT_TOKEN=") and line.split("=", 1)[1].strip().strip("'\"")
               for line in lines):
            names.append(p)
    return ", ".join(names) or "none"


def video_bot() -> str:
    """The separate video-editing bot (Montajor, not a Hermes agent) the team sends video work to:
    VIDEO_BOT in data/.env, e.g. @kumush_nur_montaj_bot."""
    bot = team_env("VIDEO_BOT").get("VIDEO_BOT", "").strip()
    if bot and not bot.startswith("@"):
        bot = "@" + bot
    return bot or "(the team's separate video bot — ask the user for its link)"


def humanizer() -> str:
    """The support agent's writing skill (skills/support/humanizer/SKILL.md) without its header: it is part of the SOUL,
    so every answer is written by it, with no extra call to open a skill."""
    text = (ROOT / "skills" / "support" / "humanizer" / "SKILL.md").read_text(encoding="utf-8")
    return re.sub(r"\A---\n.*?\n---\s*(# [^\n]*\n+)?", "", text, flags=re.S).strip()


def variables(profile: str) -> dict:
    extra = {"OWN_BOTS": own_bots()} if profile == "marketolog" else {"HUMANIZER": humanizer()} if profile == "support" else {}
    return {"IMAGE_GENERATOR": image_generator(), "VIDEO_BOT": video_bot(), **client_variables(profile), **extra}


PLACEHOLDER = re.compile(r"<[^<>\n]{3,}>|#_{3,}")


def filled_facts(profile: str, text: str) -> str:
    """Only what was filled in a client file: a line with a template placeholder (<...>, #____) or copied unchanged
    from client.example/<profile>.md is left out, and so is a block left with nothing but its bold heading."""
    try:
        stock = {line.strip() for line in (ROOT / "client.example" / f"{profile}.md").read_text(
            encoding="utf-8").splitlines() if line.strip()}
    except OSError:
        stock = set()
    keep = []
    for block in re.split(r"\n\s*\n", text):
        lines = [line for line in block.strip().splitlines()
                 if line.strip() and line.strip() not in stock and not PLACEHOLDER.search(line)]
        if lines and not (len(lines) == 1 and re.fullmatch(r"\*\*[^*]+\*\*:?", lines[0].strip())):
            keep.append("\n".join(lines))
    return "\n\n".join(keep)


def client_variables(profile: str) -> dict:
    info = {}
    try:
        info = json.loads((CLIENT / "client.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        pass
    env = team_env("COMPANY_NAME", "INSTAGRAM_USERNAME")
    name = (env.get("COMPANY_NAME") or info.get("name") or "").strip()
    handle = instagram_handle(env.get("INSTAGRAM_USERNAME") or info.get("handle") or "")
    facts = ""
    for candidate in (CLIENT / f"{profile}.md", CLIENT / "profile.md"):
        if candidate.is_file():
            facts = re.sub(r"<!--.*?-->", "", candidate.read_text(encoding="utf-8"), flags=re.S).strip()
            break
    facts = filled_facts(profile, facts)
    if not name:
        # no client name (COMPANY_NAME empty): what was filled in still reaches the agent, with the ask-first rule
        return {"CLIENT_NAME": "the default client", "CLIENT_OWNER": "the team's", "CLIENT_TEAM": "marketing",
                "CLIENT_PROFILE": (f"What is already known about the client:\n\n{facts}\n\n{NO_CLIENT}" if facts else NO_CLIENT),
                "CLIENT_INTRO": "No default client is set yet — the workers ask the user for the client's profile."}
    return {"CLIENT_NAME": name, "CLIENT_OWNER": f"{name}'s",
            "CLIENT_TEAM": f"{name} ({handle})" if handle else name,
            "CLIENT_PROFILE": facts or NO_CLIENT,
            "CLIENT_INTRO": f"The team works for {name}" + (f", Instagram {handle}." if handle else ".")}


def render(profile: str) -> str:
    text = (ROOT / "profiles" / profile / "SOUL.md").read_text(encoding="utf-8")
    values = variables(profile)
    if profile == "support" and values.get("CLIENT_PROFILE", "").startswith(NO_CLIENT[:40]):
        values["CLIENT_PROFILE"] = SUPPORT_NO_FACTS
    for key, value in values.items():
        text = text.replace("{{" + key + "}}", value)
    if "{{" in text:
        sys.exit(f"{profile}: unknown placeholder left in SOUL.md")
    return text


def main() -> None:
    check = "--check" in sys.argv          # only compare with the live files, write nothing
    changed = 0
    for profile, target in TARGETS.items():
        if not target.parent.is_dir():
            print(f"{profile}: profile folder not found, skipped ({target.parent})")
            continue
        text = render(profile)
        old = target.read_text(encoding="utf-8") if target.is_file() else ""
        if text == old:
            print(f"{profile}: up to date")
            continue
        changed += 1
        if check:
            print(f"{profile}: differs from the live SOUL.md")
            continue
        target.write_text(text, encoding="utf-8")
        try:
            uid = int(os.environ.get("HUID") or next((line.split("=", 1)[1].strip() for line in
                      (ROOT / ".env").read_text(encoding="utf-8").splitlines()
                      if line.startswith("HERMES_UID=") and line.split("=", 1)[1].strip().isdigit()), 10000))
            os.chown(target, uid, uid)          # the hermes user inside the container (HERMES_UID in .env)
        except (PermissionError, OSError):
            pass
        print(f"{profile}: written → {target.relative_to(ROOT)}")
    if check and changed:
        sys.exit(1)


if __name__ == "__main__":
    main()
