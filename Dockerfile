FROM python:3.12-slim
WORKDIR /app
COPY server.py carball.py tankarena.py hub.html index.html carball.html tanks.html game.js lab.css ./
ENV DATA_FILE=/data/scores.json
VOLUME ["/data"]
EXPOSE 8000
CMD ["python", "server.py"]