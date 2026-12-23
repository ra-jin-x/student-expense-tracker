FROM python:3.12-slim

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app.py .

ENV PORT=5000
ENV EXPENSE_DB_PATH=/data/expenses.db
EXPOSE 5000
VOLUME ["/data"]

CMD ["waitress-serve", "--listen=0.0.0.0:5000", "app:app"]
