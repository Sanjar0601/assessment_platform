FROM python:3.13-slim

# Create a non-root user
RUN useradd -u 1000 -m -s /bin/sh runner

WORKDIR /app

COPY runner.py .

# No extra pip packages — intentional, per SPEC section 7
USER 1000

ENTRYPOINT ["python", "runner.py"]
