FROM python:3.12-slim
WORKDIR /app
# Keep the same bounded, wheel-only installer as the queue worker.
ENV PIP_DEFAULT_TIMEOUT=120 \
    PIP_RETRIES=5 \
    PIP_DISABLE_PIP_VERSION_CHECK=1
COPY pyproject.toml .
COPY requirements.lock .
COPY app ./app
RUN python -m pip install --no-cache-dir --upgrade "pip==26.3" \
    && python -m pip install --no-cache-dir --only-binary=:all: -c requirements.lock . \
    && python -m pip check
RUN useradd --uid 10001 --create-home vigilai
USER 10001:10001
EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]

