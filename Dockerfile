FROM python:3.12-slim
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
RUN python -m pip install --no-cache-dir pymongo==4.20.3 python-dotenv==1.2.4
COPY src/ ./src/
USER 10001:10001
CMD ["python", "-m", "src.demo_import"]
