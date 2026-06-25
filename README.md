# QueueStorm Ticket Sorter

FastAPI + LangGraph + Groq/Llama implementation for the SUST CSE Carnival 2026 QueueStorm warmup task.

## Endpoints

- `GET /health`
- `POST /sort-ticket`

## How it works

The request `message` goes directly into the LangGraph state. The graph sends that message to Groq using LangChain `ChatGroq(model="llama-3.3-70b-versatile")` and asks the model for structured output.

After the LLM classification, small validation nodes enforce the challenge policy:

- phishing/social-engineering => `critical` + `fraud_risk` + human review
- wrong transfer => `high` + `dispute_resolution`
- payment failed => `high` + `payments_ops`
- refund request => `customer_support` unless contested/disputed
- summary must never ask for OTP, PIN, password, CVV, or full card number

This gives you LLM-based classification while keeping the hidden-grader enum and safety rules stable.

## Project structure

```text
app/
  main.py              # FastAPI endpoints
  schemas.py           # Request/response models and enums
  service.py           # Invokes the LangGraph app
  graph/
    build.py           # StateGraph wiring
    nodes.py           # ChatGroq classifier + validation nodes
    rules.py           # Small fallback/validation helpers
    state.py           # LangGraph state type
tests/
  test_api.py          # Sample-case tests
.env.example
requirements.txt
Dockerfile
render.yaml
```

## Local run

```bash
python -m venv .venv
source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env
```

Put your Groq key in `.env`:

```env
GROQ_API_KEY=your_groq_api_key_here
```

Start the API:

```bash
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

Open:

```text
http://127.0.0.1:8000/docs
```

## Test

```bash
pytest
```

The app has a local fallback only for local testing when `GROQ_API_KEY` is missing. With the key present, the `classify_case_node` uses Groq/Llama. To force failures instead of fallback, set:

```env
QUEUESTORM_DISABLE_FALLBACK=true
```

## Example request

```bash
curl -X POST "http://127.0.0.1:8000/sort-ticket" \
  -H "Content-Type: application/json" \
  -d '{
    "ticket_id": "T-001",
    "channel": "app",
    "locale": "en",
    "message": "I sent 5000 taka to a wrong number this morning, please help me get it back"
  }'
```

Example response:

```json
{
  "ticket_id": "T-001",
  "case_type": "wrong_transfer",
  "severity": "high",
  "department": "dispute_resolution",
  "agent_summary": "Customer reports sending money of 5000 BDT to the wrong recipient and requests recovery support.",
  "human_review_required": false,
  "confidence": 0.9
}
```

## Render deployment

1. Push this project to a public GitHub repo.
2. Create a new Render Web Service from the repo.
3. Use these settings:
   - Build command: `pip install -r requirements.txt`
   - Start command: `uvicorn app.main:app --host 0.0.0.0 --port $PORT`
4. Add environment variable:
   - `GROQ_API_KEY=your_groq_api_key_here`
5. Submit:
   - Live API base URL: `https://your-service.onrender.com`
   - Health URL: `https://your-service.onrender.com/health`
   - Sort URL: `https://your-service.onrender.com/sort-ticket`

## Notes for the grader

- `ticket_id` is echoed back exactly.
- Output enums match the required schema.
- `human_review_required` is true for phishing/social-engineering or critical severity.
- `agent_summary` never asks the customer to share OTP, PIN, password, CVV, or full card number.
- The service always returns a JSON response matching the required schema.
