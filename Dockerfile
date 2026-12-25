FROM python:3.12-slim
WORKDIR /app
COPY tankfx.js hangar.js tanks.css shell.js shell.css ./
COPY server.py carball.py tankarena.py halloffame.py rumble.py rumble.html rumble-party.js rumble-party.css rumble-stage.js rumble-venues.png rumble-chai.png rumble-city.png rumble-fighters.png hub.html deathrace.py deathrace.html deathrace.css deathrace.js circuit.js display.js carball.html tanks.html lab.css ./
ENV DATA_FILE=/data/scores.json
VOLUME ["/data"]
EXPOSE 8001
CMD ["python", "server.py"]
