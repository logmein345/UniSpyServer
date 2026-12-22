# Use the official Python image from the Docker Hub
FROM python:3.12-slim

# Set the working directory in the container
WORKDIR /unispy-server

# Copy the requirements file into the container
COPY src/requirements.txt .

# Install the dependencies
COPY .github/security/pip-bootstrap.txt /tmp/pip-bootstrap.txt
COPY .github/security/python-denylist.txt /tmp/python-denylist.txt
RUN pip install --no-cache-dir --require-hashes --only-binary=:all: --no-deps -r /tmp/pip-bootstrap.txt \
    && PIP_CONSTRAINT=/tmp/python-denylist.txt pip install --no-cache-dir --uploaded-prior-to=P7D -r requirements.txt

RUN apt update
RUN apt install -y curl