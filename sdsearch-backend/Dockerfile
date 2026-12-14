FROM public.ecr.aws/lambda/python:3.12@sha256:f87af9e03f13ef8dd0bfb29c4b24841029e59143db182e814172891718ef6516
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 HOME=/tmp XDG_CACHE_HOME=/tmp/cache
COPY requirements.txt .
RUN pip install --no-cache-dir --only-binary=:all: --target "${LAMBDA_TASK_ROOT}" -r requirements.txt \
    && python -c "import redis, upstash_redis"
COPY app/ ${LAMBDA_TASK_ROOT}/app/
COPY resources/seed_urls.txt ${LAMBDA_TASK_ROOT}/resources/seed_urls.txt
CMD ["app.handlers.api_lambda_handler.handler"]
