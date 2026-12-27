# Use the official Python image from the Docker Hub
FROM python:3.12-slim

# Set the working directory in the container
WORKDIR /unispy-server

# Copy the requirements file into the container
COPY src/requirements.txt .
COPY src/requirements-linux-x86_64-py312.lock.txt .

# Install the dependencies
COPY .github/security/pip-bootstrap.txt /tmp/pip-bootstrap.txt
COPY .github/security/python-denylist.txt /tmp/python-denylist.txt
COPY .github/security/verify_runtime_lock.py /tmp/verify_runtime_lock.py
RUN pip install --no-cache-dir --require-hashes --only-binary=:all: --no-deps -r /tmp/pip-bootstrap.txt \
    && test "$(uname -m)" = x86_64 \
    && python /tmp/verify_runtime_lock.py requirements.txt requirements-linux-x86_64-py312.lock.txt \
    && PIP_CONSTRAINT=/tmp/python-denylist.txt pip install --no-cache-dir --only-binary=:all: --require-hashes --uploaded-prior-to=P7D -r requirements-linux-x86_64-py312.lock.txt \
    && pip check

RUN apt update
RUN apt install -y curl
