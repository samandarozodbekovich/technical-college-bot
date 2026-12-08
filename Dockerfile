# Bot uchun konteyner: python:3.12-slim — kichik rasmiy Python obrazi
FROM python:3.12-slim
WORKDIR /app
# Avval faqat requirements: kod o'zgarsa ham kutubxonalar qatlami keshdan olinadi (tez build)
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY app ./app
COPY data ./data
COPY main.py .
ENV PYTHONUNBUFFERED=1
EXPOSE 8000
CMD ["python", "main.py"]
