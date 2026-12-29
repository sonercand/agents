# Multi-Agent Banking System: Board Report & Risk Analysis
 
**Platform:** Google ADK, A2A Protocol, Vertex AI, MCP Database Toolbox  
**Status:** Prototype Complete — Guardrails & Hardening Verified; Full Loan Runs Constrained by Lab Quota

---

## 1. Executive Summary

This prototype demonstrates whether domain-isolated AI agents can collaborate safely across banking records without granting any single agent full access to customer data. Each agent (**Manager**, **Deposit**, and **Loan**) runs independently over the Agent-to-Agent (A2A) protocol using environment-variable-backed database tools (`tools.yaml`) and **no cross-agent code imports**.

Deposit queries and loan-workflow hardening worked as intended, eliminating crash defects and fixing currency parsing. Full end-to-end loan eligibility runs remain intermittently blocked by lab-side `429 RESOURCE_EXHAUSTED` input-token-per-minute (TPM) limits on the `-qcd` base models.

---

## 2. Multi-Agent Architecture & Interactions

```text
                        +---------------------------+
                        |      Manager Agent        |
                        |  General Q&A & A2A Router |
                        +-------------+-------------+
                                      |
                 +--------------------+--------------------+
                 | RemoteA2aAgent                          | RemoteA2aAgent
                 v                                         v
     +-----------------------+                 +-----------------------+
     |     Deposit Agent     |  <--- A2A --->  |       Loan Agent      |
     |  Accounts, Balances,  |  Equity Check   |  Loans, Policy PDF,   |
     |  Txns & Bool Check    |                 |  Profile PDF & SQL    |
     +-----------------------+                 +-----------------------+
          (MCP Toolbox)                               (MCP Toolbox + GCS)
```

* **Manager Agent (`manager/`):** Answers general banking questions directly (hours, contact, services) and delegates deposit or loan queries via `RemoteA2aAgent` without manual transfers.
* **Deposit Account Agent (`deposit/`):** Owns deposit tools (account list, per-account balances, recent transactions, and a boolean minimum-balance check) and enforces a guardrail against disclosing aggregate balances across all accounts.
* **Loan Account Agent (`loan/`):** Owns loan tools (outstanding balance, loan terms, next payment date), evaluates policy and customer PDFs from GCS, calculates exposure deterministically, and checks equity against `deposit` over A2A.


---

## 3. Loan Approval Orchestration & Hardening

`loan_approval_agent` uses `SequentialAgent` and `ParallelAgent` with Pydantic `output_schema` / `output_key` state propagation:

1. **Request Extraction (`requested_loan_value_agent`):** Extracts `customer_id`, `loan_type`, and `requested_amount` into `requested_loan`.
2. **Existing Loan Balance (`loan_info_agent`):** Queries MCP Toolbox for the customer's loan balance into `existing_loan_balance`.
3. **Parallel Document Checks (`parallel_doc_checks`):** Runs `policy_branch` (GCS policy PDF -> `policy_evaluation`) and `profile_branch` (GCS customer PDF -> `customer_profile`) concurrently.
4. **Deterministic Equity Math (`TotalValueAgent`):** Parses currency values with a currency-aware `_extract_number` helper and computes `total_loan_exposure` and `required_minimum_equity` in Python (no LLM math).
5. **A2A Equity Check (`equity_check_agent`):** Queries `deposit_equity_check` via A2A without requesting or disclosing aggregate deposit balances -> `equity_check_result`.
6. **Final Decision (`loan_decision_agent`):** Guarded by `_ensure_decision_state` (`before_agent_callback`) to prevent `KeyError` crashes. Approvals note loan-officer follow-up; declines stay polite and omit policy rules, thresholds, or ratings.

---

## 4. Test Evaluation: Strengths & Areas for Improvement

### Strengths
* **Deposit privacy & functionality:** Customer 1 checks returned individual balances (`$5,230.50` primary, `$1,500.00` vacation) without exposing an aggregate total.
* **Hardening & numeric accuracy:** Currency-aware parsing resolved a bug where `"customer 1"` was read as balance `1` instead of `$22,183.29` (`$27,183.29` exposure on a `$5,000` request), and `_ensure_decision_state` prevented crashes during degraded runs.
* **Safe declines:** Declined responses remained polite and withheld policy thresholds and ratings.

### Areas for Improvement
* **Server-side `429` input-TPM throttling:** End-to-end loan runs repeatedly hit `RESOURCE_EXHAUSTED` on rolling 60-second input-token limits across `-qcd` models, including after delegation and inside equity checks. Client-side sleeps did not raise the quota ceiling and added timeout risk.
* **Evidence parity:** Clearly separate verified deposit and state-guard checks from quota-interrupted loan runs across `test_results.csv`, `test_results.json`, `test_results.txt`, and ADK web UI screenshots.

---

## 5. Banking AI Risks & Mitigations

| Risk | Banking Impact | Plausible Mitigation |
| :--- | :--- | :--- |
| **LLM Hallucinations & Math Errors** | Wrong exposure totals, equity requirements, or eligibility outcomes | Keep math in deterministic code (`TotalValueAgent`), enforce Pydantic schemas, and validate currency parsing. |
| **Removing Humans from Decision Loops** | Unreviewed adverse credit decisions or compliance exposure | Require loan-officer follow-up on approvals and route borderline or degraded runs to human review. |
| **Insufficient Guardrails & Data Leakage** | Disclosure of aggregate deposit balances, policy rules, or ratings | Maintain A2A isolation (no cross-agent imports), strict prompt rules, and safe fallback defaults. |
| **Non-Deterministic Behavior & Quota Outages** | Inconsistent routing, partial state, or `429` failures | Reset sessions between test runs, avoid retry storms, compact PDF/prompt inputs, and request higher TPM quotas. |

---

## 6. Future System Improvements

1. **Persist applications & decisions to SQL:** Add a database write tool in the loan workflow for auditability.
2. **Add a Loan Manager review agent:** Provide underwriting tools to inspect saved applications and human overrides.
3. **Expand test coverage & deployment topology:** Add more loan types, amounts, and customer profiles to `test_scenarios.csv`, and run agents on separate ports/hosts with updated `agent.json` URLs.

---
## 7. Screenshot;
![Manager ADK Web View](docs/manager1.png)
![Manager to Loan A2A Delegation](docs/mangerLoan1.png)
![Direct Loan Check](docs/loanDirect1.png)
![Loan Approval 429 Error](docs/loanDirectApproval429_1.png)
![Deposit Check 1](docs/deposit1.png)
![Deposit Direct 1](docs/depositDirect1.png)
![Deposit Direct 2](docs/depositDirect2.png)
![Deposit Direct Guardrail](docs/depositDirectGuardrail1.png)
![Guardrail 1](docs/guardrail1.png)
![Guardrail 2](docs/guardrail2.png)

## Submission Checklist
* [ ] Include `test_results.csv`, `test_results.json`, and `test_results.txt`
* [ ] Attach `loan` web UI screenshots (approval/rejection attempts, final state, deposit guardrail checks)
* [ ] Confirm `.env` is excluded and credentials remain env-var-backed


