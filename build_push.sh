#!/bin/bash
set -e

# Build FastAPI image
docker build --build-arg START_SCRIPT=start-fastapi.sh -t localhost:5001/langchain-project-fastapi:latest .
docker push localhost:5001/langchain-project-fastapi:latest

# Build Chatbot image
docker build --build-arg START_SCRIPT=start-chatbot.sh -t localhost:5001/langchain-project-chatbot:latest .
docker push localhost:5001/langchain-project-chatbot:latest

