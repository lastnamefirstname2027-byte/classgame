FROM python:3.12-slim
WORKDIR /app
COPY server.py index.html game.js ./
ENV DATA_FILE=/data/scores.json
VOLUME ["/data"]
EXPOSE 8000
CMD ["python", "server.py"]