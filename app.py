import os
from flask import Flask, request
from flask_socketio import SocketIO, emit
import random
import threading
import time


app = Flask(__name__)
socketio = SocketIO(app)
players = {}
game_state = {
	"leftY": 228, "rightY": 228, "leftScore": 0, "rightScore": 0,
	"winner": "", "serveTimer": 0,
	"ball": {"x": 450, "y": 280, "radius": 8, "vx": 350, "vy": 90},
}
player_inputs = {1: 0, 2: 0}
game_lock = threading.Lock()

PAGE = r"""<!doctype html>
<html lang="cs">
<head>
	<meta charset="utf-8">
	<meta name="viewport" content="width=device-width, initial-scale=1">
	<title>Neon Pong — dva hráči</title>
	<style>
		:root { color-scheme: dark; font-family: system-ui, sans-serif; background: #080b14; color: #f3f6ff; }
		* { box-sizing: border-box; }
		body { min-height: 100vh; margin: 0; display: grid; place-items: center; padding: 28px 18px;
			background: radial-gradient(ellipse at 50% 0%, #172443 0%, #0b1020 48%, #080b14 82%); }
		main { width: min(100%, 980px); }
		header { display: flex; justify-content: space-between; align-items: end; gap: 20px; margin: 0 2px 18px; }
		.eyebrow { margin: 0 0 7px; color: #86a0d4; font-size: .72rem; font-weight: 800; letter-spacing: .2em; text-transform: uppercase; }
		h1 { margin: 0; font-size: clamp(1.7rem, 5vw, 2.6rem); letter-spacing: -.055em; }
		.target { color: #98a5c2; font-size: .88rem; white-space: nowrap; }
		.board { overflow: hidden; border: 1px solid #293754; border-radius: 20px; background: #0c1323;
			box-shadow: 0 24px 80px #0008, 0 0 50px #3856a01c; }
		canvas { display: block; width: 100%; height: auto; aspect-ratio: 900 / 560; }
		.controls { display: grid; grid-template-columns: 1fr auto 1fr; align-items: center; gap: 16px;
			padding: 17px 22px; color: #aab6d0; font-size: .85rem; }
		.player { display: flex; align-items: center; gap: 10px; }
		.right { justify-content: end; text-align: right; }
		.dot { width: 9px; height: 9px; flex: 0 0 auto; border-radius: 50%; }
		.blue { background: #58a6ff; box-shadow: 0 0 14px #58a6ff; }
		.pink { background: #ff5dc8; box-shadow: 0 0 14px #ff5dc8; }
		.keys { display: flex; gap: 5px; }
		.middle { display: grid; justify-items: center; gap: 7px; color: #7886a5; font-size: .72rem; }
		kbd { min-width: 25px; padding: 4px 7px; border: 1px solid #394663; border-bottom-width: 2px;
			border-radius: 6px; color: #e2e9fa; background: #171f33; font: 700 .73rem ui-monospace, monospace; text-align: center; }
		@media (max-width: 620px) {
			header { align-items: start; }
			.controls { grid-template-columns: 1fr 1fr; gap: 13px 8px; padding: 15px; font-size: .76rem; }
			.middle { grid-column: 1 / -1; grid-row: 2; }
			.keys { gap: 3px; }
			kbd { min-width: 22px; padding: 4px 5px; }
		}
	</style>
</head>
<body>
	<main>
		<header>
			<div><p class="eyebrow">Lokální hra · 2 hráči</p><h1>Neon Pong</h1></div>
			<div class="target">Vítězí hráč, který první získá <strong>7 bodů</strong></div>
		</header>
		<section class="board" aria-label="Herní plocha Pong">
			<canvas id="game" width="900" height="560" aria-label="Hra Pong"></canvas>
			<div class="controls">
				<div class="player"><span class="dot blue"></span><span>Hráč 1</span><span class="keys"><kbd>W</kbd><kbd>S</kbd></span></div>
				<div class="middle"><span>POHYB</span><span>První do 7 bodů</span></div>
				<div class="player right"><span class="keys"><kbd>↑</kbd><kbd>↓</kbd></span><span>Hráč 2</span><span class="dot pink"></span></div>
			</div>
		</section>
	</main>
	<script>
	</script>
	<script src="https://cdn.socket.io/4.7.5/socket.io.min.js"></script>
	<script>
		(() => {
			const socket = io();
			let playerNumber = 0;
			let playerInputs = { 1: 0, 2: 0 };
			let lastState = null;
			socket.on("player_assignment", (data) => {
				playerNumber = data.player;
				document.querySelector(".eyebrow").textContent = `Lokální hra · Hráč ${playerNumber}`;
			});
			socket.on("player_input", (data) => { playerInputs[data.player] = data.direction; });
			socket.on("game_state", (state) => { lastState = state; });
			const canvas = document.getElementById("game");
			const ctx = canvas.getContext("2d");
			const W = canvas.width, H = canvas.height;
			const paddle = { width: 12, height: 104, speed: 440 };
			const game = {
				leftY: H / 2 - paddle.height / 2, rightY: H / 2 - paddle.height / 2,
				leftScore: 0, rightScore: 0, winner: "", serveTimer: 0,
				ball: { x: W / 2, y: H / 2, radius: 8, vx: 350, vy: 90 }
			};

			function applyState(state) {
				if (!state) return;
				Object.assign(game, state);
				Object.assign(game.ball, state.ball);
			}

			function draw() {
				ctx.clearRect(0, 0, W, H);
				const bg = ctx.createLinearGradient(0, 0, W, H);
				bg.addColorStop(0, "#111b31"); bg.addColorStop(1, "#0a1020");
				ctx.fillStyle = bg; ctx.fillRect(0, 0, W, H);
				ctx.strokeStyle = "#ffffff18"; ctx.lineWidth = 2; ctx.setLineDash([8, 12]);
				ctx.beginPath(); ctx.moveTo(W / 2, 20); ctx.lineTo(W / 2, H - 20); ctx.stroke(); ctx.setLineDash([]);

				ctx.textAlign = "center"; ctx.textBaseline = "middle"; ctx.fillStyle = "#eaf0ff";
				ctx.font = "700 72px ui-monospace, monospace"; ctx.globalAlpha = 0.88;
				ctx.fillText(game.leftScore, W * 0.25, 86); ctx.fillText(game.rightScore, W * 0.75, 86); ctx.globalAlpha = 1;
				ctx.shadowBlur = 20; ctx.shadowColor = "#58a6ff"; ctx.fillStyle = "#58a6ff";
				ctx.beginPath(); ctx.roundRect(44, game.leftY, paddle.width, paddle.height, 7); ctx.fill();
				ctx.shadowColor = "#ff5dc8"; ctx.fillStyle = "#ff5dc8";
				ctx.beginPath(); ctx.roundRect(W - 44 - paddle.width, game.rightY, paddle.width, paddle.height, 7); ctx.fill();
				ctx.beginPath(); ctx.arc(game.ball.x, game.ball.y, game.ball.radius, 0, Math.PI * 2);
				ctx.shadowBlur = 22; ctx.shadowColor = "#fff"; ctx.fillStyle = "#fff"; ctx.fill(); ctx.shadowBlur = 0;

				if (game.winner || game.serveTimer > 0) {
					ctx.fillStyle = "#080b14a8"; ctx.fillRect(0, 0, W, H); ctx.fillStyle = "#f3f6ff";
					ctx.font = "800 30px system-ui, sans-serif";
					const title = game.winner ? `${game.winner} vyhrává!` : "Připrav se!";
					ctx.fillText(title, W / 2, H / 2 - 12); ctx.fillStyle = "#aab6d0";
					ctx.font = "500 15px system-ui, sans-serif";
					const subtitle = game.winner ? "Nová hra: Enter" : "";
					if (subtitle) ctx.fillText(subtitle, W / 2, H / 2 + 25);
				}
			}

			let previousTime = 0;
			function frame(time) {
				const dt = Math.min((time - previousTime) / 1000 || 0, 1 / 30);
				previousTime = time; applyState(lastState); draw(); requestAnimationFrame(frame);
			}
			window.addEventListener("keydown", (event) => {
				const key = event.key.toLowerCase();
				if (["arrowup", "arrowdown"].includes(key)) event.preventDefault();
				if (key === "enter" && game.winner) socket.emit("restart_game");
				if ((key === "w" || key === "s" || key === "arrowup" || key === "arrowdown") && playerNumber)
					socket.emit("player_input", { direction: key === "w" || key === "arrowup" ? -1 : 1, pressed: true });
			});
			window.addEventListener("keyup", (event) => {
				const key = event.key.toLowerCase();
				if ((key === "w" || key === "s" || key === "arrowup" || key === "arrowdown") && playerNumber)
					socket.emit("player_input", { direction: key === "w" || key === "arrowup" ? -1 : 1, pressed: false });
			});
			window.addEventListener("blur", () => {
				if (playerNumber) socket.emit("player_input", { direction: 0, pressed: false });
			});
			requestAnimationFrame(frame);
		})();
	</script>
</body>
</html>"""


@app.get("/")
def index():
		return PAGE


@socketio.on("connect")
def assign_player():
		used = set(players.values())
		player = next((number for number in (1, 2) if number not in used), None)
		if player is None:
			return False
		players[request.sid] = player
		emit("player_assignment", {"player": player})
		emit("game_state", game_state)


@socketio.on("player_input")
def relay_player_input(data):
		player = players.get(request.sid)
		if player is None:
			return
		direction = data.get("direction")
		if direction not in (-1, 1):
			direction = 0
		with game_lock:
			player_inputs[player] = direction
		emit("player_input", {"player": player, "direction": direction}, broadcast=True)


@socketio.on("restart_game")
def restart_game():
	if players.get(request.sid) not in (1, 2) or not game_state["winner"]:
		return
	with game_lock:
		game_state.update(leftY=228, rightY=228, leftScore=0, rightScore=0, winner="", serveTimer=0.8)
		game_state["ball"].update(x=450, y=280, vx=350 * random.choice((-1, 1)), vy=random.uniform(-90, 90))
		socketio.emit("game_state", game_state)


@socketio.on("disconnect")
def release_player():
		player = players.pop(request.sid, None)
		if player:
			with game_lock:
				player_inputs[player] = 0
			emit("player_input", {"player": player, "direction": 0}, broadcast=True)


def run_game():
	previous = time.monotonic()
	while True:
		time.sleep(1 / 60)
		now = time.monotonic()
		dt = min(now - previous, 1 / 30)
		previous = now
		with game_lock:
			if not game_state["winner"]:
				game_state["leftY"] = max(16, min(440, game_state["leftY"] + player_inputs[1] * 440 * dt))
				game_state["rightY"] = max(16, min(440, game_state["rightY"] + player_inputs[2] * 440 * dt))
				if game_state["serveTimer"] > 0:
					game_state["serveTimer"] = max(0, game_state["serveTimer"] - dt)
				else:
					ball = game_state["ball"]
					ball["x"] += ball["vx"] * dt
					ball["y"] += ball["vy"] * dt
					if ball["y"] - 8 <= 12 or ball["y"] + 8 >= 548:
						ball["vy"] *= -1
						ball["y"] = max(20, min(540, ball["y"]))
					for side, x, paddle_y, direction in (("left", 44, game_state["leftY"], 1), ("right", 844, game_state["rightY"], -1)):
						if ball["vx"] * direction < 0 and x <= ball["x"] <= x + 20 and paddle_y <= ball["y"] + 8 and ball["y"] - 8 <= paddle_y + 104:
							offset = (ball["y"] - (paddle_y + 52)) / 52
							speed = min(650, (ball["vx"] ** 2 + ball["vy"] ** 2) ** 0.5 * 1.06)
							angle = offset * 0.95
							ball["vx"], ball["vy"] = direction * abs(__import__("math").cos(angle) * speed), __import__("math").sin(angle) * speed
							ball["x"] = x + 20 if side == "left" else x - 8
					if ball["x"] < -8 or ball["x"] > 908:
						side = "left" if ball["x"] > 908 else "right"
						key = "leftScore" if side == "left" else "rightScore"
						game_state[key] += 1
						if game_state[key] == 7:
							game_state["winner"] = "Hráč 1" if side == "left" else "Hráč 2"
							ball["vx"] = ball["vy"] = 0
						else:
							ball.update(x=450, y=280, vx=350 if side == "left" else -350, vy=random.uniform(-90, 90))
							game_state["serveTimer"] = 0.8
			socketio.emit("game_state", game_state)


if __name__ == "__main__":
		threading.Thread(target=run_game, daemon=True).start()
		socketio.run(app, host="0.0.0.0", port=int(os.environ.get("PORT", "5000")), debug=False)

		players[request.sid] = player
		emit("player_assignment", {"player": player})
		emit("game_state", game_state)


@socketio.on("player_input")
def relay_player_input(data):
		player = players.get(request.sid)
		if player is None:
			return
		direction = data.get("direction")
		if direction not in (-1, 1):
			direction = 0
		with game_lock:
			player_inputs[player] = direction
		emit("player_input", {"player": player, "direction": direction}, broadcast=True)


@socketio.on("restart_game")
def restart_game():
	if players.get(request.sid) not in (1, 2) or not game_state["winner"]:
		return
	with game_lock:
		game_state.update(leftY=228, rightY=228, leftScore=0, rightScore=0, winner="", serveTimer=0.8)
		game_state["ball"].update(x=450, y=280, vx=350 * random.choice((-1, 1)), vy=random.uniform(-90, 90))
		socketio.emit("game_state", game_state)


@socketio.on("disconnect")
def release_player():
		player = players.pop(request.sid, None)
		if player:
			with game_lock:
				player_inputs[player] = 0
			emit("player_input", {"player": player, "direction": 0}, broadcast=True)


def run_game():
	previous = time.monotonic()
	while True:
		time.sleep(1 / 60)
		now = time.monotonic()
		dt = min(now - previous, 1 / 30)
		previous = now
		with game_lock:
			if not game_state["winner"]:
				game_state["leftY"] = max(16, min(440, game_state["leftY"] + player_inputs[1] * 440 * dt))
				game_state["rightY"] = max(16, min(440, game_state["rightY"] + player_inputs[2] * 440 * dt))
				if game_state["serveTimer"] > 0:
					game_state["serveTimer"] = max(0, game_state["serveTimer"] - dt)
				else:
					ball = game_state["ball"]
					ball["x"] += ball["vx"] * dt
					ball["y"] += ball["vy"] * dt
					if ball["y"] - 8 <= 12 or ball["y"] + 8 >= 548:
						ball["vy"] *= -1
						ball["y"] = max(20, min(540, ball["y"]))
					for side, x, paddle_y, direction in (("left", 44, game_state["leftY"], 1), ("right", 844, game_state["rightY"], -1)):
						if ball["vx"] * direction < 0 and x <= ball["x"] <= x + 20 and paddle_y <= ball["y"] + 8 and ball["y"] - 8 <= paddle_y + 104:
							offset = (ball["y"] - (paddle_y + 52)) / 52
							speed = min(650, (ball["vx"] ** 2 + ball["vy"] ** 2) ** 0.5 * 1.06)
							angle = offset * 0.95
							ball["vx"], ball["vy"] = direction * abs(__import__("math").cos(angle) * speed), __import__("math").sin(angle) * speed
							ball["x"] = x + 20 if side == "left" else x - 8
					if ball["x"] < -8 or ball["x"] > 908:
						side = "left" if ball["x"] > 908 else "right"
						key = "leftScore" if side == "left" else "rightScore"
						game_state[key] += 1
						if game_state[key] == 7:
							game_state["winner"] = "Hráč 1" if side == "left" else "Hráč 2"
							ball["vx"] = ball["vy"] = 0
						else:
							ball.update(x=450, y=280, vx=350 if side == "left" else -350, vy=random.uniform(-90, 90))
							game_state["serveTimer"] = 0.8
			socketio.emit("game_state", game_state)


if __name__ == "__main__":
		threading.Thread(target=run_game, daemon=True).start()
		socketio.run(app, host="0.0.0.0", port=int(os.environ.get("PORT", "5000")), debug=False)
