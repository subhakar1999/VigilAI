FROM python:3.12-slim
WORKDIR /app
# Allow slow HTTPS package-index requests while retaining dependency constraints.
ENV PIP_DEFAULT_TIMEOUT=120 \
    PIP_RETRIES=5 \
    PIP_DISABLE_PIP_VERSION_CHECK=1
COPY pyproject.toml .
COPY requirements.lock .
COPY redteam ./redteam
RUN python -m pip install --no-cache-dir --upgrade "pip==26.3" \
    && python -m pip install --no-cache-dir --only-binary=:all: -c requirements.lock . \
    && python -m pip check
RUN useradd --uid 10001 --create-home vigilai
USER 10001:10001
ENTRYPOINT ["python", "-m", "redteam.daemon"]

