"""Minimal real-time multiplayer ice hockey server.

Install: pip install flask flask-socketio
Run: python app.py
Socket.IO events: join {room, name}, move {x, y, angle}, hit
"""

import math
import threading
import time

from flask import Flask, request
from flask_socketio import SocketIO, emit, join_room

app = Flask(__name__)
app.config["SECRET_KEY"] = "hockey-game"
socketio = SocketIO(app, cors_allowed_origins="*")

WIDTH, HEIGHT = 1000, 600
PLAYER_RADIUS, PUCK_RADIUS = 18, 9
GOAL_SIZE = 150
rooms = {}
player_rooms = {}
lock = threading.RLock()


def make_game():
	return {
		"players": {},
		"puck": {"x": WIDTH / 2, "y": HEIGHT / 2, "vx": 0.0, "vy": 0.0},
		"score": {"blue": 0, "red": 0},
	}


def state(game):
	return {
		"width": WIDTH,
		"height": HEIGHT,
		"goal_size": GOAL_SIZE,
		"players": {sid: dict(player) for sid, player in game["players"].items()},
		"puck": dict(game["puck"]),
		"score": dict(game["score"]),
	}


def broadcast(room):
	if room in rooms:
		socketio.emit("state", state(rooms[room]), to=room)


@app.get("/")
def index():
	return {"game": "multiplayer ice hockey", "socketio": True}


@socketio.on("join")
def on_join(data=None):
	data = data if isinstance(data, dict) else {}
	room = str(data.get("room", "rink")).strip()[:40] or "rink"
	name = str(data.get("name", "Player")).strip()[:20] or "Player"
	with lock:
		old_room = player_rooms.get(request.sid)
		if old_room:
			old = rooms.get(old_room)
			if old:
				old["players"].pop(request.sid, None)
				if not old["players"]:
					rooms.pop(old_room, None)
				else:
					broadcast(old_room)
		game = rooms.setdefault(room, make_game())
		blue_count = sum(p["side"] == "blue" for p in game["players"].values())
		red_count = len(game["players"]) - blue_count
		side = "blue" if blue_count <= red_count else "red"
		game["players"][request.sid] = {
			"name": name,
			"side": side,
			"x": WIDTH * (0.25 if side == "blue" else 0.75),
			"y": HEIGHT / 2,
			"angle": 0.0,
		}
		player_rooms[request.sid] = room
		join_room(room)
		emit("joined", {"id": request.sid, "room": room, "side": side, "state": state(game)})
		broadcast(room)


@socketio.on("move")
def on_move(data=None):
	data = data if isinstance(data, dict) else {}
	with lock:
		room = player_rooms.get(request.sid)
		game = rooms.get(room)
		if not game or request.sid not in game["players"]:
			return
		player = game["players"][request.sid]
		try:
			x = float(data.get("x", player["x"]))
			y = float(data.get("y", player["y"]))
			angle = float(data.get("angle", player["angle"]))
		except (TypeError, ValueError):
			return
		if not all(math.isfinite(v) for v in (x, y, angle)):
			return
		player.update(
			x=max(PLAYER_RADIUS, min(WIDTH - PLAYER_RADIUS, x)),
			y=max(PLAYER_RADIUS, min(HEIGHT - PLAYER_RADIUS, y)),
			angle=angle % (2 * math.pi),
		)
		broadcast(room)


@socketio.on("hit")
def on_hit(_data=None):
	with lock:
		room = player_rooms.get(request.sid)
		game = rooms.get(room)
		if not game or request.sid not in game["players"]:
			return
		player, puck = game["players"][request.sid], game["puck"]
		dx, dy = puck["x"] - player["x"], puck["y"] - player["y"]
		distance = math.hypot(dx, dy)
		if distance <= PLAYER_RADIUS + PUCK_RADIUS + 24:
			direction = player["angle"] if distance < 0.001 else math.atan2(dy, dx)
			puck["vx"], puck["vy"] = math.cos(direction) * 520, math.sin(direction) * 520
			broadcast(room)


@socketio.on("disconnect")
def on_disconnect():
	with lock:
		room = player_rooms.pop(request.sid, None)
		game = rooms.get(room)
		if game:
			game["players"].pop(request.sid, None)
			if not game["players"]:
				rooms.pop(room, None)
			else:
				broadcast(room)


def game_loop():
	previous = time.monotonic()
	while True:
		socketio.sleep(1 / 30)
		now = time.monotonic()
		dt, previous = min(now - previous, 0.05), now
		with lock:
			for room, game in list(rooms.items()):
				puck = game["puck"]
				puck["x"] += puck["vx"] * dt
				puck["y"] += puck["vy"] * dt
				puck["vx"] *= 0.992
				puck["vy"] *= 0.992
				if puck["y"] < PUCK_RADIUS or puck["y"] > HEIGHT - PUCK_RADIUS:
					puck["y"] = max(PUCK_RADIUS, min(HEIGHT - PUCK_RADIUS, puck["y"]))
					puck["vy"] *= -0.8
				if puck["x"] < 0 or puck["x"] > WIDTH:
					if abs(puck["y"] - HEIGHT / 2) <= GOAL_SIZE / 2:
						game["score"]["red" if puck["x"] < 0 else "blue"] += 1
						puck.update(x=WIDTH / 2, y=HEIGHT / 2, vx=0.0, vy=0.0)
					else:
						puck["x"] = max(PUCK_RADIUS, min(WIDTH - PUCK_RADIUS, puck["x"]))
						puck["vx"] *= -0.8
				if abs(puck["vx"]) + abs(puck["vy"]) > 1:
					broadcast(room)


socketio.start_background_task(game_loop)

if __name__ == "__main__":
	socketio.run(app, host="0.0.0.0", port=5000, debug=False)
