FROM python:3.12-slim
WORKDIR /app
COPY tankfx.js hangar.js tanks.css shell.js shell.css ./
COPY server.py carball.py tankarena.py halloffame.py rumble.py rumble.html hub.html deathrace.py deathrace.html deathrace.css deathrace.js circuit.js display.js carball.html tanks.html lab.css ./
ENV DATA_FILE=/data/scores.json
VOLUME ["/data"]
EXPOSE 8000
CMD ["python", "server.py"]
