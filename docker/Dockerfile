# Use the official AWS Lambda Python 3.14 base image
FROM public.ecr.aws/lambda/python:3.14

# Install git for shallow clone operations
RUN dnf install -y git && dnf clean all

# Copy requirements file and install dependencies
COPY requirements.txt ./
RUN python3 -m pip install -r requirements.txt --target ${LAMBDA_TASK_ROOT}

# Copy function code
COPY src/ ${LAMBDA_TASK_ROOT}/src/

# Default handler — overridden per-Lambda via image_config.command
CMD ["src.webhook.handler.handler"]
