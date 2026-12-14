# Bot container: python:3.12-slim — a small official Python image
FROM python:3.12-slim
WORKDIR /app
# Copy requirements first: when only the code changes, the dependency layer comes from cache (fast builds)
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY app ./app
COPY data ./data
COPY scripts ./scripts
COPY main.py admin.py ./
ENV PYTHONUNBUFFERED=1
EXPOSE 8000
CMD ["python", "main.py"]
