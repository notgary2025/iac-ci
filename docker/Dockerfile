FROM public.ecr.aws/lambda/python:3.12

# Install git for shallow clone operations
RUN dnf install -y git && dnf clean all

COPY requirements.txt ${LAMBDA_TASK_ROOT}/
RUN pip install --no-cache-dir -r ${LAMBDA_TASK_ROOT}/requirements.txt

COPY src/ ${LAMBDA_TASK_ROOT}/src/

# Default handler — overridden per-Lambda via image_config.command
CMD ["src.webhook.handler.handler"]
