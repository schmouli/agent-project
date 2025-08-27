# Use an official Python runtime as a parent image
FROM python:3.12-slim

# Set the working directory in the container
WORKDIR /app

# Copy the current directory contents into the container
COPY . /app

# Install dependencies
RUN pip install --no-cache-dir -r requirements.txt

# Make start scripts executable
COPY start-fastapi.sh start-chatbot.sh /app/
RUN chmod +x /app/start-fastapi.sh /app/start-chatbot.sh

# Default to FastAPI start script
ARG START_SCRIPT=start-fastapi.sh
ENV START_SCRIPT=${START_SCRIPT}

# Expose the port
EXPOSE 8000

# Use the start script specified by build arg
CMD ["/bin/bash", "-c", "/app/${START_SCRIPT}"]