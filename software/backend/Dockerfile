FROM python:3.12-slim
WORKDIR /app
COPY *.py /app/
COPY reply_policy.json personas.json bot_routes.json /app/
COPY bot_prompts /app/bot_prompts
USER 10001:10001
EXPOSE 6006
CMD ["python", "cloud_backend.py"]
