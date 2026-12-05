FROM python:3.12-slim

WORKDIR /app
COPY server.py game.py ./
COPY web ./web
COPY audio ./audio
RUN mkdir -p /app/data

ENV APPLE_TOWN_PUBLIC=1
ENV PYTHONUNBUFFERED=1
EXPOSE 8000

CMD ["python", "-E", "server.py"]
