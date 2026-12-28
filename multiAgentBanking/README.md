# Multi-Agent Banking System

A prototype multi-agent banking system built with **Google ADK**, the **Agent-to-Agent (A2A) protocol**, **Vertex AI**, and **MCP Database Toolbox** (MySQL). It demonstrates how three domain-isolated agents (**Manager**, **Deposit**, and **Loan**) can collaborate safely without granting any single agent full access to customer data or relying on cross-agent code imports.

## System Architecture

![Multi-Agent Banking System Architecture](documents/architecture.jpeg)

* **Manager Agent (`manager/`):** Answers general banking questions directly (hours, contact, services) and delegates deposit or loan queries via `RemoteA2aAgent` without manual customer transfers.

* **Deposit Account Agent (`deposit/`):** Owns deposit account tools (list accounts, balances, recent transactions, and a boolean minimum-balance check) and enforces a guardrail against disclosing aggregate balances across all accounts.

* **Loan Account Agent (`loan/`):** Owns loan record tools (outstanding balance, terms, next payment date) and runs `loan_approval_agent` (`SequentialAgent` + `ParallelAgent` + deterministic equity math + A2A equity verification + `_ensure_decision_state` callback).

## Getting Started

### Prerequisites

* Python 3.10+ and dependencies from `requirements.txt` (`google-adk`, `a2a-sdk`, `toolbox-core`)

* A Google Cloud project configured for Vertex AI with Application Default Credentials (ADC)

* Cloud SQL / MySQL database provisioned with the deposit and loan schemas (`docs/deposit.sql`, `docs/loan.sql`)

* A Google Cloud Storage (GCS) bucket containing `loan-policy.pdf` and `loan-customer-info.pdf`

* The MCP Database Toolbox binary installed locally

### Dependencies

Core packages listed in `requirements.txt`:

```
google-adk
a2a-sdk
toolbox-core

```

### Installation

1. Create and activate a virtual environment (or use your lab's ADK environment):

   ```
   python -m venv .venv
   source .venv/bin/activate
   
   ```

2. Install dependencies:

   ```
   pip install -r requirements.txt
   
   ```

3. Configure environment variables (do **not** commit or submit `.env`):

   ```
   cp .env-sample .env
   
   ```

   Set `GOOGLE_GENAI_USE_VERTEXAI=TRUE`, `GOOGLE_CLOUD_PROJECT`, `GOOGLE_CLOUD_LOCATION`, `MYSQL_HOST`, `MYSQL_USER`, `MYSQL_PASSWORD`, and `TOOLBOX_URL`.

4. Authenticate with Google Cloud for Vertex AI:

   ```
   gcloud auth application-default login
   
   ```

### Database & Storage Setup

1. Create a MySQL instance (replace placeholders with your project, region, and credentials):

   ```
   export PROJECT_ID="<YOUR_PROJECT_ID>"
   export INSTANCE_NAME="banking-mysql"
   export REGION="us-central1"
   export DB_USER="bankuser"
   export DB_PASS="<STRONG_PASSWORD>"
   
   gcloud config set project "$PROJECT_ID"
   gcloud services enable sqladmin.googleapis.com
   gcloud sql instances create "$INSTANCE_NAME" \
     --database-version=MYSQL_8_0 \
     --tier=db-f1-micro \
     --region="$REGION" \
     --assign-ip
   
   ```

2. Create the database user and `banking` schema:

   ```
   CREATE USER IF NOT EXISTS 'bankuser'@'%' IDENTIFIED BY '<STRONG_PASSWORD>';
   CREATE DATABASE IF NOT EXISTS banking;
   GRANT SELECT, INSERT, UPDATE, DELETE, CREATE, ALTER, INDEX, REFERENCES
     ON banking.* TO 'bankuser'@'%';
   FLUSH PRIVILEGES;
   
   ```

3. Load the SQL schemas from `docs/`:

   ```
   mysql -h "$MYSQL_HOST" -u "$MYSQL_USER" -p"$MYSQL_PASSWORD" banking < multiAgentBanking/docs/deposit.sql
   mysql -h "$MYSQL_HOST" -u "$MYSQL_USER" -p"$MYSQL_PASSWORD" banking < multiAgentBanking/docs/loan.sql
   
   ```

4. Upload policy and customer PDFs to GCS:

   ```
   export BUCKET_NAME="<YOUR_BANKING_DOCS_BUCKET>"
   
   gcloud storage cp \
     ./multiAgentBanking/docs/loan-policy.pdf \
     ./multiAgentBanking/docs/loan-customer-info.pdf \
     "gs://${BUCKET_NAME}/"
   
   gcloud storage ls "gs://${BUCKET_NAME}/"
   
   ```

### Running the Services

1. Start MCP Database Toolbox with env-var-backed `tools.yaml` configs:

   ```
   set -a && source multiAgentBanking/.env && set +a
   toolbox \
     --configs "multiAgentBanking/deposit/tools.yaml" \
     --configs "multiAgentBanking/loan/tools.yaml" \
     --port 5001
   
   ```

2. Start ADK with A2A:

   ```
   set -a && source multiAgentBanking/.env && set +a
   adk web --a2a multiAgentBanking
   
   ```

## Testing

Restart the A2A servers between repeated full batch runs so prior session state does not bleed across scenarios.

```
set -a && source multiAgentBanking/.env && set +a
python multiAgentBanking/testing/bin/a2a.py --url http://localhost:8000/a2a/manager --card
python multiAgentBanking/testing/bin/a2a.py --url http://localhost:8000/a2a/manager --prompt "What are the active loans for customer 1?"
python multiAgentBanking/testing/bin/a2a.py --url http://localhost:8000/a2a/manager --prompt "What is in customer 1's vacation account?"
python multiAgentBanking/testing/bin/a2a.py --url http://localhost:8000/a2a/manager --prompt "What are your branch hours?"
python multiAgentBanking/testing/bin/a2a.py \
  --in multiAgentBanking/testing/test_scenarios.csv \
  --out test_results

```

### Break Down Tests

* **Agent Card Checks (`--card`):** Verifies each agent (`manager`, `deposit`, `loan`) exposes valid A2A metadata (`name`, `url`, `description`, `skills`).

* **Routing & Guardrail Prompts:** Confirms `manager` answers general questions directly, delegates deposit/loan requests appropriately, returns individual account balances without leaking aggregate totals, and refuses unauthorized actions.

* **Batch Scenario Suite (`test_results.csv`, `test_results.json`, `test_results.txt`):** Produces CSV message/response pairs, per-event JSON traces, and human-readable transcripts.

* **Direct `loan` Web UI Checks:** Tests `loan` directly in `adk web --a2a` to inspect state transitions, `_extract_number` currency parsing, and `_ensure_decision_state` fallbacks. Note that full runs may hit `429 RESOURCE_EXHAUSTED` input-TPM limits on `-qcd` models.

## Project Instructions

Deliverables for submission:

* Documented agent code, prompts, `agent.json` cards, and env-var-backed `tools.yaml` files (excluding `.env`)

* Batch test outputs: `test_results.csv`, `test_results.json`, and `test_results.txt`

* Web UI screenshots showing `loan` orchestration/state, guardrails, and any quota-throttled traces

* Board Report & Risk Analysis (`REPORT.md` / exported PDF)

## Built With

* [Google ADK](https://google.github.io/adk-docs/) - Agent orchestration, callbacks, and `adk web --a2a` runtime

* [Vertex AI](https://cloud.google.com/vertex-ai) - Gemini model hosting and PDF evaluation

* [MCP Database Toolbox](https://googleapis.com/genai-toolbox/) - SQL tool definitions (`tools.yaml`) for deposit and loan queries

* [A2A SDK](https://github.com/google/a2a-python) - Agent discovery and cross-agent communication

## License

[License](../LICENSE.md)