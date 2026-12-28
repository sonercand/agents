# AI Research Assistant with Multi-Agent Workflows

## Architecture

![Project DeepDive 7-Stage ADK Architecture](docs/projectDiagram.webp)
A hands-on project demonstrating **agentic AI workflow patterns** using **Google's Agent Development Kit (ADK)**.

## Prerequisites & Setup

1. Activate your Python virtual environment from the `agents/` directory:
   ```bash
   source venv/bin/activate 
   ```

## Testing Your Implementation

### Run the Complete Workflow

```bash
python researchAgent/main.py
```

### Test with Custom Research Queries

```bash
RESEARCH_QUERY="How do mRNA vaccines work?" \
PYTHONPATH=.:./researchAgent \
PYTHONUNBUFFERED=1 \
python -u researchAgent/main.py 2>&1 | tee researchAgent/adk_run.log

```
### Observed Run Metrics
Workflow Metrics:
   • Total Stages: 6
   • Research Iterations: 1
   • Sources Found: 18
   • Credibility Score: 0.99
   • Citations: 10
Performance Evaluation:
   ✓ Execution Time: 164.95s
   ✓ Performance Score: 0.99
   ✓ Health Status: excellent
   ✓ Queries Processed: 1

### Screenshots
![1](docs/screenshot1.png)
![2](docs/screenshot2.png)
![3](docs/screenshot3.png)
### Expected Output

If your implementation is correct, you should see:

1. All 7 stages execute successfully
2. LoopAgent, ParallelAgent, and SequentialAgent objects created
3. LLM output from Gemini
4. Performance evaluation metrics displayed
5. A generated `research_report.md` file with comprehensive findings
### Notes
1. End-to-end runs can take several minutes (~180-200s) due to synchronous generate_content calls inside parallel source gathering and aggregation.

2. Minor reporting quirks to keep in mind around the closing execution summary/methodology section.