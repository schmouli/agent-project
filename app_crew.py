from dotenv import load_dotenv
load_dotenv()

import os
import asyncio
from typing import Optional
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

# CrewAI imports — adjust names if your crewai version differs
from crewai import Runtime, Agent, Tool, LLM  # hypothetical names; adjust to your crewai package
# If crewai provides an OpenAI LLM adapter, import that instead:
# from crewai.adapters.openai import OpenAI  # example

# Fallback: if your crewai doesn't include an LLM wrapper, we can call OpenAI via openai package.
import math, operator, ast

# ---------- FastAPI setup ----------
app = FastAPI()
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ---------- Request model ----------
class QuestionRequest(BaseModel):
    question: str

# ---------- Safe math evaluator ----------
# Very small safe evaluator that supports + - * / ** % and parentheses and numeric literals
ALLOWED_NODES = {
    "Expression", "BinOp", "UnaryOp", "Num", "Load", "Add", "Sub", "Mult", "Div",
    "Pow", "Mod", "UAdd", "USub", "Constant", "Tuple", "List", "FloorDiv",
}

def safe_eval(expr: str) -> str:
    """
    Evaluate numeric expressions safely using ast.
    Returns result as string or raises ValueError.
    """
    try:
        node = ast.parse(expr, mode="eval")
    except Exception as e:
        raise ValueError("Invalid expression")

    for n in ast.walk(node):
        name = type(n).__name__
        if name not in ALLOWED_NODES:
            raise ValueError(f"Disallowed expression element: {name}")

    # Evaluate using Python's eval in restricted globals
    try:
        result = eval(compile(node, filename="<ast>", mode="eval"), {"__builtins__": {}}, {})
    except Exception as e:
        raise ValueError("Error evaluating expression")
    return str(result)

# ---------- Wikipedia helper ----------
# Use 'wikipedia' package (pip install wikipedia)
try:
    import wikipedia
except Exception:
    wikipedia = None

def wiki_search(query: str) -> str:
    if wikipedia is None:
        return "Wikipedia package not installed."
    try:
        page = wikipedia.summary(query, sentences=3)
        return page
    except Exception as e:
        return f"Wikipedia lookup error: {e}"

# ---------- CrewAI runtime, LLM, tools, agent ----------
# Note: The crewai API surface varies by version. The following is a reasonably generic pattern.
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY") or os.getenv("OPENAI_API_KEY") or os.getenv("OPENAI_API_KEY")
if not OPENAI_API_KEY and os.getenv("OPENAI_API_KEY") is None:
    # try older OPENAI env name
    OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")

# Create LLM config via crewai's LLM wrapper or a minimal wrapper
# Replace this with the actual LLM adapter you have in crewai.
llm = LLM(model="gpt-3.5-turbo", temperature=0, api_key=OPENAI_API_KEY)

# Create Tools
def math_tool_fn(input_text: str) -> str:
    # Accept input_text containing a math expression
    try:
        return safe_eval(input_text)
    except ValueError as e:
        return f"Math tool error: {e}"

math_tool = Tool(
    name="llm-math",
    description="Evaluate a math expression and return the numeric result. Input should be a single numeric expression.",
    func=math_tool_fn,
)

def wiki_tool_fn(input_text: str) -> str:
    return wiki_search(input_text)

wiki_tool = Tool(
    name="wikipedia",
    description="Search Wikipedia and return a short summary for the given topic.",
    func=wiki_tool_fn,
)

# Runtime: create a runtime to host agents and tools
runtime = Runtime()  # if runtime requires config, add it here

# Register tools with runtime (some crewai apis expect this)
runtime.register_tool(math_tool)
runtime.register_tool(wiki_tool)

# Agent behavior: a zero-shot REACT-style agent that can call tools.
# The agent's run() method returns a structured object or a final text output.
agent = Agent(
    name="zero_shot_agent",
    llm=llm,
    tools=[math_tool, wiki_tool],
    description="Agent that answers questions using tools (math, wikipedia).",
    # Configure agent strategy/options to mimic CHAT_ZERO_SHOT_REACT_DESCRIPTION
    strategy="react",  # or "zero_shot_react" depending on crewai API
    handle_parsing_errors=True,
)

# Register agent (optional — but helpful for runtime management)
runtime.register_agent(agent)

# Single shared variable to store last response (simple approach)
last_response: Optional[str] = None
last_response_lock = asyncio.Lock()

# ---------- Helper to run agent safely with timeout ----------
async def run_agent_with_timeout(prompt: str, timeout: float = 60.0) -> str:
    # If agent.run is async:
    run_coro = agent.run(prompt)
    try:
        result = await asyncio.wait_for(run_coro, timeout=timeout)
    except asyncio.TimeoutError:
        raise TimeoutError("Agent execution timed out")
    # Normalize different return types:
    # If crewai returns dict with 'output' or 'final_answer', prefer them.
    if isinstance(result, dict):
        if "output" in result:
            return result["output"]
        if "final_answer" in result:
            return result["final_answer"]
        # Some runtimes return {'tool_calls': [...], 'final': '...'}
        if "final" in result:
            return result["final"]
        # Fallback: str(result)
        return str(result)
    return str(result)

# ---------- Endpoints ----------
@app.post("/ask")
async def ask_question(request: QuestionRequest):
    global last_response
    question = request.question
    if not question:
        raise HTTPException(status_code=400, detail="No question provided")
    try:
        final_answer = await run_agent_with_timeout(question, timeout=60.0)
        # store last response under lock to be safe in multi-worker async contexts
        async with last_response_lock:
            last_response = final_answer
        # Keep the same behavior: return a simple acknowledgement
        return {"message": "Question received"}
    except TimeoutError as e:
        raise HTTPException(status_code=504, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/response")
async def get_response():
    if last_response is None:
        raise HTTPException(status_code=400, detail="No response available")
    return {"response": last_response}

@app.get("/health")
async def health():
    return {"status": "OK"}
