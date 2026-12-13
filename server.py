#!/usr/bin/env python3
"""Serveur Wiki Click : sert le jeu et gère les salons multijoueur.

Aucune installation nécessaire (bibliothèque standard Python uniquement).
Lancement :  python3 server.py          (port 8080 par défaut)
             python3 server.py 9000     (autre port)
Les autres joueurs du même réseau Wi-Fi ouvrent l'adresse affichée au démarrage.

En ligne (Render, Railway…) : l'hébergeur fournit la variable d'environnement PORT ;
le serveur l'utilise et les liens d'invitation prennent l'adresse publique du site.
"""
import json
import os
import random
import socket
import sys
import threading
import time
import uuid
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

ROOT = os.path.dirname(os.path.abspath(__file__))
STATIC_FILES = {                             # seuls fichiers servis
    "/", "/index.html", "/manifest.webmanifest", "/sw.js",
    "/icons/icon-192.png", "/icons/icon-512.png", "/icons/apple-touch-icon.png", "/icons/icon-maskable-512.png",
}
CODE_LETTERS = "ABCDEFGHJKLMNPQRSTUVWXYZ"    # sans I ni O (confusion avec 1 et 0)
ONLINE_TIMEOUT = 8        # s sans nouvelles -> joueur affiché hors ligne
REMOVE_TIMEOUT = 120      # s sans nouvelles -> joueur retiré du salon
ROOM_TTL = 3 * 3600       # s d'inactivité avant suppression d'un salon
COUNTDOWN_MS = 3500       # compte à rebours avant le départ
MAX_PLAYERS = 20
MAX_ROOMS = 500           # garde-fou contre l'abus une fois en ligne

rooms = {}
lock = threading.Lock()
INVITE_BASE = ""         # ex. http://192.168.1.12:8080/ (rempli au démarrage)


def now_ms():
    return int(time.time() * 1000)


class ApiError(Exception):
    def __init__(self, status, message):
        super().__init__(message)
        self.status = status
        self.message = message


def new_code():
    while True:
        code = "".join(random.choice(CODE_LETTERS) for _ in range(4))
        if code not in rooms:
            return code


def new_player(name):
    return {
        "id": uuid.uuid4().hex,
        "name": (name or "Joueur").strip()[:20] or "Joueur",
        "joined": now_ms(),
        "seen": now_ms(),
        "in_round": False,
        "clicks": 0,
        "penalty": 0,
        "hints": 0,
        "current": None,
        "finished": False,
        "finish_time": None,
        "gave_up": False,
        "path": [],
        "wins": 0,
    }


def reset_round_state(p, in_round):
    p.update(in_round=in_round, clicks=0, penalty=0, hints=0, current=None, finished=False,
             finish_time=None, gave_up=False, path=[])


def get_room(code):
    room = rooms.get((code or "").upper())
    if not room:
        raise ApiError(404, "Salon introuvable.")
    return room


def get_player(room, pid):
    p = room["players"].get(pid)
    if not p:
        raise ApiError(403, "Tu ne fais pas partie de ce salon.")
    p["seen"] = now_ms()
    room["touched"] = now_ms()
    return p


def require_host(room, p):
    if room["host"] != p["id"]:
        raise ApiError(403, "Seul l'hôte peut faire ça.")


def is_online(p):
    return now_ms() - p["seen"] < ONLINE_TIMEOUT * 1000


def ranking_key(p):
    # Arrivés d'abord (moins de clics, puis plus rapide), puis en course, puis abandons
    if p["finished"]:
        return (0, p["clicks"] + p["penalty"], p["finish_time"])   # les indices comptent comme des clics
    if not p["gave_up"]:
        return (1, -p["clicks"], 0)
    return (2, 0, 0)


def maybe_finish_round(room):
    if room["status"] != "playing":
        return
    racers = [p for p in room["players"].values() if p["in_round"]]
    still_running = [p for p in racers if not p["finished"] and not p["gave_up"] and is_online(p)]
    if not still_running:
        end_round(room)


def end_round(room):
    room["status"] = "results"
    room["ended_at"] = now_ms()
    finishers = sorted((p for p in room["players"].values() if p["in_round"] and p["finished"]),
                       key=ranking_key)
    if finishers:
        finishers[0]["wins"] += 1


def housekeeping(room):
    """Retire les joueurs partis, change d'hôte si besoin, termine la manche si tout le monde a fini."""
    t = now_ms()
    for pid in [pid for pid, p in room["players"].items() if t - p["seen"] > REMOVE_TIMEOUT * 1000]:
        del room["players"][pid]
    if room["players"] and (room["host"] not in room["players"] or not is_online(room["players"][room["host"]])):
        online = [p for p in room["players"].values() if is_online(p)]
        if online:
            room["host"] = min(online, key=lambda p: p["joined"])["id"]
    maybe_finish_round(room)


def public_state(room, pid):
    show_paths = room["status"] == "results"
    players = []
    for p in sorted(room["players"].values(), key=lambda p: p["joined"]):
        players.append({
            "id": p["id"],
            "name": p["name"],
            "host": p["id"] == room["host"],
            "online": is_online(p),
            "inRound": p["in_round"],
            "clicks": p["clicks"],
            "penalty": p["penalty"],
            "hints": p["hints"],
            "finished": p["finished"],
            "finishTime": p["finish_time"],
            "gaveUp": p["gave_up"],
            "wins": p["wins"],
            # les chemins des autres ne sont révélés qu'après l'arrivée (pas de triche)
            "path": p["path"] if (show_paths or p["finished"] or p["id"] == pid) else [],
        })
    return {
        "code": room["code"],
        "status": room["status"],
        "round": room["round"],
        "lang": room["lang"],
        "start": room["start"],
        "target": room["target"],
        "startsAt": room["starts_at"],
        "players": players,
        "invite": f"{INVITE_BASE}?room={room['code']}" if INVITE_BASE else None,
        "you": pid,
        "serverNow": now_ms(),
    }


# ----------------------------------------------------------------- actions de l'API
def api_create(body):
    if len(rooms) >= MAX_ROOMS:
        raise ApiError(503, "Trop de salons ouverts en ce moment, réessaie dans quelques minutes.")
    p = new_player(body.get("name"))
    code = new_code()
    rooms[code] = {
        "code": code, "host": p["id"], "players": {p["id"]: p},
        "status": "lobby", "round": 0, "lang": body.get("lang") or "fr",
        "start": None, "target": None, "starts_at": None, "touched": now_ms(),
    }
    return public_state(rooms[code], p["id"])


def api_join(body):
    room = get_room(body.get("code"))
    if len(room["players"]) >= MAX_PLAYERS:
        raise ApiError(409, "Le salon est plein.")
    p = new_player(body.get("name"))
    room["players"][p["id"]] = p
    room["touched"] = now_ms()
    return public_state(room, p["id"])


def api_start(body):
    room = get_room(body.get("code"))
    p = get_player(room, body.get("playerId"))
    require_host(room, p)
    if room["status"] == "playing":
        raise ApiError(409, "Une manche est déjà en cours.")
    start, target = (body.get("start") or "").strip(), (body.get("target") or "").strip()
    if not start or not target:
        raise ApiError(400, "Départ et arrivée obligatoires.")
    room.update(status="playing", round=room["round"] + 1, start=start, target=target,
                lang=body.get("lang") or room["lang"], starts_at=now_ms() + COUNTDOWN_MS)
    for q in room["players"].values():
        reset_round_state(q, in_round=is_online(q))
    return public_state(room, p["id"])


def api_progress(body):
    room = get_room(body.get("code"))
    p = get_player(room, body.get("playerId"))
    if room["status"] == "playing" and p["in_round"] and body.get("round") == room["round"] \
            and not p["finished"] and not p["gave_up"]:
        p["clicks"] = int(body.get("clicks") or 0)
        p["penalty"] = max(p["penalty"], int(body.get("penalty") or 0))
        p["hints"] = max(p["hints"], int(body.get("hints") or 0))
        p["current"] = body.get("current")
        p["path"] = list(body.get("path") or [])[:500]
        if body.get("finished"):
            p["finished"] = True
            p["finish_time"] = max(0, now_ms() - room["starts_at"])   # chrono mesuré par le serveur
        elif body.get("gaveUp"):
            p["gave_up"] = True
        maybe_finish_round(room)
    return public_state(room, p["id"])


def api_end(body):
    room = get_room(body.get("code"))
    p = get_player(room, body.get("playerId"))
    require_host(room, p)
    if room["status"] == "playing":
        end_round(room)
    return public_state(room, p["id"])


def api_leave(body):
    room = rooms.get((body.get("code") or "").upper())
    if room and body.get("playerId") in room["players"]:
        del room["players"][body["playerId"]]
        if not room["players"]:
            del rooms[room["code"]]
        else:
            housekeeping(room)
    return {"ok": True}


POST_ACTIONS = {
    "/api/create": api_create, "/api/join": api_join, "/api/start": api_start,
    "/api/progress": api_progress, "/api/end": api_end, "/api/leave": api_leave,
}


class Handler(SimpleHTTPRequestHandler):
    extensions_map = {**SimpleHTTPRequestHandler.extensions_map,
                      ".webmanifest": "application/manifest+json", ".js": "text/javascript"}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=ROOT, **kwargs)

    def log_message(self, fmt, *args):
        if not self.path.startswith("/api/"):
            super().log_message(fmt, *args)

    def send_json(self, status, data):
        raw = json.dumps(data).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self):
        url = urlparse(self.path)
        if url.path == "/api/room":
            q = parse_qs(url.query)
            try:
                with lock:
                    room = get_room(q.get("code", [""])[0])
                    get_player(room, q.get("playerId", [""])[0])
                    housekeeping(room)
                    data = public_state(room, q["playerId"][0])
                self.send_json(200, data)
            except ApiError as e:
                self.send_json(e.status, {"error": e.message})
            return
        if url.path == "/api/ping":
            self.send_json(200, {"ok": True})
            return
        if url.path not in STATIC_FILES:
            self.send_error(404)
            return
        super().do_GET()

    def do_POST(self):
        action = POST_ACTIONS.get(urlparse(self.path).path)
        if not action:
            self.send_json(404, {"error": "Action inconnue."})
            return
        try:
            length = min(int(self.headers.get("Content-Length") or 0), 100_000)
            body = json.loads(self.rfile.read(length) or b"{}")
            with lock:
                data = action(body)
            self.send_json(200, data)
        except ApiError as e:
            self.send_json(e.status, {"error": e.message})
        except (ValueError, TypeError):
            self.send_json(400, {"error": "Requête invalide."})


def cleanup_loop():
    while True:
        time.sleep(60)
        with lock:
            for code in [c for c, r in rooms.items() if now_ms() - r["touched"] > ROOM_TTL * 1000]:
                del rooms[code]


def lan_ip():
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("10.255.255.255", 1))   # aucun paquet envoyé : sert juste à choisir l'interface
            return s.getsockname()[0]
    except OSError:
        return None


def main():
    global INVITE_BASE
    threading.Thread(target=cleanup_loop, daemon=True).start()
    if os.environ.get("PORT"):
        # Hébergé en ligne : port imposé par l'hébergeur ; les invitations utilisent
        # l'adresse du site telle que le navigateur la voit (géré côté page).
        port = int(os.environ["PORT"])
        server = ThreadingHTTPServer(("0.0.0.0", port), Handler)
        print(f"Wiki Click est en ligne (port {port}).", flush=True)
        server.serve_forever()
        return
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8080
    server = None
    for candidate in range(port, port + 20):
        try:
            server = ThreadingHTTPServer(("0.0.0.0", candidate), Handler)
            break
        except OSError:
            print(f"Le port {candidate} est déjà utilisé, j'essaie le suivant…")
    if server is None:
        sys.exit(f"Aucun port libre entre {port} et {port + 19}. Arrête les autres serveurs puis relance.")
    port = candidate
    ip = lan_ip()
    if ip:
        INVITE_BASE = f"http://{ip}:{port}/"
    print("Wiki Click est lancé !")
    print(f"  Sur cet ordinateur :          http://localhost:{port}")
    if ip:
        print(f"  Pour les autres (même Wi-Fi) : http://{ip}:{port}")
    print("Ctrl+C pour arrêter.")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nServeur arrêté.")


if __name__ == "__main__":
    main()
