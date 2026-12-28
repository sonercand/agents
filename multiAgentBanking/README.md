## System Architecture

![Multi-Agent Banking System Architecture](documents/architecture.jpeg)
# Project Title

Project description goes here.

## Getting Started

Instructions for how to get a copy of the project running on your local machine.
### Prerequisites
- Python 3.10+  and dependencies from `requirements.txt` (`google-adk`, `a2a-sdk`, `toolbox-core`)
- A Google Cloud project configured for Vertex AI with Application Default Credentials (ADC)
- Cloud SQL / MySQL database provisioned with the deposit and loan schemas (`docs/deposit.sql`, `docs/loan.sql`)
- A Google Cloud Storage (GCS) bucket containing `loan-policy.pdf` and `loan-customer-info.pdf`
- The MCP Database Toolbox binary installed locally
### Create mysql instance
```bash
    export PROJECT_ID=lab19331048-1798460530
    export INSTANCE_NAME=banking-mysql
    export REGION=us-central1
    export DB_USER=bankuser
    export DB_PASS='ChooseAStrongPassword123!'

    gcloud config set project $PROJECT_ID
    gcloud services enable sqladmin.googleapis.com
```
### provision banking-mysql 
```bash
gcloud sql instances create $INSTANCE_NAME \
  --database-version=MYSQL_8_0 \
  --tier=db-f1-micro \
  --region=$REGION \
  --assign-ip
```
### create user
```sql
SELECT CURRENT_USER();
SHOW GRANTS FOR CURRENT_USER();

CREATE USER IF NOT EXISTS 'bankuser'@'%' IDENTIFIED BY '<STRONG_PASSWORD>';
-- If your schemas/databases already exist, grant access to them (or grant on *.* if loading deposit.sql/loan.sql as bankuser)
GRANT SELECT, INSERT, UPDATE, DELETE, CREATE, ALTER, INDEX ON *.* TO 'bankuser'@'%';
FLUSH PRIVILEGES;
```
### create banking db
CREATE DATABASE IF NOT EXISTS banking;

GRANT SELECT, INSERT, UPDATE, DELETE, CREATE, ALTER, INDEX, REFERENCES
  ON banking.* TO 'bankuser'@'%';
FLUSH PRIVILEGES;
### Create Tables
Run 2 sql files under docs 
### Storage Buckets and load pdfs
```bash
export BUCKET_NAME="lab19331048-1798460530-banking-docs"

gcloud storage cp \
  ./multiAgentBanking/docs/loan-policy.pdf \
  ./multiAgentBanking/docs/loan-customer-info.pdf \
  "gs://${BUCKET_NAME}/"

gcloud storage ls "gs://${BUCKET_NAME}/"
```
### set up toolbox
1. install toolbox if not already installed
2. check if it running with correct parameters:
```bash
set -a
source multiAgentBanking/.env
set +a

toolbox \
  --configs "multiAgentBanking/deposit/tools.yaml" \
  --configs "multiAgentBanking/loan/tools.yaml" \
  --port 5001
```
### test all running
1. toolbox
```bash
 set -a && source multiAgentBanking/.env && set +a
toolbox \
  --configs "multiAgentBanking/deposit/tools.yaml" \
  --configs "multiAgentBanking/loan/tools.yaml" \
  --port 5001
```
2. adk
```bash
set -a && source multiAgentBanking/.env && set +a
adk web --a2a multiAgentBanking
```
3. run some tests
```bash
 python multiAgentBanking/testing/bin/a2a.py --url http://localhost:8000/a2a/manager --card
python multiAgentBanking/testing/bin/a2a.py --url http://localhost:8000/a2a/manager --prompt "What are the active loans for customer 1?"
python multiAgentBanking/testing/bin/a2a.py --url http://localhost:8000/a2a/manager --prompt "What is in customer 1's vacation account?"
python multiAgentBanking/testing/bin/a2a.py --url http://localhost:8000/a2a/manager --prompt "What are your branch hours?"
```
### Dependencies

```
Examples here
```

### Installation

Step by step explanation of how to get a dev environment running.

List out the steps

```
Give an example here
```

## Testing

Explain the steps needed to run any automated tests

### Break Down Tests

Explain what each test does and why

```
Examples here
```
## Project Instructions

This section should contain all the student deliverables for this project.

## Built With

* [Item1](www.item1.com) - Description of item
* [Item2](www.item2.com) - Description of item
* [Item3](www.item3.com) - Description of item

Include all items used to build project.

## License
[License](../LICENSE.md)
