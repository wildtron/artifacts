# The Python part of the tests runs here: Python 3.15, git, and pyte for the fake screen.
FROM python:3.15-slim
RUN apt-get update && apt-get install -y --no-install-recommends git procps && rm -rf /var/lib/apt/lists/* \
 && pip install --no-cache-dir pyte==0.8.2
