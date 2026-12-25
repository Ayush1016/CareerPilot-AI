FROM public.ecr.aws/lambda/python:3.13

COPY requirements.txt ${LAMBDA_TASK_ROOT}/
RUN pip install --no-cache-dir -r ${LAMBDA_TASK_ROOT}/requirements.txt mangum "psycopg[binary]>=3.2.0"

COPY app ${LAMBDA_TASK_ROOT}/app
COPY static ${LAMBDA_TASK_ROOT}/static

CMD ["app.lambda_handler.handler"]
