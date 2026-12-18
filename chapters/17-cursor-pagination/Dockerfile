# App wali VM ke liye image. Fleet par app uvicorn se host par
# --workers 2 ke saath chalti hai; ye Dockerfile viewer ke liye
# wahi code container mein chalane ka tareeqa hai.
FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "2"]
