FROM python:3.14-slim
# Same Python minor and pinned libraries as the ia/ training environment:
# the Fog model is a joblib pickle, which is not portable across versions.
WORKDIR /app
COPY requirements.txt .
RUN --mount=type=cache,target=/root/.cache/pip pip install --timeout 300 --retries 5 -r requirements.txt
COPY *.py model_fog.joblib* ./
CMD ["python", "service.py"]
