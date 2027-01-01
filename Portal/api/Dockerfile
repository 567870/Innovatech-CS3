FROM python:3.12-slim

WORKDIR /app
COPY Portal/api/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY Portal/api/app.py .
COPY Scripts/lifecycle.py /app/Scripts/lifecycle.py
COPY Scripts/role_matrix.json /app/Scripts/role_matrix.json

# Run as non-root user for container security (Zero Trust)
RUN useradd --create-home --uid 10001 appuser
USER appuser

EXPOSE 5000
CMD ["gunicorn", "-w", "1", "--threads", "4", "-b", "0.0.0.0:5000", "app:app"]
