FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt && useradd --create-home appuser
COPY datapulse/ datapulse/
COPY .streamlit/config.toml .streamlit/config.toml
COPY streamlit_app.py .
USER appuser
EXPOSE 8501
HEALTHCHECK CMD python -c "from urllib.request import urlopen; urlopen('http://localhost:8501/_stcore/health', timeout=5)"
CMD ["streamlit","run","streamlit_app.py","--server.address=0.0.0.0","--server.headless=true"]
