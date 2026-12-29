FROM python:3.14-slim
COPY pyluach-2.2.0-*.whl /tmp/
RUN pip install --no-index /tmp/*.whl
USER 65534:65534
