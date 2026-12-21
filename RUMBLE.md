# Rooftop Rumble

Run `python -B server.py` and open `/rumble` on the Lab Games server. Restart any existing server after updating the Python files. The game uses only local assets, Canvas and the existing Python WebSocket service. It has no sound.

## Playing

Aim with the mouse, touch, ↑ / ↓ or W / S. Hold the pointer or Space to charge and release to throw. Use 1–5 for power-ups. Press T or tap React for the current fighter's four emotes and six lines. Shift + 1–4 sends an emote directly. Reactions share a 2.6-second cooldown. The browser's reduced-motion setting reduces cosmetic movement.

The server draws between explicit map votes. Random accepts the other player's explicit vote. With no explicit votes, Random draws from all six maps. Both players leaving the rematch selector unchanged keeps the current map. An explicit change from one player is enough to change venues. Geometry, targeting, power and damage stay the same everywhere.

## Implementation

- `rumble.py` owns rounds, voting, stats, turn rules, the five-second chaos window and per-room history. It sends remaining event time with snapshots. Bot searches read a copy of the board in a bounded worker pool. Only the game thread applies the result.
- `rumble-party.js` defines the roster, map sources, labels, reactions, news and results. Character slots 0–3 remain Trump, Rahul, Modi and Putin. Keep map keys, event IDs and emote order aligned with the server.
- `rumble-stage.js` draws background actors, event scenes, body poses, visual props and broadcast graphics. `rumble.html` retains the game loop, network handlers, input, collisions display and HUD. `rumble-party.css` adds responsive lobby and match styling.
- Result throws count launches, including a double as one launch. Hits and bonks count unblocked impacts on the opponent. Brick counts only include bricks actually removed. Awards use the player's recorded actions. The Hall of Fame continues to use the existing wins and bonks boards.

## Artwork

No additional assets are required. The venue atlas is a 2 × 2 grid, with Parliament and the Moon above World Summit and the beach. The city and chai street are standalone backgrounds. A new standalone 16:9 PNG can replace any atlas cell by adding its source to the preload list, setting the map's src and removing its cell, allowing its filename in server.py and copying it in Dockerfile.

The original fighter atlas is intact. Whole-sprite movement, graphic badges and Canvas effects stand in for independent limb and facial animation. For fully articulated reactions, optional replacement frames would need transparent, feet-aligned full-body PNGs at the existing crop sizes in CRITTERS. Useful sequences would be Trump's hair flutter and double thumbs-up, Rahul's wave and shrug, Modi's bow and cup lift, and Putin's raised eyebrow and jacket adjustment. The background crowd, props and animals are procedural.

Run `python -B -m unittest discover` for the offline tests.
